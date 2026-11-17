import pytest

from conftest import OK, git, scenario
from harness.cli import main
from harness.git import is_clean
from harness.run import run_task
from harness.state import DONE, STOPPED, load_state
from harness.task import TaskFiles


def test_full_run_passes_final(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 0
    s = load_state(TaskFiles(harness_repo, "demo").state_path, [1, 2])
    assert [s.steps[n].status for n in (1, 2)] == [DONE, DONE] and s.final.status == DONE


def test_final_failure_stops(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])  # impl.txt 에 final-ok 없음
    assert run_task(harness_repo, "demo", out=lambda s: None) == 1
    s = load_state(TaskFiles(harness_repo, "demo").state_path, [1, 2])
    assert (s.final.status, s.final.reason) == (STOPPED, "final_failed")


@pytest.mark.parametrize("breaker,needle", [
    (lambda r: (r / "work/demo/design.md").write_text("# 설계\n## 미결 사항\n- 미정\n"), "미결"),
    (lambda r: (r / "dirty.txt").write_text("x"), "커밋"),
    (lambda r: git(r, "checkout", "-q", "main"), "harness/demo"),
])
def test_start_refusals(harness_repo, tmp_path, monkeypatch, breaker, needle):
    scenario(tmp_path, monkeypatch, [OK])
    breaker(harness_repo)
    if needle == "미결":
        git(harness_repo, "commit", "-qam", "open item")
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 2
    assert needle in "\n".join(lines)


def test_refuses_when_state_not_ignored(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])
    (harness_repo / ".gitignore").write_text("")
    git(harness_repo, "commit", "-qam", "drop ignore")
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 2
    assert "gitignore" in "\n".join(lines)


def test_resume_starts_at_stopped_step(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK, {"report": {"summary": "s", "blocked": {"reason": "r"}}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 1
    d2 = scenario(tmp_path / "second", monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 0
    assert "step 2" in (d2 / "prompt-1.md").read_text().lower() and not (d2 / "prompt-2.md").exists()


def test_from_reverts_step_commits(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok", "tests/test_step.py": "old"}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 0
    scenario(tmp_path / "second", monkeypatch, [{**OK, "write": {"impl.txt": "final-ok", "tests/test_step.py": "new"}}])
    assert run_task(harness_repo, "demo", from_step=1, out=lambda s: None) == 0
    assert (harness_repo / "tests/test_step.py").read_text() == "new"  # 이전 step 테스트가 보호되지 않음
    assert "Revert" in git(harness_repo, "log", "--oneline")


def test_from_revert_conflict_leaves_state(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    run_task(harness_repo, "demo", out=lambda s: None)
    (harness_repo / "impl.txt").write_text("human edit")
    git(harness_repo, "commit", "-qam", "human")
    assert run_task(harness_repo, "demo", from_step=1, out=lambda s: None) == 1
    s = load_state(TaskFiles(harness_repo, "demo").state_path, [1, 2])
    assert s.steps[1].status == DONE and is_clean(harness_repo)


def test_from_unknown_step_refused(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])
    assert run_task(harness_repo, "demo", from_step=9, out=lambda s: None) == 2


def test_cli_run_wires_from(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])
    monkeypatch.chdir(harness_repo)
    assert main(["run", "demo", "--from", "9"]) == 2


def test_preexisting_ignored_file_under_guarded_survives(harness_repo, tmp_path, monkeypatch):
    p = harness_repo / ".gitignore"
    p.write_text(p.read_text() + ".env.local\n")
    git(harness_repo, "commit", "-qam", "ignore env")
    env = harness_repo / "tests/guarded/.env.local"
    env.parent.mkdir(parents=True, exist_ok=True)
    env.write_text("SECRET=1\n")
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 0
    assert env.read_text() == "SECRET=1\n"


def test_git_error_mid_run_saves_state_and_cleans(harness_repo, tmp_path, monkeypatch):
    hook = harness_repo / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\necho hook says no >&2\nexit 1\n")
    hook.chmod(0o755)
    scenario(tmp_path, monkeypatch, [OK])
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 1
    s = load_state(TaskFiles(harness_repo, "demo").state_path, [1, 2])
    assert (s.steps[1].status, s.steps[1].reason) == (STOPPED, "failed")
    assert "hook says no" in s.steps[1].detail
    assert is_clean(harness_repo) and not (harness_repo / "impl.txt").exists()
    assert "hook" in "\n".join(lines)
    assert (TaskFiles(harness_repo, "demo").runs_dir / "step1-stopped.patch").exists()


def test_git_error_in_final_commit_saves_state(harness_repo, tmp_path, monkeypatch):
    import harness.run as run_mod

    def boom(*a, **k):
        raise run_mod.GitError("commit 실패")
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    real = run_mod.run_stage

    def stage(cfg, root, name, log=None):
        if name == "final":
            monkeypatch.setattr(run_mod, "commit_all", boom, raising=False)
            monkeypatch.setattr(run_mod, "commit_paths", boom, raising=False)
        return real(cfg, root, name, log)
    monkeypatch.setattr(run_mod, "run_stage", stage)
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 1
    s = load_state(TaskFiles(harness_repo, "demo").state_path, [1, 2])
    assert (s.final.status, s.final.reason) == (STOPPED, "failed")
    assert "commit 실패" in s.final.detail


def test_final_commit_only_stages_reports(harness_repo, tmp_path, monkeypatch):
    cfg = harness_repo / ".harness/config.toml"
    marker = "sys.exit(0 if 'final-ok' in open('impl.txt').read() else 1)"
    text = cfg.read_text()
    assert marker in text
    cfg.write_text(text.replace(marker, "open('stray.txt','w').write('x'); " + marker))
    git(harness_repo, "commit", "-qam", "final writes stray")
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 0
    assert "stray.txt" not in git(harness_repo, "ls-tree", "-r", "--name-only", "HEAD")
    assert (harness_repo / "stray.txt").exists()
    assert "stray.txt" in "\n".join(lines)


def test_leftover_state_temp_file_does_not_block_run(harness_repo, tmp_path, monkeypatch):
    (harness_repo / "work/demo/state.json.abc123.tmp").write_text("{")
    scenario(tmp_path, monkeypatch, [{**OK, "write": {"impl.txt": "final-ok"}}])
    assert run_task(harness_repo, "demo", out=lambda s: None) == 0


def test_refuses_when_state_temp_not_ignored(harness_repo, tmp_path, monkeypatch):
    scenario(tmp_path, monkeypatch, [OK])
    (harness_repo / ".gitignore").write_text("work/*/state.json\nwork/*/runs/\n")
    git(harness_repo, "commit", "-qam", "old ignore")
    lines = []
    assert run_task(harness_repo, "demo", out=lines.append) == 2
    assert "state.json.*" in "\n".join(lines)
