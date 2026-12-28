"""Watchdog, memory view and output fingerprint.

Nothing here fills the memory of the machine running the tests. The one test that does runs inside a
memory-capped Docker container and only when HPC_DOCKER_TESTS=1 (never on the macOS/Windows CI runners).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from hpc_run import chain, cli, memory
from hpc_run.runner import run
from hpc_run.watchdog import GIB, MIB, Judge, Limits, SpecError, parse_bytes_or_percent, parse_limits

PY = sys.executable
SRC = Path(__file__).resolve().parents[1] / "src"


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


# ---- the decision function, with synthetic samples ------------------------------

def judge(total=16 * GIB, swap_start=0, **kw):
    lim = Limits(**kw) if kw else Limits()
    return Judge(lim, total, swap_start, available_start=total // 2)


def test_floor_is_larger_of_fraction_and_minimum_but_capped():
    lim = Limits()
    assert lim.floor_bytes(16 * GIB) == int(0.15 * 16 * GIB)        # 2.4 GiB
    assert lim.floor_bytes(4 * GIB) == GIB                          # 15% is 0.6 GiB, the minimum wins
    assert lim.floor_bytes(2 * GIB) == int(0.40 * 2 * GIB)          # cap: never above 40% of RAM
    assert Limits(floor_fraction=None, floor_min_bytes=None).floor_bytes(GIB) is None


def test_healthy_samples_never_stop_and_extremes_are_kept():
    j = judge()
    for t, avail in enumerate([8, 7, 6, 5, 4, 3.5, 3.0]):
        assert j.feed(t * 0.1, int(avail * GIB), 0) is None
    assert j.min_available == 3 * GIB and j.stop is None


def test_one_dip_below_the_floor_is_ignored_three_in_a_row_stop():
    j = judge()
    floor = j.floor
    assert j.feed(0.0, floor - 1, 0) is None
    assert j.feed(0.1, floor + MIB, 0) is None          # recovered: the count resets
    assert j.feed(0.2, floor - 1, 0) is None
    assert j.feed(0.3, floor - 1, 0) is None
    s = j.feed(0.4, floor - 1, 0)
    assert s and s.reason == "memory-floor" and s.at_seconds == 0.4
    assert j.feed(0.5, 8 * GIB, 0) is s                 # the verdict sticks


def test_far_below_the_floor_stops_at_once():
    j = judge()
    s = j.feed(0.0, j.floor // 2 - 1, 0)
    assert s and s.reason == "memory-floor"


def test_swap_growth_is_measured_from_the_start_and_needs_consecutive_samples():
    j = judge(swap_start=2 * GIB)
    assert j.feed(0.0, 8 * GIB, 2 * GIB + GIB) is None          # exactly the bound: not past it
    assert j.feed(0.1, 8 * GIB, 3 * GIB + 1) is None
    assert j.feed(0.2, 8 * GIB, 3 * GIB + 1) is None
    s = j.feed(0.3, 8 * GIB, 3 * GIB + 1)
    assert s and s.reason == "swap-growth"
    assert j.max_swap_growth == GIB + 1


def test_swap_already_in_use_at_start_does_not_count():
    j = judge(swap_start=3 * GIB)
    for t in range(10):
        assert j.feed(t * 0.1, 8 * GIB, 3 * GIB) is None


def test_time_limit_stops_regardless_of_memory():
    j = judge(time_limit=5.0)
    assert j.feed(4.9, 8 * GIB, 0) is None
    s = j.feed(5.0, 8 * GIB, 0)
    assert s and s.reason == "time-limit"


def test_rules_can_be_switched_off():
    j = Judge(Limits(floor_fraction=None, floor_min_bytes=None, swap_bytes=None, time_limit=None), 16 * GIB, 0)
    for t in range(50):
        assert j.feed(t, 0, 99 * GIB) is None


def test_spec_parsing():
    assert parse_bytes_or_percent("15%") == ("pct", 0.15)
    assert parse_bytes_or_percent("1.5GiB") == ("bytes", 1.5 * GIB)
    assert parse_bytes_or_percent("512mb") == ("bytes", 512 * MIB)
    lim = parse_limits("20%/2GiB", "10%", "240")
    assert (lim.floor_fraction, lim.floor_min_bytes, lim.swap_fraction, lim.swap_bytes, lim.time_limit) == (0.2, 2 * GIB, 0.1, None, 240.0)
    assert parse_limits(None, "off", "off").swap_bound(GIB) is None and parse_limits(None, "off", "off").time_limit is None
    assert parse_limits().floor_fraction == 0.15 and parse_limits().time_limit == 300.0
    for bad in ("fast", "10", "150%", "3 parsecs"):
        with pytest.raises(SpecError):
            parse_bytes_or_percent(bad) if bad != "10" else parse_limits("10")


# ---- memory view -----------------------------------------------------------------

def test_memory_view_is_sane_and_json_command_works(capsys):
    v = memory.read_view()
    assert 0 < v.available <= v.total and v.source in ("host", "cgroup", "wsl")
    assert cli.main(["memory", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["budget_bytes"] == max(0, d["available"] - d["floor_bytes"]) and d["harness_version"]
    assert cli.main(["memory"]) == 0 and "watchdog floor" in capsys.readouterr().out


def test_cgroup_limit_is_what_the_run_faces(tmp_path, monkeypatch):
    (tmp_path / "memory.max").write_text(str(1 * GIB))
    (tmp_path / "memory.current").write_text(str(700 * MIB))
    (tmp_path / "memory.stat").write_text("anon 100\ninactive_file %d\n" % (200 * MIB))
    (tmp_path / "memory.swap.max").write_text(str(1 * GIB))
    (tmp_path / "memory.swap.current").write_text(str(5 * MIB))
    st = memory._cgroup_state(str(tmp_path))
    assert st["limit"] == GIB and st["used"] == 500 * MIB and st["swap_used"] == 5 * MIB
    (tmp_path / "memory.max").write_text("max")
    assert memory._cgroup_state(str(tmp_path)) is None


# ---- running under the watchdog (safe on any machine: nothing here allocates memory) ----

def test_time_cap_stops_the_run_and_the_record_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    t0 = time.time()
    code = cli.main(["--time-limit", "1", "--note", "t", "--", PY, "-c", "import time; time.sleep(60)"])
    assert time.time() - t0 < 15 and code == 124
    (rec,) = lines(tmp_path / "log.jsonl")
    wd = rec["watchdog"]
    assert wd["stopped"] and wd["reason"] == "time-limit" and wd["enabled"]
    assert wd["rules"]["time_limit_seconds"] == 1.0 and wd["rules"]["mem_floor_bytes"] > 0
    assert wd["min_available_bytes"] > 0 and wd["max_swap_growth_bytes"] >= 0 and wd["memory_source"]
    assert "STOPPED BY THE WATCHDOG" in capsys.readouterr().err
    assert chain.verify(str(tmp_path / "log.jsonl")).ok


def test_the_whole_process_tree_is_stopped(tmp_path):
    pidfile = tmp_path / "pids"
    inner = f"import os, time; open({str(pidfile)!r}, 'a').write(str(os.getpid()) + chr(10)); time.sleep(60)"
    outer = (f"import subprocess, sys, os, time; open({str(pidfile)!r}, 'a').write(str(os.getpid()) + chr(10)); "
             f"subprocess.Popen([sys.executable, '-c', {inner!r}]); time.sleep(60)")
    from hpc_run.watchdog import parse_limits as pl
    run([PY, "-c", outer], limits=pl(None, None, "2"))
    pids = [int(x) for x in pidfile.read_text().split()]
    assert len(pids) == 2
    time.sleep(0.3)
    assert not any(psutil.pid_exists(p) and psutil.Process(p).status() != psutil.STATUS_ZOMBIE for p in pids)


def test_a_run_that_stays_inside_the_rules_is_not_stopped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    assert cli.main(["--watch", "--", PY, "-c", "print('fine')"]) == 0
    (rec,) = lines(tmp_path / "log.jsonl")
    assert rec["watchdog"]["stopped"] is False and rec["watchdog"]["reason"] is None


def test_refuses_to_start_when_memory_is_already_below_the_floor(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    real = memory.read_view()
    real.available = 100 * MIB
    monkeypatch.setattr(memory, "read_view", lambda *a, **k: real)
    assert cli.main(["--watch", "--", PY, "-c", "open('ran', 'w')"]) == 3
    assert "already short of memory" in capsys.readouterr().err
    assert not (tmp_path / "ran").exists() and not (tmp_path / "log.jsonl").exists()


def test_bad_watchdog_value_is_a_sentence(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    assert cli.main(["--mem-floor", "lots", "--", PY, "-c", "pass"]) == 2
    assert "I do not understand 'lots'" in capsys.readouterr().err


def test_no_watchdog_means_null_field(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    cli.main(["--", PY, "-c", "pass"])
    assert lines(tmp_path / "log.jsonl")[0]["watchdog"] is None


# ---- output fingerprint ------------------------------------------------------------

def test_record_has_output_hash_and_tail(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    prog = "import sys; print('first'); sys.stderr.write('oops\\n'); sys.stderr.flush(); print('RESULT sig=abc123')"
    assert cli.main(["--", PY, "-c", prog]) == 0
    (rec,) = lines(tmp_path / "log.jsonl")
    assert rec["output_tail"].rstrip("\r\n").endswith("RESULT sig=abc123") and "oops" in rec["output_tail"]
    assert rec["schema"] == 2 and rec["output_bytes"] == len(rec["output_tail"].encode())
    assert rec["output_sha256"] == hashlib.sha256(rec["output_tail"].encode()).hexdigest()
    assert "RESULT sig=abc123" in capfd.readouterr().out    # still shown live
    assert chain.verify(str(tmp_path / "log.jsonl")).ok


def test_tail_keeps_only_the_last_2_kib_but_hashes_everything(tmp_path):
    m = run([PY, "-c", "print('A' * 100000); print('END')"])
    assert len(m["output_tail"].encode()) == 2048 and m["output_tail"].rstrip("\r\n").endswith("END")
    assert m["output_bytes"] in (100000 + 1 + 4, 100000 + 2 + 5) and len(m["output_sha256"]) == 64


def test_no_capture_leaves_the_fields_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    cli.main(["--no-capture", "--", PY, "-c", "print('x')"])
    rec = lines(tmp_path / "log.jsonl")[0]
    assert rec["output_sha256"] is None and rec["output_tail"] is None


def test_output_hash_is_not_proof_the_limit_is_pinned(tmp_path, monkeypatch):
    """A forger who recomputes the chain can write any tail and its hash. The fields help only because the
    lab's RESULT line depends on the class word, which is unknown before class."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HPC_LOG", str(tmp_path / "log.jsonl"))
    cli.main(["--", PY, "-c", "print('hello')"])
    rec = lines(tmp_path / "log.jsonl")[0]
    rec["output_tail"] = "RESULT sig=forged\n"
    rec["output_sha256"] = hashlib.sha256(rec["output_tail"].encode()).hexdigest()
    rec["hash"] = chain.record_hash(rec)
    (tmp_path / "log.jsonl").write_text(json.dumps(rec) + "\n")
    assert chain.verify(str(tmp_path / "log.jsonl")).ok


