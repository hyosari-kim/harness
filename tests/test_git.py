import pytest

from harness.git import (
    GitError,
    changes_since,
    commit_all,
    current_branch,
    discard_changes,
    head,
    is_clean,
    is_repo,
    restore,
    revert,
    tracked_files,
)

from conftest import git


def test_basics(git_repo, tmp_path):
    assert is_repo(git_repo)
    assert not is_repo(tmp_path)
    assert current_branch(git_repo) == "main"
    assert tracked_files(git_repo, head(git_repo)) == {"README.md"}
    assert is_clean(git_repo)
    (git_repo / "u.txt").write_text("u")
    assert not is_clean(git_repo)


def test_git_error(tmp_path):
    with pytest.raises(GitError):
        head(tmp_path)


def test_changes_since_reports_add_modify_delete(git_repo):
    start = head(git_repo)
    (git_repo / "README.md").write_text("changed\n")
    (git_repo / "new.txt").write_text("n\n")
    assert sorted(changes_since(git_repo, start)) == [("A", "new.txt"), ("M", "README.md")]
    (git_repo / "README.md").unlink()
    assert ("D", "README.md") in changes_since(git_repo, start)


def test_changes_since_raw_paths(git_repo):
    start = head(git_repo)
    for name in ["한글 파일.txt", "a b.txt", "nl\nname.txt"]:
        (git_repo / name).write_text("n")
    (git_repo / "dir").mkdir()
    (git_repo / "dir" / "é.txt").write_text("n")
    assert sorted(changes_since(git_repo, start)) == sorted(
        [("A", "한글 파일.txt"), ("A", "a b.txt"), ("A", "nl\nname.txt"), ("A", "dir/é.txt")]
    )
    git(git_repo, "add", "-A")
    assert ("A", "한글 파일.txt") in changes_since(git_repo, start)


def test_restore_reverts_modified_and_removes_added(git_repo):
    start = head(git_repo)
    (git_repo / "README.md").write_text("changed\n"); (git_repo / "new.txt").write_text("n")
    restore(git_repo, start, ["README.md", "new.txt"])
    assert (git_repo / "README.md").read_text() == "x\n"
    assert not (git_repo / "new.txt").exists()


def test_discard_changes_saves_patch_and_cleans(git_repo, tmp_path):
    (git_repo / ".gitignore").write_text("ignored.txt\n"); git(git_repo, "add", "-A"); git(git_repo, "commit", "-qm", "ig")
    start = head(git_repo)
    (git_repo / "new.txt").write_text("n"); (git_repo / "ignored.txt").write_text("keep")
    patch = tmp_path / "p.patch"
    discard_changes(git_repo, start, patch)
    assert is_clean(git_repo) and "new.txt" in patch.read_text()
    assert (git_repo / "ignored.txt").exists()


def test_commit_all_returns_none_when_nothing(git_repo):
    assert commit_all(git_repo, "noop") is None
    (git_repo / "a").write_text("a")
    sha = commit_all(git_repo, "add a")
    assert sha == head(git_repo)


def test_revert_conflict_rolls_back_whole_sequence(git_repo):
    (git_repo / "a").write_text("1"); s1 = commit_all(git_repo, "a1")
    (git_repo / "b").write_text("1"); s2 = commit_all(git_repo, "b1")
    (git_repo / "a").write_text("2"); commit_all(git_repo, "a2 by human")
    before = head(git_repo)
    assert revert(git_repo, [s2, s1]) is False
    assert head(git_repo) == before and is_clean(git_repo)


def test_revert_success(git_repo):
    (git_repo / "a").write_text("1"); s1 = commit_all(git_repo, "a1")
    assert revert(git_repo, [s1]) is True and not (git_repo / "a").exists()


def test_revert_empty(git_repo):
    assert revert(git_repo, []) is True


def test_discard_changes_patch_preserves_crlf_bytes(git_repo, tmp_path):
    (git_repo / "c.txt").write_bytes(b"x\r\n")
    commit_all(git_repo, "crlf")
    start = head(git_repo)
    (git_repo / "c.txt").write_bytes(b"x\r\ny\r\n")
    patch = tmp_path / "p.patch"
    discard_changes(git_repo, start, patch)
    assert b"+y\r\n" in patch.read_bytes()
    assert (git_repo / "c.txt").read_bytes() == b"x\r\n"


def test_discard_changes_non_utf8_content(git_repo, tmp_path):
    start = head(git_repo)
    (git_repo / "l.txt").write_bytes("caf\xe9\n".encode("latin-1"))
    patch = tmp_path / "p.patch"
    discard_changes(git_repo, start, patch)
    assert is_clean(git_repo) and not (git_repo / "l.txt").exists()
    assert b"caf\xe9" in patch.read_bytes()


def test_changes_since_non_utf8_filename(git_repo):
    import os
    start = head(git_repo)
    name = os.fsdecode(b"bad\xff.txt")
    try:
        (git_repo / name).write_text("n")
    except OSError:
        pytest.skip("파일 시스템이 UTF-8이 아닌 이름을 허용하지 않음")
    assert changes_since(git_repo, start) == [("A", name)]


def test_revert_failing_before_sequencer_returns_false(git_repo):
    (git_repo / "a").write_text("1"); s1 = commit_all(git_repo, "a1")
    (git_repo / "a").write_text("dirty")
    before = head(git_repo)
    assert revert(git_repo, [s1]) is False
    assert head(git_repo) == before


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_changes_since_flagged_paths_compare_content(git_repo, flag):
    (git_repo / "b.txt").write_text("b\n")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "b")
    start = head(git_repo)
    git(git_repo, "update-index", flag, "README.md", "b.txt")
    assert changes_since(git_repo, start) == []
    (git_repo / "README.md").write_text("changed\n")
    (git_repo / "b.txt").unlink()
    assert sorted(changes_since(git_repo, start)) == [("D", "b.txt"), ("M", "README.md")]
