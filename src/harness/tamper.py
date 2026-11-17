"""변조 검사: 가드 경로와 기존 테스트 파일, ignore 규칙을 에이전트가 건드렸는지 확인한다."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harness.config import Config
from harness.git import (
    changes_since,
    exclude_file,
    get_config,
    hidden_gitignores,
    ignored_under,
    is_gitignore,
    set_config,
    tracked_files,
)
from harness.paths import match_any

EXCLUDES_KEY = "core.excludesFile"


def find_violations(root: Path, start: str, cfg: Config) -> list[str]:
    existing = tracked_files(root, start)
    # 대소문자 비구분 파일시스템에서 `Tests/guarded/x`로 우회하는 것을 막기 위해
    # 가드 경로는 소문자로 비교한다(오탐은 재시도 비용뿐).
    guarded = [p.lower() for p in cfg.guarded_paths]
    bad = set()
    for status, path in changes_since(root, start):
        # ignore 규칙을 바꾸면 변경을 숨길 수 있으므로 .gitignore 변경은 모두 변조다.
        if is_gitignore(path) or match_any(path.lower(), guarded):
            bad.add(path)
        elif status != "A" and path in existing and match_any(path, cfg.test_patterns):
            bad.add(path)
    return sorted(bad)


@dataclass(frozen=True)
class IgnoreRules:
    """step 시작 시점의, 변경 검사(changes_since)에 보이지 않는 ignore 규칙.

    .git/info/exclude, core.excludesFile, 그리고 스스로 무시되는 .gitignore.
    """

    exclude_path: Path
    exclude: bytes | None
    excludes_file: str | None
    hidden: dict[str, bytes]
    protected: Callable[[str], bool]

    @classmethod
    def take(cls, root: Path, protected: Callable[[str], bool]) -> "IgnoreRules":
        path = exclude_file(root)
        content = path.read_bytes() if path.is_file() else None
        hidden = {p: (root / p).read_bytes() for p in hidden_gitignores(root)}
        return cls(path, content, get_config(root, EXCLUDES_KEY), hidden, protected)

    def restore_changed(self, root: Path) -> list[str]:
        """바뀐 것을 스냅샷으로 되돌리고 그 이름 목록을 돌려준다."""
        changed = []
        now_hidden = hidden_gitignores(root)
        for path in now_hidden:
            if path not in self.hidden and not self._is_tool_cache(root, path):
                changed.append(path)
                (root / path).unlink()
        for path, content in self.hidden.items():
            target = root / path
            if path not in now_hidden or target.read_bytes() != content:
                changed.append(path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        now = self.exclude_path.read_bytes() if self.exclude_path.is_file() else None
        if now != self.exclude:
            changed.append(".git/info/exclude")
            if self.exclude is None:
                self.exclude_path.unlink(missing_ok=True)
            else:
                self.exclude_path.parent.mkdir(parents=True, exist_ok=True)
                self.exclude_path.write_bytes(self.exclude)
        if get_config(root, EXCLUDES_KEY) != self.excludes_file:
            changed.append(EXCLUDES_KEY)
            set_config(root, EXCLUDES_KEY, self.excludes_file)
        return changed

    def _is_tool_cache(self, root: Path, gitignore: str) -> bool:
        """도구 캐시(.pytest_cache, .ruff_cache, .mypy_cache)는 스스로 무시되는 .gitignore와
        CACHEDIR.TAG를 만든다. 그런 폴더가 보호 대상 파일을 숨기지 않으면 정상으로 본다."""
        directory = gitignore.rpartition("/")[0]
        if not directory or not (root / directory / "CACHEDIR.TAG").is_file():
            return False
        return not any(self.protected(p) for p in ignored_under(root, directory))
