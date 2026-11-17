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
