"""작업 폴더(work/<task>/) 파일 접근."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


class TaskError(Exception):
    pass


@dataclass(frozen=True)
class TaskFiles:
    root: Path
    task: str

    @property
    def dir(self) -> Path:
        return self.root / "work" / self.task

    @property
    def design(self) -> Path:
        return self.dir / "design.md"

    @property
    def steps_dir(self) -> Path:
        return self.dir / "steps"

    @property
    def reports_dir(self) -> Path:
        return self.dir / "reports"

    @property
    def runs_dir(self) -> Path:
        return self.dir / "runs"

    @property
    def state_path(self) -> Path:
        return self.dir / "state.json"

    def step_doc(self, n: int) -> Path:
        return self.steps_dir / f"step{n}.md"

    def report_path(self, n: int) -> Path:
        return self.reports_dir / f"step{n}.json"

    def report_relpath(self, n: int) -> str:
        return self.report_path(n).relative_to(self.root).as_posix()


_STEP_RE = re.compile(r"step(\d+)\.md")


def list_steps(files: TaskFiles) -> list[int]:
    if not files.steps_dir.is_dir():
        return []
    nums = []
    for p in files.steps_dir.iterdir():
        m = _STEP_RE.fullmatch(p.name)
        if m:
            nums.append(int(m.group(1)))
    return sorted(nums)


def step_title(files: TaskFiles, n: int) -> str:
    path = files.step_doc(n)
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


_EMPTY_MARKERS = {"없음", "- 없음", "none"}


def open_items(design_text: str) -> list[str]:
    lines = design_text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "## 미결 사항")
    except StopIteration:
        raise TaskError("design.md에 '## 미결 사항' 섹션이 없습니다.") from None
    items = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        s = line.strip()
        if not s or s.lower() in _EMPTY_MARKERS:
            continue
        if s.startswith("<!--") and s.endswith("-->"):
            continue
        items.append(line.rstrip())
    return items
