"""`bse-hpc-run doctor`: print the machine facts, check the tools the course needs, print a proof line.

Every FAIL carries one action to take. The last line of a passing run is a proof line
a student pastes into Google Classroom; see `proof_line` and `check_proof`.
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass

from . import __version__
from .facts import gib, machine_facts
from .runner import utc_now

FAIL_FREE_DISK = 10 * 2**30  # below this the course cannot work
WARN_FREE_DISK = 20 * 2**30  # below this it works, but images may not fit later
MIN_FREE_DISK = FAIL_FREE_DISK  # kept for old imports

RERUN = "then run the self-check again: uvx bse-hpc-run doctor"


@dataclass
class Check:
    name: str
    status: str  # "PASS", "WARN" or "FAIL"
    detail: str
    fix: str = ""  # one action; required whenever status is not PASS

    @property
    def ok(self) -> bool:
        return self.status != "FAIL"


def _out(cmd: list[str], timeout: float = 20.0) -> tuple[int | None, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or p.stderr).strip()
    except subprocess.TimeoutExpired:
        return None, "timed out"
    except OSError as e:
        return None, str(e)


def _first_line(s: str) -> str:
    return s.splitlines()[0] if s else ""


def _system(facts: dict) -> str:
    """'windows', 'wsl', 'mac' or 'linux': picks the wording of install hints."""
    if facts.get("os") == "Windows":
        return "windows"
    if facts.get("os") == "Darwin":
        return "mac"
    return "wsl" if "wsl" in facts.get("env_tags", []) else "linux"


def _install_git(system: str) -> str:
    if system == "mac":
        return f"In Terminal run: git --version, click Install when macOS offers it, {RERUN}"
    where = "In the Ubuntu window run" if system in ("wsl", "windows") else "Run"
    return f"{where}: sudo apt update && sudo apt install -y git, {RERUN}"


def _install_uv_hint() -> str:
    return f"Install uv from https://docs.astral.sh/uv/getting-started/installation/ and open a NEW terminal, {RERUN}"


def run_checks(facts: dict) -> list[Check]:
    checks: list[Check] = []
    system = _system(facts)

    # where are we running?
    if system == "windows":
        checks.append(Check("running inside Ubuntu (WSL)", "FAIL", "this is plain Windows (PowerShell or Command Prompt)",
                            "Close this window, open the Ubuntu window (Start, type Ubuntu), install uv there (setup guide, step A6), "
                            f"{RERUN}"))

    # git
    if shutil.which("git"):
        code, out = _out(["git", "--version"])
        checks.append(Check("git installed", "PASS" if code == 0 else "FAIL", _first_line(out), _install_git(system)))
        _, name = _out(["git", "config", "--global", "user.name"])
        _, mail = _out(["git", "config", "--global", "user.email"])
        has_id = bool(name) and bool(mail)
        checks.append(Check("git knows who you are", "PASS" if has_id else "FAIL",
                            f"{name} <{mail}>" if has_id else "user.name or user.email is empty",
                            'Run: git config --global user.name "Your Name" and then git config --global user.email "you@example.com", '
                            f"{RERUN}"))
    else:
        checks.append(Check("git installed", "FAIL", "not found on PATH", _install_git(system)))

    # uv (doctor normally runs through uv, but `pip install bse-hpc-run` users may not have it)
    if shutil.which("uv"):
        _, out = _out(["uv", "--version"])
        checks.append(Check("uv installed", "PASS", _first_line(out)))
    else:
        checks.append(Check("uv installed", "FAIL", "not found on PATH", _install_uv_hint()))

    # docker
    docker_fix_install = {
        "windows": f"Install Docker Desktop (setup guide, step A3), {RERUN}",
        "wsl": f"Install Docker Desktop on Windows and switch on WSL Integration for Ubuntu (setup guide, step A3), {RERUN}",
        "mac": f"Install Docker Desktop for your chip (setup guide, step B3), {RERUN}",
        "linux": f"Install Docker Engine (setup guide, step C2), {RERUN}",
    }[system]
    if shutil.which("docker"):
        _, out = _out(["docker", "--version"])
        checks.append(Check("docker installed", "PASS", _first_line(out)))
        code, out = _out(["docker", "info", "--format", "{{.ServerVersion}}|{{.Architecture}}|{{.MemTotal}}"], timeout=30)
        if code == 0 and "|" in out:
            ver, arch, mem = (out.split("|") + ["", "", ""])[:3]
            mem_gib = f", {int(mem) / 2**30:.1f} GiB visible to Docker" if mem.isdigit() else ""
            checks.append(Check("docker is running", "PASS", f"engine {ver}, {arch}{mem_gib}"))
        else:
            if system == "linux" and "permission denied" in out.lower():
                fix = f"Run: sudo usermod -aG docker $USER, log out and back in, {RERUN}"
            elif system == "linux":
                fix = f"Run: sudo systemctl start docker, {RERUN}"
            else:
                fix = f"Start Docker Desktop and wait until it says the engine is running, {RERUN}"
            checks.append(Check("docker is running", "FAIL", _first_line(out) or "no answer from the Docker engine", fix))
    else:
        checks.append(Check("docker installed", "FAIL", "not found on PATH", docker_fix_install))
        checks.append(Check("docker is running", "FAIL", "skipped, docker is not installed", docker_fix_install))

    # disk
    try:
        free = shutil.disk_usage(".").free
        if free < FAIL_FREE_DISK:
            st, fix = "FAIL", f"Free at least {gib(FAIL_FREE_DISK + 2**30 - free)} (empty Downloads and the Trash, uninstall apps you do not use), {RERUN}"
        elif free < WARN_FREE_DISK:
            st, fix = "WARN", f"Free about {gib(WARN_FREE_DISK - free)} more when you can (empty Downloads and the Trash); you can go on without it"
        else:
            st, fix = "PASS", ""
        checks.append(Check("free disk space", st, f"{gib(free)} free here (needs 10, 20 is comfortable)", fix))
    except OSError:
        pass
    return checks


# ---- proof line --------------------------------------------------------------

_CODE_RE = re.compile(r"^(?P<body>HPC-PROOF v1 \|.*) \| code (?P<code>[0-9A-F]{4}-[0-9A-F]{4})$")


def _clean(s: object) -> str:
    return re.sub(r"\s+", " ", str(s).replace("|", "/")).strip()


def proof_code(body: str) -> str:
    h = hashlib.sha256(body.encode("utf-8")).hexdigest().upper()
    return f"{h[:4]}-{h[4:8]}"


def proof_line(facts: dict, checks: list[Check], now: str | None = None) -> str:
    """One line: the result, a machine summary and a short code derived from every other field."""
    failed = [c for c in checks if c.status == "FAIL"]
    warned = [c for c in checks if c.status == "WARN"]
    status = "FAIL" if failed else ("PASS+WARN" if warned else "PASS")
    docker = next((c.detail for c in checks if c.name == "docker is running" and c.status == "PASS"), "none")
    docker = docker.split(",")[0].replace("engine ", "docker ") if docker != "none" else "docker none"
    disk = next((c.detail.split(" free here")[0] + " free" for c in checks if c.name == "free disk space"), "disk n/a")
    tags = f" ({', '.join(facts['env_tags'])})" if facts.get("env_tags") else ""
    parts = [
        "HPC-PROOF v1",
        status,
        (now or utc_now())[:16] + "Z",
        facts["hostname"],
        f"{facts['os_detail']}{tags} {facts['arch']}",
        f"{facts['cores_logical']} cores, {gib(facts['ram_total_bytes'])} RAM",
        docker,
        disk,
        f"bse-hpc-run {__version__}",
    ]
    body = " | ".join(_clean(p) for p in parts)
    return f"{body} | code {proof_code(body)}"


def check_proof(line: str) -> tuple[bool, str]:
    """Does the code match the rest of the line? Says nothing about whether the line is true."""
    m = _CODE_RE.match(line.strip())
    if not m:
        return False, "This is not a proof line. It starts with HPC-PROOF and ends with 'code XXXX-XXXX'. Paste the whole last line of the self-check."
    if proof_code(m["body"]) != m["code"]:
        return False, "MISMATCH: the code does not fit the rest of the line, so something was changed or cut. Run the self-check again and paste the new last line."
    status = m["body"].split(" | ")[1]
    if status == "FAIL":
        return False, "The line is genuine, but it records a FAIL: that machine is not ready. Fix it and run the self-check again."
    return True, f"OK: the code fits the line ({status}). It shows the line was not edited after the self-check printed it, nothing more."


# ---- output ------------------------------------------------------------------

def print_machine(facts: dict) -> None:
    tags = f" ({', '.join(facts['env_tags'])})" if facts["env_tags"] else ""
    print(f"  Host      {facts['hostname']}")
    print(f"  OS        {facts['os_detail']}{tags}")
    print(f"  CPU       {facts['cpu_model']} [{facts['arch']}]")
    print(f"  Cores     {facts['cores_physical']} physical, {facts['cores_logical']} logical")
    print(f"  RAM       {gib(facts['ram_total_bytes'])}   Swap {gib(facts['swap_total_bytes'])}")
    if facts.get("mem_limit_bytes"):
        print(f"  Limit     this environment is capped at {gib(facts['mem_limit_bytes'])} of RAM")


def doctor(as_json: bool = False) -> int:
    facts = machine_facts()
    checks = run_checks(facts)
    failed = [c for c in checks if c.status == "FAIL"]
    warned = [c for c in checks if c.status == "WARN"]
    now = utc_now()
    proof = proof_line(facts, checks, now)
    if as_json:
        print(json.dumps({"harness_version": __version__, "checked_utc": now, "machine": facts,
                          "checks": [{"name": c.name, "status": c.status, "ok": c.ok, "detail": c.detail, "fix": c.fix} for c in checks],
                          "all_pass": not failed, "proof": proof}, indent=2))
        return 1 if failed else 0

    print(f"bse-hpc-run {__version__} doctor   {now}   Python {platform.python_version()}")
    print()
    print("Your machine")
    print_machine(facts)
    print()
    print("Checks")
    width = max(len(c.name) for c in checks)
    for c in checks:
        print(f"  {c.status}  {c.name.ljust(width)}  {c.detail}")
    for c in failed + warned:
        print(f"\n{'Fix' if c.status == 'FAIL' else 'Note'} for '{c.name}': {c.fix}")
    print()
    n_pass = len(checks) - len(failed) - len(warned)
    summary = f"RESULT: {n_pass} of {len(checks)} PASS"
    if warned:
        summary += f", {len(warned)} WARN"
    if failed:
        summary += f", {len(failed)} FAIL  -> not ready yet. Do the first fix above, then run it again"
    print(summary)
    print()
    if failed:
        print("No proof line yet: it is printed when nothing says FAIL.")
        print(proof_line_hint_failed(failed))
    else:
        print("Paste this line into the Google Classroom assignment:")
        print(proof)
    return 1 if failed else 0


def proof_line_hint_failed(failed: list[Check]) -> str:
    first = failed[0]
    return f"Do the first fix above:\n  {first.fix}"
