"""How much memory does a run really face? One answer per platform, with the reasoning written down.

What we report is "the memory this process may use", which is not always what the laptop has:

* Linux (native): psutil's `available` (the kernel's MemAvailable: free pages plus what it can drop for free,
  such as file cache). Not `free`, which counts cache as used.
* Linux inside a container or other cgroup with a limit: the smaller of the above and what is left under the
  cgroup limit (limit minus usage, not counting inactive file cache, the way `docker stats` does). Plain
  /proc/meminfo inside a container shows the host, not the box.
* WSL2: the Linux inside WSL2 sees the VM's memory, which Windows caps (by default at a fraction of the
  laptop's RAM, changeable in %UserProfile%\\.wslconfig). That VM total is the real limit, so we report it and
  say so. The laptop's own RAM is looked up as a courtesy and may be missing.
* macOS: psutil's `available` (free plus inactive pages). macOS also compresses memory before it swaps, so
  "available" can look healthy while the machine is already working hard. We use psutil's number as it is and
  say so; whether it is a good early-warning signal on a Mac is one of the things the first-run checklist tests.
* Windows (outside WSL): psutil's `available`; swap is the page file. The labs run inside WSL2, so this path
  is only for completeness.

No admin rights are needed anywhere.
"""
from __future__ import annotations

import platform
import subprocess
from dataclasses import asdict, dataclass, field

import psutil

from .facts import env_tags

CGROUP_ROOT = "/sys/fs/cgroup"


@dataclass
class MemView:
    total: int                 # RAM this process may use at most
    available: int             # RAM it can still take without hurting the system
    swap_total: int
    swap_used: int
    source: str                # "host", "cgroup" or "wsl"
    os: str
    tags: list[str] = field(default_factory=list)
    cgroup_limit: int | None = None
    host_total: int | None = None   # what psutil says for the machine (equals total unless a cgroup limit applies)
    wsl_host_ram: int | None = None
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def _int(raw: str | None) -> int | None:
    return int(raw) if raw is not None and raw.isdigit() else None


def _cgroup_state(root: str = CGROUP_ROOT) -> dict | None:
    """Limits and usage of the cgroup this process sits in, if it has a memory limit. cgroup v2, then v1."""
    limit = _int(_read(f"{root}/memory.max"))
    if limit is not None and limit < 2**60:  # v2
        current = _int(_read(f"{root}/memory.current")) or 0
        stat = {}
        for line in (_read(f"{root}/memory.stat") or "").splitlines():
            k, _, v = line.partition(" ")
            if v.isdigit():
                stat[k] = int(v)
        swap_max = _int(_read(f"{root}/memory.swap.max"))
        return {
            "limit": limit,
            "used": max(0, current - stat.get("inactive_file", 0)),
            "swap_limit": swap_max,
            "swap_used": _int(_read(f"{root}/memory.swap.current")),
        }
    limit = _int(_read(f"{root}/memory/memory.limit_in_bytes"))
    if limit is not None and limit < 2**60:  # v1
        usage = _int(_read(f"{root}/memory/memory.usage_in_bytes")) or 0
        stat = {}
        for line in (_read(f"{root}/memory/memory.stat") or "").splitlines():
            k, _, v = line.partition(" ")
            if v.isdigit():
                stat[k] = int(v)
        memsw = _int(_read(f"{root}/memory/memory.memsw.limit_in_bytes"))
        memsw_use = _int(_read(f"{root}/memory/memory.memsw.usage_in_bytes"))
        return {
            "limit": limit,
            "used": max(0, usage - stat.get("total_inactive_file", 0)),
            "swap_limit": (memsw - limit) if memsw is not None and memsw < 2**60 and memsw >= limit else None,
            "swap_used": (memsw_use - usage) if memsw_use is not None else None,
        }
    return None


def _wsl_host_ram() -> int | None:
    """Best effort: the laptop's own RAM, read through Windows interop. None if anything about it fails."""
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"],
            capture_output=True, text=True, timeout=6)
    except (OSError, subprocess.SubprocessError):
        return None
    txt = out.stdout.strip()
    return int(txt) if out.returncode == 0 and txt.isdigit() else None


def read_view(with_wsl_host: bool = False) -> MemView:
    """Sample the memory the run faces. Cheap (a few small file reads); safe to call every 50 ms."""
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    system = platform.system()
    tags = env_tags()
    view = MemView(total=vm.total, available=vm.available, swap_total=sw.total, swap_used=sw.used,
                   source="host", os=system, tags=tags, host_total=vm.total)
    if system == "Linux":
        cg = _cgroup_state()
        if cg:
            view.source = "cgroup"
            view.cgroup_limit = cg["limit"]
            view.total = min(vm.total, cg["limit"])
            view.available = max(0, min(vm.available, cg["limit"] - cg["used"]))
            if cg["swap_limit"] is not None:
                view.swap_total = cg["swap_limit"]
            if cg["swap_used"] is not None:
                view.swap_used = cg["swap_used"]
            view.note = ("A container or cgroup limit applies: the run faces that limit, not the machine's RAM.")
        elif "wsl" in tags:
            view.source = "wsl"
            view.note = ("Inside WSL2: this Linux sees the memory Windows gave the WSL2 virtual machine. "
                         "That is the limit this run faces, not the laptop's RAM. By default it is a fraction of the "
                         "laptop's RAM (set with memory=... in %UserProfile%\\.wslconfig, then 'wsl --shutdown').")
            if with_wsl_host:
                view.wsl_host_ram = _wsl_host_ram()
    elif system == "Darwin":
        view.note = ("macOS: 'available' is psutil's free plus inactive pages. macOS compresses memory before it "
                     "swaps, so a healthy-looking number can still mean the machine is working hard.")
    elif system == "Windows":
        view.note = "Windows: swap is the page file. The labs run inside WSL2, where WSL2's own numbers apply."
    return view
