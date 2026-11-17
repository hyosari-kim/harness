import time

from harness.agent import run_agent


def test_substitutes_prompt_file_and_logs(tmp_path):
    prompt = tmp_path / "my prompt.md"
    prompt.write_text("HELLO")
    log = tmp_path / "runs/a.log"
    r = run_agent("cat {prompt_file}", prompt, tmp_path, 10, log)
    assert not r.failed and "HELLO" in log.read_text()


def test_nonzero_exit_is_failure(tmp_path):
    p = tmp_path / "p"
    p.write_text("")
    r = run_agent("echo oops >&2; exit 4", p, tmp_path, 10, tmp_path / "l")
    assert r.failed and "oops" in r.output_tail


def test_timeout_kills_process_group(tmp_path):
    p = tmp_path / "p"
    p.write_text("")
    marker = tmp_path / "child_alive"
    cmd = f"(sleep 3; touch {marker}) & sleep 30"
    r = run_agent(cmd, p, tmp_path, 1, tmp_path / "l")
    assert r.failed and "타임아웃" in r.output_tail
    time.sleep(3.5)
    assert not marker.exists()


def test_exit_zero_with_lingering_background_process_returns_fast(tmp_path):
    p = tmp_path / "p"
    p.write_text("")
    marker = tmp_path / "bg_alive"
    start = time.monotonic()
    cmd = f"echo done; (sleep 2; touch {marker}) &"
    r = run_agent(cmd, p, tmp_path, 60, tmp_path / "l")
    assert time.monotonic() - start < 5
    assert not r.failed and "done" in r.output_tail
    time.sleep(3)
    assert not marker.exists()


def test_prompt_path_with_single_quote(tmp_path):
    prompt = tmp_path / "it's a prompt.md"
    prompt.write_text("QUOTED")
    r = run_agent("cat {prompt_file}", prompt, tmp_path, 10, tmp_path / "l")
    assert not r.failed and "QUOTED" in r.output_tail
