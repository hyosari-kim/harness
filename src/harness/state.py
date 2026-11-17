"""work/<task>/state.json 실행 상태. 하네스만 쓴다."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from harness.task import TaskError

PENDING = "pending"
DONE = "done"
STOPPED = "stopped"
REASONS = ("blocked", "plan_invalid", "failed", "final_failed")


@dataclass
class StepState:
    status: str = PENDING
    reason: str | None = None
    detail: str | None = None
    commit: str | None = None


@dataclass
class State:
    steps: dict[int, StepState]
    final: StepState = field(default_factory=StepState)

    def next_step(self) -> int | None:
        for n in sorted(self.steps):
            if self.steps[n].status != DONE:
                return n
        return None

    def reset_from(self, n: int) -> list[str]:
        commits = []
        for k in sorted((k for k in self.steps if k >= n), reverse=True):
            if self.steps[k].commit is not None:
                commits.append(self.steps[k].commit)
            self.steps[k] = StepState()
        self.final = StepState()
        return commits


def _step_from(d: dict) -> StepState:
    return StepState(
        status=d.get("status", PENDING),
        reason=d.get("reason"),
        detail=d.get("detail"),
        commit=d.get("commit"),
    )


def load_state(path: Path, step_numbers: list[int]) -> State:
    steps_raw: dict = {}
    final_raw: dict = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            steps_raw = data.get("steps", {})
            final_raw = data.get("final", {})
            steps = {n: _step_from(steps_raw[str(n)]) if str(n) in steps_raw else StepState()
                     for n in step_numbers}
            return State(steps, _step_from(final_raw))
        except (OSError, ValueError, AttributeError, TypeError) as e:
            raise TaskError(
                f"{path.name}을(를) 읽을 수 없습니다 ({path}): {e}. "
                "step 커밋 SHA가 들어 있으므로 자동으로 초기화하지 않습니다. 파일을 확인하세요."
            ) from e
    return State({n: StepState() for n in step_numbers})


def save_state(path: Path, state: State) -> None:
    data = {
        "steps": {str(n): asdict(s) for n, s in sorted(state.steps.items())},
        "final": asdict(state.final),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
