"""변조 검사: 가드 경로와 기존 테스트 파일을 에이전트가 건드렸는지 확인한다."""

from pathlib import Path

from harness.config import Config
from harness.git import changes_since, ignored_untracked, tracked_files
from harness.paths import match_any


def find_violations(root: Path, start: str, cfg: Config) -> list[str]:
    existing = tracked_files(root, start)
    # 대소문자 비구분 파일시스템에서 `Tests/guarded/x`로 우회하는 것을 막기 위해
    # 가드 경로는 소문자로 비교한다(오탐은 재시도 비용뿐).
    guarded = [p.lower() for p in cfg.guarded_paths]
    bad = set()
    for status, path in changes_since(root, start):
        if match_any(path.lower(), guarded):
            bad.add(path)
        elif status != "A" and path in existing and match_any(path, cfg.test_patterns):
            bad.add(path)
    # .gitignore로 숨긴 파일은 changes_since에 보이지 않으므로 가드 경로만 별도로 확인한다.
    for path in ignored_untracked(root):
        if match_any(path.lower(), guarded):
            bad.add(path)
    return sorted(bad)
