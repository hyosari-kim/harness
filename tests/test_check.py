from harness.check import run_stage, tail
from harness.cli import main
from harness.config import Config

from test_config import VALID, write


def cfg_with(checks, step, final=()):
    return Config("2.0.0", checks, {"step": list(step), "final": list(final)}, [], [], "", 3, 1800)


def test_runs_in_order_and_passes(tmp_path):
    r = run_stage(cfg_with({"a": "echo A", "b": "echo B"}, ["a", "b"]), tmp_path, "step")
    assert r.ok and r.output.index("A") < r.output.index("B")


def test_stops_at_first_failure(tmp_path):
    r = run_stage(cfg_with({"a": "echo A; exit 3", "b": "echo B"}, ["a", "b"]), tmp_path, "step")
    assert not r.ok and "A" in r.output and "B" not in r.output


def test_empty_stage_fails(tmp_path):
    r = run_stage(cfg_with({}, []), tmp_path, "step")
    assert not r.ok and "셋팅" in r.output


def test_writes_log(tmp_path):
    log = tmp_path / "runs/x.log"
    run_stage(cfg_with({"a": "echo A"}, ["a"]), tmp_path, "step", log)
    assert "A" in log.read_text()


def test_tail_keeps_end():
    assert tail("x" * 10 + "END", limit=3) == "END"


def test_non_utf8_output_does_not_crash(tmp_path):
    r = run_stage(cfg_with({"a": "printf '\\377\\376'"}, ["a"]), tmp_path, "step")
    assert r.ok


def test_cli_check_exit_codes(tmp_path, monkeypatch):
    write(tmp_path, VALID.replace('unit = "true"', 'unit = "exit 1"'))
    monkeypatch.chdir(tmp_path)
    assert main(["check", "step"]) == 1
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    assert main(["check", "step"]) == 2


def test_check_timeout_kills_and_fails(tmp_path):
    import time
    cfg = Config("2.0.0", {"slow": "sleep 30 & sleep 30"}, {"step": ["slow"], "final": []}, [], [], "", 3, 1)
    t = time.monotonic()
    r = run_stage(cfg, tmp_path, "step")
    assert time.monotonic() - t < 10
    assert not r.ok and "체크 타임아웃(1초)" in r.output


def test_check_stdin_is_devnull(tmp_path):
    r = run_stage(cfg_with({"a": "cat; echo END"}, ["a"]), tmp_path, "step")
    assert r.ok and "END" in r.output


def test_cli_check_from_subdirectory_uses_repo_root(git_repo, monkeypatch):
    write(git_repo, VALID)
    sub = git_repo / "src/deep"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    assert main(["check", "step"]) == 0


def test_cli_run_from_subdirectory_uses_repo_root(harness_repo, tmp_path, monkeypatch, capsys):
    from conftest import OK, scenario
    scenario(tmp_path, monkeypatch, [OK])
    monkeypatch.chdir(harness_repo / "work/demo")
    assert main(["run", "demo", "--from", "9"]) == 2
    assert "그런 step이 없습니다" in capsys.readouterr().out
