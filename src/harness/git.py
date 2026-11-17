"""git 도우미. 경로는 항상 따옴표 없는 원본 문자열(저장소 기준 POSIX)로 다룬다."""

import subprocess
from pathlib import Path


class GitError(Exception):
    pass


def _run_bytes(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            ["git", "--literal-pathspecs", *args], cwd=root, capture_output=True
        )
    except OSError as e:
        raise GitError(f"git을 실행할 수 없습니다: {e}") from e
    if check and result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(
            f"git {' '.join(args)} 실패 (종료 코드 {result.returncode}): {stderr}"
        )
    return result


def _run(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    # 이름은 surrogateescape로 디코딩해 UTF-8이 아닌 경로도 os 경로처럼 왕복된다.
    result = _run_bytes(root, *args, check=check)
    result.stdout = result.stdout.decode("utf-8", errors="surrogateescape")
    return result


def _nul_split(out: str) -> list[str]:
    return [p for p in out.split("\0") if p]


def is_repo(root: Path) -> bool:
    try:
        r = _run(root, "rev-parse", "--is-inside-work-tree", check=False)
    except (GitError, FileNotFoundError, NotADirectoryError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def toplevel(path: Path) -> Path | None:
    """path가 속한 저장소의 최상위 디렉터리. 저장소 밖이면 None."""
    try:
        r = _run(path, "rev-parse", "--show-toplevel", check=False)
    except GitError:
        return None
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def head(root: Path) -> str:
    return _run(root, "rev-parse", "HEAD").stdout.strip()


def current_branch(root: Path) -> str:
    return _run(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def is_clean(root: Path) -> bool:
    return _run(root, "status", "--porcelain").stdout.strip() == ""


def is_ignored(root: Path, path: str) -> bool:
    # check-ignore는 --literal-pathspecs를 지원하지 않아 _run을 쓰지 않는다.
    try:
        r = subprocess.run(["git", "check-ignore", "-q", path], cwd=root, capture_output=True)
    except OSError as e:
        raise GitError(f"git을 실행할 수 없습니다: {e}") from e
    if r.returncode > 1:
        raise GitError(f"git check-ignore 실패: {r.stderr.decode(errors='replace').strip()}")
    return r.returncode == 0


def tracked_files(root: Path, commit: str) -> set[str]:
    out = _run(root, "ls-tree", "-r", "-z", "--name-only", commit).stdout
    return set(_nul_split(out))


def changes_since(root: Path, commit: str) -> list[tuple[str, str]]:
    out = _run(root, "diff", "--name-status", "--no-renames", "-z", commit).stdout
    parts = _nul_split(out)
    result: dict[str, str] = {}
    for status, path in zip(parts[0::2], parts[1::2]):
        result[path] = status[0]
    untracked = _run(root, "ls-files", "--others", "--exclude-standard", "-z").stdout
    for path in _nul_split(untracked):
        result.setdefault(path, "A")
    # assume-unchanged / skip-worktree 플래그는 diff에서 변경을 숨긴다. 플래그가 붙은
    # 경로만 작업 트리 내용을 start의 blob과 직접 비교한다.
    flagged = []
    for entry in _nul_split(_run(root, "ls-files", "-v", "-z").stdout):
        if entry[0].islower() or entry[0] == "S":
            flagged.append(entry[2:])
    if flagged:
        blobs = {}
        for rec in _nul_split(_run(root, "ls-tree", "-r", "-z", commit).stdout):
            meta, _, path = rec.partition("\t")
            blobs[path] = meta.split()[2]
        for path in flagged:
            if path not in blobs:
                result[path] = "A"
            elif not (root / path).exists():
                result[path] = "D"
            elif _run(root, "hash-object", "--", path).stdout.strip() != blobs[path]:
                result[path] = "M"
    return [(s, p) for p, s in result.items()]


def is_gitignore(path: str) -> bool:
    name = path.lower()
    return name == ".gitignore" or name.endswith("/.gitignore")


def hidden_gitignores(root: Path) -> list[str]:
    """스스로 무시되는(untracked + ignored) .gitignore. 무시된 디렉터리는 접어서 본다."""
    out = _run(
        root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"
    ).stdout
    return [p for p in _nul_split(out) if is_gitignore(p)]


def ignored_under(root: Path, directory: str) -> list[str]:
    """directory 아래에서 무시되고 있는 untracked 파일."""
    out = _run(
        root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", directory
    ).stdout
    return _nul_split(out)


def exclude_file(root: Path) -> Path:
    return root / _run(root, "rev-parse", "--git-path", "info/exclude").stdout.strip()


def get_config(root: Path, key: str) -> str | None:
    r = _run(root, "config", "--get", key, check=False)
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def set_config(root: Path, key: str, value: str | None) -> None:
    if value is None:
        _run(root, "config", "--local", "--unset-all", key, check=False)
    else:
        _run(root, "config", "--local", key, value)


def restore(root: Path, commit: str, paths: list[str]) -> None:
    existing = tracked_files(root, commit)
    # ignore 규칙(.gitignore)을 먼저 되돌린다. 그래야 원래 무시되던 파일(사람의 파일)이
    # 새 파일로 보여 지워지는 일이 없다. 되돌린 뒤 무시되는 파일은 지우지 않는다.
    for path in sorted(paths, key=lambda p: not is_gitignore(p)):
        if path in existing:
            _run(root, "checkout", commit, "--", path)
        else:
            _run(root, "rm", "-q", "-r", "--cached", "--ignore-unmatch", "--", path)
            target = root / path
            if (target.is_file() or target.is_symlink()) and not is_ignored(root, path):
                target.unlink()


def discard_changes(root: Path, commit: str, patch_path: Path) -> None:
    _run(root, "add", "-A")
    patch = _run_bytes(root, "diff", "--cached", "--binary", commit).stdout
    patch_path.write_bytes(patch)
    _run(root, "reset", "-q", "--hard", commit)


def commit_all(root: Path, message: str) -> str | None:
    _run(root, "add", "-A")
    if _run(root, "diff", "--cached", "--quiet", check=False).returncode == 0:
        return None
    _run(root, "commit", "-q", "-m", message)
    return head(root)


def commit_paths(root: Path, message: str, paths: list[str]) -> str | None:
    """paths 아래 변경만 커밋한다. 커밋할 것이 없으면 None."""
    _run(root, "add", "-A", "--", *paths)
    if _run(root, "diff", "--cached", "--quiet", "--", *paths, check=False).returncode == 0:
        return None
    _run(root, "commit", "-q", "-m", message, "--", *paths)
    return head(root)


def revert(root: Path, shas: list[str]) -> bool:
    if not shas:
        return True
    if _run(root, "revert", "--no-edit", *shas, check=False).returncode == 0:
        return True
    _run(root, "revert", "--abort", check=False)
    return False


def switch_force(root: Path, branch: str) -> None:
    _run(root, "switch", "-q", "-f", branch)


def reset_soft(root: Path, commit: str) -> None:
    _run(root, "reset", "-q", "--soft", commit)