# ---- integration: a memory-hungry child under a tight floor inside a capped container ----

HUNGRY = r"""
import time
chunks = []
for i in range(400):
    b = bytearray(16 * 1024 * 1024)
    b[::4096] = b'\x01' * len(b[::4096])   # touch every page so it is really resident
    chunks.append(b)
    time.sleep(0.02)
print("NOT STOPPED: allocated", len(chunks) * 16, "MiB")
"""


def _docker_ok():
    if os.environ.get("HPC_DOCKER_TESTS") != "1" or sys.platform != "linux" or not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _docker_ok(), reason="set HPC_DOCKER_TESTS=1 on a Linux machine with Docker to run this")
def test_watchdog_stops_a_hungry_child_inside_a_capped_container(tmp_path):
    """The 'machine' is a container with a hard 600 MiB limit and no extra swap. The child wants 6 GiB.
    The watchdog must stop it at the floor, long before the kernel's out-of-memory killer would."""
    (tmp_path / "hungry.py").write_text(HUNGRY)
    image = os.environ.get("HPC_TEST_IMAGE", "python:3.12-slim")
    script = (
        "pip install -q --no-cache-dir psutil >/dev/null 2>&1 && "
        "python -m hpc_run --log /out/log.jsonl --mem-floor 40% --swap-limit off --time-limit 60 --note hungry -- python /out/hungry.py; "
        "echo exit=$?"
    )
    r = subprocess.run(
        ["docker", "run", "--rm", "--memory", "600m", "--memory-swap", "600m",
         "-e", "PYTHONPATH=/src", "-e", "HOME=/tmp", "-v", f"{SRC}:/src:ro", "-v", f"{tmp_path}:/out",
         image, "sh", "-c", script],
        capture_output=True, text=True, timeout=240)
    out = r.stdout + r.stderr
    (rec,) = lines(tmp_path / "log.jsonl")
    wd = rec["watchdog"]
    assert wd["stopped"] and wd["reason"] == "memory-floor", out
    assert wd["memory_source"] == "cgroup" and wd["ram_seen_bytes"] == 600 * MIB
    assert rec["mem_limit_bytes"] == 600 * MIB
    assert rec["killed_by_signal"] == "SIGTERM"                  # stopped by us, not by the kernel's SIGKILL
    assert wd["min_available_bytes"] >= 0 and wd["stopped_at_seconds"] < 30
    assert rec["peak_rss_tree_bytes"] < 600 * MIB                # never reached the wall
    assert "NOT STOPPED" not in (rec["output_tail"] or "")
    assert "exit=125" in out
    assert chain.verify(str(tmp_path / "log.jsonl")).ok
