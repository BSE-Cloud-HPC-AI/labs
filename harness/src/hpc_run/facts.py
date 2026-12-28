"""Machine facts. Everything here must work without admin rights on Windows, macOS and Linux."""
from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess

import psutil


def _run(cmd: list[str], timeout: float = 5.0) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def cpu_model() -> str:
    system = platform.system()
    try:
        if system == "Linux":
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
                found: dict[str, str] = {}
                for line in f:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        found.setdefault(k.strip().lower(), v.strip())
            # x86 has "model name"; Arm boards and Raspberry Pis use "hardware" or "model"
            for key in ("model name", "hardware", "cpu model", "model"):
                if found.get(key):
                    return found[key]
        elif system == "Darwin":
            out = _run(["sysctl", "-n", "machdep.cpu.brand_string"])
            if out:
                return out
        elif system == "Windows":
            import winreg  # stdlib, Windows only

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                return re.sub(r"\s+", " ", winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except Exception:
        pass
    return platform.processor() or "unknown"


def os_pretty() -> str:
    system = platform.system()
    if system == "Linux":
        try:
            with open("/etc/os-release", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
    if system == "Darwin":
        return f"macOS {platform.mac_ver()[0]}"
    if system == "Windows":
        return f"Windows {platform.release()} ({platform.version()})"
    return f"{system} {platform.release()}"


def env_tags() -> list[str]:
    """Where is this really running? Matters when comparing numbers between students."""
    tags: list[str] = []
    if platform.system() == "Linux":
        try:
            with open("/proc/version", encoding="utf-8") as f:
                if "microsoft" in f.read().lower():
                    tags.append("wsl")
        except OSError:
            pass
        if os.path.exists("/.dockerenv"):
            tags.append("container")
    if os.environ.get("CODESPACES") == "true":
        tags.append("codespaces")
    if platform.system() == "Darwin" and _run(["sysctl", "-n", "sysctl.proc_translated"]) == "1":
        tags.append("rosetta")  # x86 Python on an Apple Silicon Mac: arch below lies
    return tags


def cgroup_mem_limit() -> int | None:
    """RAM limit imposed by a container or cgroup, if any (Linux)."""
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read().strip()
        except OSError:
            continue
        if raw.isdigit() and int(raw) < 2**60:
            return int(raw)
    return None


def machine_facts() -> dict:
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    return {
        "hostname": socket.gethostname(),
        "os": platform.system(),
        "os_detail": os_pretty(),
        "arch": platform.machine(),
        "env_tags": env_tags(),
        "cpu_model": cpu_model(),
        "cores_physical": psutil.cpu_count(logical=False),
        "cores_logical": psutil.cpu_count(logical=True),
        "ram_total_bytes": vm.total,
        "swap_total_bytes": sw.total,
        "mem_limit_bytes": cgroup_mem_limit(),
    }


def gib(n: int | None) -> str:
    return "n/a" if n is None else f"{n / 2**30:.1f} GiB"


# ---- git -------------------------------------------------------------------

def git_toplevel(cwd: str | None = None) -> str | None:
    if not shutil.which("git"):
        return None
    out = _run(["git", "-C", cwd or os.getcwd(), "rev-parse", "--show-toplevel"])
    return os.path.normpath(out) if out else None


def _strip_credentials(url: str) -> str:
    return re.sub(r"(?<=//)[^/@]+@", "", url)


def git_state(cwd: str | None = None, ignore: str | None = None) -> dict:
    """SHA, dirty flag and remote of the repo containing cwd.

    `ignore` is a path (the log file) excluded from the dirty check, otherwise
    every run after the first would mark the repo dirty by writing its own log.
    """
    empty = {"git_sha": None, "git_dirty": None, "git_branch": None, "git_remote": None}
    top = git_toplevel(cwd)
    if not top:
        return empty
    sha = _run(["git", "-C", top, "rev-parse", "HEAD"])  # None in a repo with no commits yet
    cmd = ["git", "-C", top, "status", "--porcelain"]
    if ignore:
        rel = os.path.relpath(os.path.abspath(ignore), top).replace(os.sep, "/")
        if not rel.startswith(".."):
            cmd += ["--", ".", f":(exclude){rel}"]
    status = _run(cmd)
    remote = _run(["git", "-C", top, "config", "--get", "remote.origin.url"])
    return {
        "git_sha": sha,
        "git_dirty": None if status is None else bool(status),
        "git_branch": _run(["git", "-C", top, "rev-parse", "--abbrev-ref", "HEAD"]),
        "git_remote": _strip_credentials(remote) if remote else None,
    }

