import json
import os
import subprocess
import sys

import pytest

from hpc_run import chain, cli, doctor as doctor_mod
from hpc_run.facts import git_state, machine_facts
from hpc_run.runner import run

PY = sys.executable


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = tmp_path / "grp"
    r.mkdir()
    for c in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(r), *c], check=True)
    (r / "a.txt").write_text("a")
    subprocess.run(["git", "-C", str(r), "add", "."], check=True)
    subprocess.run(["git", "-C", str(r), "commit", "-qm", "x"], check=True)
    monkeypatch.chdir(r)
    monkeypatch.delenv("HPC_LOG", raising=False)
    return r


def test_run_logs_one_record_with_all_fields(repo, capfd):
    code = cli.main(["--note", "t", "--", PY, "-c", "print('hi')"])
    assert code == 0
    (rec,) = lines(repo / "hpc-runs.jsonl")
    for k in ["hostname", "os", "arch", "cpu_model", "cores_physical", "cores_logical", "ram_total_bytes",
              "swap_total_bytes", "started_utc", "ended_utc", "wall_seconds", "exit_code", "peak_rss_tree_bytes",
              "command", "git_sha", "git_dirty", "harness_version", "seq", "prev_hash", "hash"]:
        assert k in rec, k
    assert rec["exit_code"] == 0 and rec["seq"] == 1 and rec["prev_hash"] == "0" * 64
    assert rec["started_utc"].endswith("Z") and rec["note"] == "t"
    assert rec["git_dirty"] is False  # the log file itself must not make the tree dirty
    assert len(rec["git_sha"]) == 40
    assert "hi" in capfd.readouterr().out


def test_exit_code_is_recorded_and_passed_through(repo):
    assert cli.main(["--", PY, "-c", "import sys; sys.exit(7)"]) == 7
    assert lines(repo / "hpc-runs.jsonl")[0]["exit_code"] == 7


def test_dirty_flag(repo):
    (repo / "a.txt").write_text("changed")
    cli.main(["--", PY, "-c", "pass"])
    assert lines(repo / "hpc-runs.jsonl")[0]["git_dirty"] is True


def test_command_not_found_is_a_sentence_and_logs_nothing(repo, capsys):
    assert cli.main(["--", "definitely-not-a-program-xyz"]) == 127
    err = capsys.readouterr().err
    assert "cannot find the program" in err and "Traceback" not in err
    assert not (repo / "hpc-runs.jsonl").exists() or (repo / "hpc-runs.jsonl").stat().st_size == 0


def test_no_command_prints_usage(repo, capsys):
    assert cli.main(["--"]) == 2
    assert "nothing to run" in capsys.readouterr().err


def test_peak_rss_sees_a_grandchild(repo):
    # child spawns a grandchild that holds ~150 MB; the tree peak must include it
    inner = "import time; x = bytearray(150*2**20); x[::4096] = b'a'*len(x[::4096]); time.sleep(1.0)"
    outer = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {inner!r}])"
    m = run([PY, "-c", outer], interval=0.05)
    assert m["peak_rss_tree_bytes"] >= 140 * 2**20
    assert m["peak_processes"] >= 2


