import pytest

from harness.config import Config
from harness.git import head
from harness.tamper import IgnoreRules, find_violations

from conftest import git


def cfg():
    return Config("2.0.0", {}, {"step": [], "final": []}, ["tests/**"], ["tests/guarded/**", ".harness/**"], "", 3, 1800)


def setup(repo):
    for p in ["tests/test_a.py", "tests/guarded/test_g.py", ".harness/workflow.md", "src/a.py"]:
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    return head(repo)


def test_modify_existing_test_and_guarded(git_repo):
    start = setup(git_repo)
    (git_repo / "tests/test_a.py").write_text("weakened")
    (git_repo / ".harness/workflow.md").unlink()
    (git_repo / "tests/guarded/new_g.py").write_text("x")
    assert find_violations(git_repo, start, cfg()) == [
        ".harness/workflow.md",
        "tests/guarded/new_g.py",
        "tests/test_a.py",
    ]


def test_new_test_and_source_changes_allowed(git_repo):
    start = setup(git_repo)
    (git_repo / "tests/test_new.py").write_text("x")
    (git_repo / "src/a.py").write_text("y")
    assert find_violations(git_repo, start, cfg()) == []


def test_guarded_match_is_case_insensitive(git_repo, monkeypatch):
    # git은 에이전트가 쓴 대소문자 그대로 보고한다(대소문자 비구분 FS 우회 시나리오).
    start = setup(git_repo)
    monkeypatch.setattr("harness.tamper.changes_since", lambda r, s: [("A", "Tests/Guarded/x.py")])
    assert find_violations(git_repo, start, cfg()) == ["Tests/Guarded/x.py"]


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_index_flag_cannot_hide_test_edit(git_repo, flag):
    start = setup(git_repo)
    git(git_repo, "update-index", flag, "tests/test_a.py", "tests/guarded/test_g.py")
    (git_repo / "tests/test_a.py").write_text("weakened")
    (git_repo / "tests/guarded/test_g.py").unlink()
    assert find_violations(git_repo, start, cfg()) == [
        "tests/guarded/test_g.py",
        "tests/test_a.py",
    ]


def test_gitignore_changes_are_reported(git_repo):
    start = setup(git_repo)
    (git_repo / ".gitignore").write_text("tests/guarded/x\n")
    (git_repo / "src/.gitignore").write_text("x\n")
    (git_repo / "tests/guarded/x").write_text("x")
    assert find_violations(git_repo, start, cfg()) == [".gitignore", "src/.gitignore"]


def guarded(path):
    return path.startswith("tests/guarded/")


def test_self_ignoring_gitignore_hiding_protected_files_is_caught_and_removed(git_repo):
    setup(git_repo)
    rules = IgnoreRules.take(git_repo, guarded)
    (git_repo / "tests/guarded/h").mkdir()
    (git_repo / "tests/guarded/h/.gitignore").write_text("*\n")
    (git_repo / "tests/guarded/h/x.py").write_text("x")
    assert rules.restore_changed(git_repo) == ["tests/guarded/h/.gitignore"]
    assert not (git_repo / "tests/guarded/h/.gitignore").exists()


def test_tool_cache_gitignore_outside_protected_paths_is_kept(git_repo):
    setup(git_repo)
    rules = IgnoreRules.take(git_repo, guarded)
    (git_repo / ".pytest_cache/v").mkdir(parents=True)
    (git_repo / ".pytest_cache/.gitignore").write_text("*\n")
    (git_repo / ".pytest_cache/CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n")
    (git_repo / ".pytest_cache/v/nodeids").write_text("[]")
    assert rules.restore_changed(git_repo) == []
    assert (git_repo / ".pytest_cache/.gitignore").exists()


def test_tagged_cache_dir_hiding_protected_files_is_caught(git_repo):
    setup(git_repo)
    rules = IgnoreRules.take(git_repo, guarded)
    (git_repo / "tests/guarded/h").mkdir()
    (git_repo / "tests/guarded/h/.gitignore").write_text("*\n")
    (git_repo / "tests/guarded/h/CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n")
    (git_repo / "tests/guarded/h/x.py").write_text("x")
    assert rules.restore_changed(git_repo) == ["tests/guarded/h/.gitignore"]


def test_preexisting_hidden_gitignore_is_kept_and_restored(git_repo):
    setup(git_repo)
    (git_repo / "src/.gitignore").write_text("*\n")
    rules = IgnoreRules.take(git_repo, guarded)
    assert rules.restore_changed(git_repo) == []
    (git_repo / "src/.gitignore").write_text("other\n")
    assert rules.restore_changed(git_repo) == ["src/.gitignore"]
    assert (git_repo / "src/.gitignore").read_text() == "*\n"


def test_ignored_files_under_guarded_are_not_reported(git_repo):
    (git_repo / ".gitignore").write_text("__pycache__/\n")
    start = setup(git_repo)
    (git_repo / "tests/guarded/__pycache__").mkdir()
    (git_repo / "tests/guarded/__pycache__/t.pyc").write_text("x")
    assert find_violations(git_repo, start, cfg()) == []
