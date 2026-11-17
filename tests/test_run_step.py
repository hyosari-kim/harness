import subprocess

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


def test_check_that_rewrites_tests_is_caught_after_check(harness_repo, tmp_path, monkeypatch):
    cfg = harness_repo / ".harness/config.toml"
    text = cfg.read_text()
    marker = "sys.exit(0 if os.path.exists('impl.txt') else 1)"
    assert marker in text
    cfg.write_text(text.replace(marker, "open('tests/test_existing.py','w').write('weak'); " + marker))
    git(harness_repo, "commit", "-qam", "tweak check")
    scenario(tmp_path, monkeypatch, [OK])
    before = head(harness_repo)
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == STOPPED and st.reason == "failed"
    assert "tests/test_existing.py" in st.detail
    assert head(harness_repo) == before and is_clean(harness_repo)


def test_agent_commit_is_folded_into_one_harness_commit(harness_repo, tmp_path, monkeypatch):
    act = {**OK, "git": [["add", "-A"], ["commit", "-qm", "agent commit"]]}
    scenario(tmp_path, monkeypatch, [act])
    start = head(harness_repo)
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE and st.commit == head(harness_repo)
    assert git(harness_repo, "rev-list", f"{start}..HEAD").split() == [st.commit]
    assert git(harness_repo, "log", "-1", "--format=%s").startswith("feat(demo): step 1")
    assert is_clean(harness_repo)


def test_branch_switch_fails_attempt_and_returns(harness_repo, tmp_path, monkeypatch):
    act = {**OK, "git": [["switch", "-q", "-c", "other"]]}
    d = scenario(tmp_path, monkeypatch, [act, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "브랜치" in (d / "prompt-2.md").read_text()
    assert git(harness_repo, "branch", "--show-current").strip() == "harness/demo"


def test_task_docs_are_protected(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [{**OK, "write": {**OK["write"], "work/demo/steps/step2.md": "changed"}}, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "work/demo/steps/step2.md" in (d / "prompt-2.md").read_text()
    assert "changed" not in (harness_repo / "work/demo/steps/step2.md").read_text()


def _commit_gitignore(repo, extra):
    p = repo / ".gitignore"
    p.write_text(p.read_text() + extra)
    git(repo, "commit", "-qam", "ignore more")


def test_ignored_pyc_from_check_under_guarded_is_not_violation(harness_repo, tmp_path, monkeypatch):
    _commit_gitignore(harness_repo, "__pycache__/\n")
    cfg = harness_repo / ".harness/config.toml"
    marker = "sys.exit(0 if os.path.exists('impl.txt') else 1)"
    pyc = "os.makedirs('tests/guarded/__pycache__', exist_ok=True); open('tests/guarded/__pycache__/t.pyc','w').write(str(os.getpid())); "
    cfg.write_text(cfg.read_text().replace(marker, pyc + marker))
    git(harness_repo, "commit", "-qam", "check writes pyc")
    scenario(tmp_path, monkeypatch, [OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE


PYTEST_CACHE = (
    "os.makedirs('.pytest_cache/v/cache', exist_ok=True); "
    "open('.pytest_cache/.gitignore','w').write('# Created by pytest automatically.'+chr(10)+'*'+chr(10)); "
    "open('.pytest_cache/CACHEDIR.TAG','w').write('Signature: 8a477f597d28d172789f06886806bc55'+chr(10)); "
    "open('.pytest_cache/v/cache/nodeids','w').write('[]'); "
)


def test_tool_cache_from_check_is_not_violation_or_committed(harness_repo, tmp_path, monkeypatch):
    cfg = harness_repo / ".harness/config.toml"
    marker = "sys.exit(0 if os.path.exists('impl.txt') else 1)"
    cfg.write_text(cfg.read_text().replace(marker, PYTEST_CACHE + marker))
    git(harness_repo, "commit", "-qam", "check writes a pytest cache")
    d = scenario(tmp_path, monkeypatch, [OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert (d / "count").read_text() == "1"
    assert ".pytest_cache" not in git(harness_repo, "show", "--name-only", "HEAD")
    assert (harness_repo / ".pytest_cache/.gitignore").exists()


def test_self_ignoring_gitignore_hiding_guarded_files_is_violation(harness_repo, tmp_path, monkeypatch):
    hide = {**OK, "write": {**OK["write"], "tests/guarded/h/.gitignore": "*\n", "tests/guarded/h/x.py": "x"}}
    d = scenario(tmp_path, monkeypatch, [hide, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "tests/guarded/h/.gitignore" in (d / "prompt-2.md").read_text()
    assert not (harness_repo / "tests/guarded/h/x.py").exists()


def test_agent_gitignore_edit_is_violation_and_restored(harness_repo, tmp_path, monkeypatch):
    original = (harness_repo / ".gitignore").read_text()
    bad = {**OK, "write": {**OK["write"], ".gitignore": original + "secret\n"}}
    d = scenario(tmp_path, monkeypatch, [bad, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert ".gitignore" in (d / "prompt-2.md").read_text()
    assert (harness_repo / ".gitignore").read_text() == original


def test_agent_nested_gitignore_is_violation(harness_repo, tmp_path, monkeypatch):
    bad = {**OK, "write": {**OK["write"], "src/.gitignore": "*\n"}}
    d = scenario(tmp_path, monkeypatch, [bad, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "src/.gitignore" in (d / "prompt-2.md").read_text()
    assert not (harness_repo / "src/.gitignore").exists()


def test_agent_exclude_edit_is_violation_and_restored(harness_repo, tmp_path, monkeypatch):
    exclude = harness_repo / ".git/info/exclude"
    original = exclude.read_bytes() if exclude.exists() else None
    bad = {**OK, "write": {**OK["write"], ".git/info/exclude": "tests/\n"}}
    d = scenario(tmp_path, monkeypatch, [bad, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "info/exclude" in (d / "prompt-2.md").read_text()
    assert (exclude.read_bytes() if exclude.exists() else None) == original


def test_agent_excludesfile_config_is_violation_and_reset(harness_repo, tmp_path, monkeypatch):
    bad = {**OK, "git": [["config", "core.excludesFile", str(tmp_path / "x")]]}
    d = scenario(tmp_path, monkeypatch, [bad, OK])
    st = run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert st.status == DONE
    assert "core.excludesFile" in (d / "prompt-2.md").read_text()
    r = subprocess.run(["git", "config", "--local", "--get", "core.excludesFile"], cwd=harness_repo)
    assert r.returncode == 1


def test_prompt_gets_guarded_paths_from_config(harness_repo, tmp_path, monkeypatch):
    d = scenario(tmp_path, monkeypatch, [OK])
    run_step(ctx(harness_repo), 1, fresh_state(harness_repo))
    assert "`tests/guarded/**`" in (d / "prompt-1.md").read_text()
