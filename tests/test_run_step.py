from conftest import OK, ctx, fresh_state, git, scenario
from harness.git import head, is_clean
from harness.run import run_step
from harness.state import DONE, STOPPED
from harness.task import TaskFiles


def test_success_commits_code_and_report(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])
    before = head(harness_repo)
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE and st.commit == head(harness_repo) != before
    assert "work/demo/reports/step1.json" in git(harness_repo, "show", "--name-only", "HEAD")
    assert "feat(demo): step 1 — 첫 step" in git(harness_repo, "log", "-1", "--format=%s")
    assert is_clean(harness_repo)


def test_check_failure_retries_with_output(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [{"write": {"other.txt": "x"}, "report": {"summary": "s"}}, OK])
    assert run_step(ctx(harness_repo), 1, fresh_state(harness_repo)).status == DONE
    assert "== unit" in (d / "prompt-2.md").read_text()


def test_stale_report_is_not_reused(harness_repo, tmp_path, monkeypatch):
    stale = TaskFiles(harness_repo, "demo").report_path(1)
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text('{"summary": "old"}')
    d = scenario(tmp_path, monkeypatch, [{"write": {"impl.txt": "v"}, "report": None}])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == STOPPED and st.reason == "failed"
    assert "report" in (d / "prompt-2.md").read_text()


def test_blocked_stops_immediately(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [{"write": {"impl.txt": "v"}, "report": {"summary": "s", "blocked": {"reason": "API 키 없음"}}}])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert (st.status, st.reason, st.detail) == (STOPPED, "blocked", "API 키 없음")
    assert not (d / "prompt-2.md").exists()


def test_plan_invalid_detail_includes_what_missed(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{"report": {"summary": "s", "plan_invalid": {"reason": "스키마 다름", "what_plan_missed": "마이그레이션"}}}])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.reason == "plan_invalid" and "마이그레이션" in st.detail


def test_tampering_restored_then_fails_after_retries(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [{"write": {"impl.txt": "v", "tests/test_existing.py": "weakened"}, "report": {"summary": "s"}}])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.reason == "failed" and "tests/test_existing.py" in st.detail
    assert "tests/test_existing.py" in (d / "prompt-2.md").read_text()
    assert (harness_repo / "tests/test_existing.py").read_text() != "weakened"


def test_agent_crash_retries(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{"exit": 1, "report": None}, OK])
    assert run_step(ctx(harness_repo), 1, fresh_state(harness_repo)).status == DONE


def test_stop_discards_changes_and_saves_patch(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{"write": {"half.txt": "x"}, "report": {"summary": "s", "blocked": {"reason": "r"}}}])
    run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    runs = TaskFiles(harness_repo, "demo").runs_dir
    assert is_clean(harness_repo) and not (harness_repo / "half.txt").exists()
    assert "half.txt" in (runs / "step1-stopped.patch").read_text()
    assert (runs / "step1-report.json").exists()


def test_previous_reports_reach_next_prompt(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [{**OK, "report": {"summary": "s1", "notes_for_next": ["NOTE-X"]}}, OK])
    state = fresh_state(harness_repo)
    state.steps[1] = run_step(ctx(harness_repo), 1, state)
    run_step(ctx(harness_repo), 2, state)
    assert "NOTE-X" in (d / "prompt-2.md").read_text()