@pytest.mark.skipif(os.name == "nt", reason="signals are POSIX")
def test_killed_by_signal(repo, capsys):
    code = cli.main(["--", PY, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"])
    assert code == 137
    rec = lines(repo / "hpc-runs.jsonl")[0]
    assert rec["exit_code"] == -9 and rec["killed_by_signal"] == "SIGKILL"
    assert "out-of-memory" in capsys.readouterr().err


def test_chain_links_and_verifies(repo):
    for _ in range(3):
        cli.main(["--", PY, "-c", "pass"])
    recs = lines(repo / "hpc-runs.jsonl")
    assert [r["seq"] for r in recs] == [1, 2, 3]
    assert recs[1]["prev_hash"] == recs[0]["hash"] and recs[2]["prev_hash"] == recs[1]["hash"]
    assert chain.verify(str(repo / "hpc-runs.jsonl")).ok


def _make(repo, n=3):
    for _ in range(n):
        cli.main(["--", PY, "-c", "pass"])
    return repo / "hpc-runs.jsonl"


def test_edit_is_detected(repo):
    p = _make(repo)
    p.write_text(p.read_text().replace('"exit_code":0', '"exit_code":1').replace('"exit_code": 0', '"exit_code": 1'))
    v = chain.verify(str(p))
    assert not v.ok and any("edited" in x for x in v.problems)


def test_deleted_middle_record_is_detected(repo):
    p = _make(repo)
    ls = p.read_text().splitlines()
    p.write_text("\n".join([ls[0], ls[2]]) + "\n")
    assert not chain.verify(str(p)).ok


def test_reorder_is_detected(repo):
    p = _make(repo)
    ls = p.read_text().splitlines()
    p.write_text("\n".join([ls[1], ls[0], ls[2]]) + "\n")
    assert not chain.verify(str(p)).ok


def test_tail_truncation_is_NOT_detected(repo):
    """Documented limit: dropping the newest records leaves a valid shorter chain."""
    p = _make(repo)
    ls = p.read_text().splitlines()
    p.write_text("\n".join(ls[:2]) + "\n")
    assert chain.verify(str(p)).ok


def test_full_rewrite_is_NOT_detected(repo):
    """Documented limit: someone who recomputes every hash produces a valid log."""
    p = _make(repo, 2)
    recs = lines(p)
    prev = "0" * 64
    out = []
    for r in recs:
        r["wall_seconds"] = 0.001
        r["prev_hash"] = prev
        r["hash"] = chain.record_hash(r)
        prev = r["hash"]
        out.append(json.dumps(r))
    p.write_text("\n".join(out) + "\n")
    assert chain.verify(str(p)).ok


def test_verify_command_and_garbage_line(repo, capsys):
    p = _make(repo, 1)
    with open(p, "a") as f:
        f.write("this is not json\n")
    assert cli.main(["verify", str(p)]) == 1
    assert "not valid JSON" in capsys.readouterr().out


def test_missing_trailing_newline_does_not_glue_records(repo):
    p = _make(repo, 1)
    p.write_bytes(p.read_bytes().rstrip(b"\n"))
    cli.main(["--", PY, "-c", "pass"])
    assert len(lines(p)) == 2 and chain.verify(str(p)).ok


def test_not_in_a_repo_warns_but_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HPC_LOG", raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert cli.main(["--", PY, "-c", "pass"]) == 0
    assert "not inside a git repo" in capsys.readouterr().err
    assert lines(tmp_path / "hpc-runs.jsonl")[0]["git_sha"] is None


def test_unwritable_log_fails_before_running(repo, capsys):
    code = cli.main(["--log", str(repo / "nope" / "x.jsonl"), "--", PY, "-c", "open('ran','w')"])
    assert code == 2 and not (repo / "ran").exists()
    assert "folder for the log does not exist" in capsys.readouterr().err


def test_credentials_stripped_from_remote(repo):
    subprocess.run(["git", "remote", "add", "origin", "https://user:tok3n@github.com/o/r.git"], check=True)
    assert git_state()["git_remote"] == "https://github.com/o/r.git"


def test_machine_facts_sane():
    f = machine_facts()
    assert f["cores_logical"] >= 1 and f["ram_total_bytes"] > 2**28 and f["hostname"] and f["cpu_model"]
    assert not f["cpu_model"].isdigit()


def test_doctor_runs_and_reports_pass_fail(capsys):
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "Your machine" in out and ("PASS" in out or "FAIL" in out) and "RESULT:" in out
    assert code in (0, 1)


def test_doctor_json(capsys):
    cli.main(["doctor", "--json"])
    d = json.loads(capsys.readouterr().out)
    assert "checks" in d and "machine" in d


def test_doctor_fails_loudly_when_tools_missing(monkeypatch, capsys):
    monkeypatch.setenv("PATH", os.devnull)
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert code == 1 and "FAIL  git installed" in out and "FAIL  docker installed" in out


# ---- doctor: disk thresholds, actionable failures, proof line ------------------

GIB = 2**30


def _disk(monkeypatch, free_gib):
    class U:
        free = int(free_gib * GIB)
    monkeypatch.setattr(doctor_mod.shutil, "disk_usage", lambda _p: U)


def _disk_check(free_gib, monkeypatch):
    _disk(monkeypatch, free_gib)
    facts = machine_facts()
    return next(c for c in doctor_mod.run_checks(facts) if c.name == "free disk space")


@pytest.mark.parametrize("free,status", [(25, "PASS"), (20, "PASS"), (19.9, "WARN"), (10, "WARN"), (9.9, "FAIL"), (0.5, "FAIL")])
def test_disk_thresholds(monkeypatch, free, status):
    assert _disk_check(free, monkeypatch).status == status


def test_disk_warn_still_exits_zero_and_fail_exits_one(monkeypatch, capsys):
    monkeypatch.setattr(doctor_mod, "run_checks", lambda facts: [doctor_mod.Check("x", "WARN", "d", "Free more.")])
    assert doctor_mod.doctor() == 0
    out = capsys.readouterr().out
    assert "1 WARN" in out and out.strip().splitlines()[-1].startswith("HPC-PROOF v1 | PASS+WARN")
    monkeypatch.setattr(doctor_mod, "run_checks", lambda facts: [doctor_mod.Check("x", "FAIL", "d", "Do the thing.")])
    assert doctor_mod.doctor() == 1


@pytest.mark.parametrize("os_name,tags", [("Linux", []), ("Linux", ["wsl"]), ("Darwin", []), ("Windows", [])])
def test_every_failure_ends_with_one_action(monkeypatch, os_name, tags):
    monkeypatch.setenv("PATH", os.devnull)
    _disk(monkeypatch, 1)
    facts = {**machine_facts(), "os": os_name, "env_tags": tags}
    bad = [c for c in doctor_mod.run_checks(facts) if c.status != "PASS"]
    assert len(bad) >= 4
    for c in bad:
        assert c.fix.strip(), c.name
        assert "." not in c.fix.strip()[-1:], f"{c.name}: fix should not end mid-thought: {c.fix}"


def test_plain_windows_is_told_to_open_ubuntu(monkeypatch):
    facts = {**machine_facts(), "os": "Windows", "env_tags": []}
    c = next(c for c in doctor_mod.run_checks(facts) if c.name.startswith("running inside Ubuntu"))
    assert c.status == "FAIL" and "Ubuntu" in c.fix


def test_proof_line_is_last_line_and_checks_out(capsys, monkeypatch):
    monkeypatch.setattr(doctor_mod, "run_checks", lambda facts: [doctor_mod.Check("docker is running", "PASS", "engine 29.1.0, x86_64, 8.0 GiB visible to Docker"),
                                                               doctor_mod.Check("free disk space", "PASS", "40.0 GiB free here (needs 10, 20 is comfortable)")])
    assert doctor_mod.doctor() == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("HPC-PROOF v1 | PASS | ") and "docker 29.1.0" in last and "40.0 GiB free" in last
    assert doctor_mod.check_proof(last)[0] is True
    assert cli.main(["check-proof", last]) == 0


def test_proof_line_detects_edits_and_cuts(monkeypatch):
    facts = machine_facts()
    line = doctor_mod.proof_line(facts, [doctor_mod.Check("x", "PASS", "")], now="2026-01-10T20:00:00.000Z")
    assert doctor_mod.check_proof(line)[0]
    assert not doctor_mod.check_proof(line.replace("PASS", "WARN", 1))[0]
    assert not doctor_mod.check_proof(line.replace(facts["hostname"], "someone-else", 1))[0]
    assert not doctor_mod.check_proof(line.rsplit(" | ", 1)[0])[0]  # code cut off
    assert not doctor_mod.check_proof("hello")[0]


def test_proof_code_depends_on_the_run(monkeypatch):
    facts = machine_facts()
    c = [doctor_mod.Check("x", "PASS", "")]
    a = doctor_mod.proof_line(facts, c, now="2026-01-10T20:00:00.000Z")
    b = doctor_mod.proof_line(facts, c, now="2026-01-10T20:01:00.000Z")
    assert a != b and a.split("code ")[1] != b.split("code ")[1]


def test_proof_check_honestly_accepts_a_forged_but_consistent_line():
    # pins the documented limit: the code ties a line to itself, it does not prove the machine
    body = "HPC-PROOF v1 | PASS | 2026-01-10T20:00Z | fake | Fake OS x86_64 | 99 cores, 999.0 GiB RAM | docker 1.0 | 99.0 GiB free | bse-hpc-run 0.2.0"
    assert doctor_mod.check_proof(f"{body} | code {doctor_mod.proof_code(body)}")[0] is True


def test_failed_run_prints_no_proof_and_names_the_first_action(monkeypatch, capsys):
    monkeypatch.setattr(doctor_mod, "run_checks", lambda facts: [doctor_mod.Check("git installed", "FAIL", "gone", "Install git, then run the self-check again")])
    assert doctor_mod.doctor() == 1
    out = capsys.readouterr().out
    assert "HPC-PROOF" not in out and out.strip().splitlines()[-1] == "  Install git, then run the self-check again"
    ok, msg = doctor_mod.check_proof("HPC-PROOF v1 | FAIL | x | h | o | c | d | k | v | code 0000-0000")
    assert not ok


def test_doctor_json_has_status_and_proof(capsys):
    cli.main(["doctor", "--json"])
    d = json.loads(capsys.readouterr().out)
    assert all(c["status"] in ("PASS", "WARN", "FAIL") for c in d["checks"]) and d["proof"].startswith("HPC-PROOF v1")


def test_errors_end_with_an_action(repo, capsys):
    assert cli.main(["verify", str(repo / "missing.jsonl")]) == 2
    assert "Run a command with bse-hpc-run first" in capsys.readouterr().err


# ---- per-OS checks: these are the ones CI runs on macOS and Windows -------------

def test_cpu_model_is_known_on_this_os():
    assert machine_facts()["cpu_model"] != "unknown"


def test_kernel_peak_is_posix_only(repo):
    m = run([PY, "-c", "pass"])
    if os.name == "nt":
        assert m["peak_rss_kernel_bytes"] is None
    else:
        assert m["peak_rss_kernel_bytes"] and m["peak_rss_kernel_bytes"] > 0


def test_doctor_names_the_os_correctly(capsys):
    cli.main(["doctor", "--json"])
    d = json.loads(capsys.readouterr().out)
    assert d["machine"]["os"] in ("Linux", "Darwin", "Windows")
    on_windows = any(c["name"].startswith("running inside Ubuntu") for c in d["checks"])
    assert on_windows == (os.name == "nt")
