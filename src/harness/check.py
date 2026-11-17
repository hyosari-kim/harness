import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import Config

TAIL_CHARS = 8000


def tail(text: str, limit: int = TAIL_CHARS) -> str:
    return text[-limit:]


@dataclass
class CheckResult:
    ok: bool
    output: str


def run_stage(
    cfg: Config, root: Path, stage: str, log_path: Path | None = None
) -> CheckResult:
    names = cfg.stages.get(stage, [])
    if not names:
        result = CheckResult(False, f"'{stage}' 단계에 체크가 셋팅되어 있지 않습니다.\n")
    else:
        parts: list[str] = []
        ok = True
        for name in names:
            command = cfg.checks[name]
            parts.append(f"== {name}: {command} ==\n")
            proc = subprocess.run(
                command,
                shell=True,
                cwd=root,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            parts.append(proc.stdout.decode("utf-8", errors="replace"))
            if proc.returncode != 0:
                ok = False
                break
        result = CheckResult(ok, "".join(parts))
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(result.output, encoding="utf-8")
    return result
