import os
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import Config

TAIL_CHARS = 8000
KILL_WAIT = 5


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
            proc = subprocess.Popen(
                command,
                shell=True,
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            timed_out = False
            try:
                out, _ = proc.communicate(timeout=cfg.session_timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    out, _ = proc.communicate(timeout=KILL_WAIT)
                except subprocess.TimeoutExpired:
                    out = b""
            parts.append(out.decode("utf-8", errors="replace"))
            if timed_out:
                parts.append(f"\n체크 타임아웃({cfg.session_timeout}초)\n")
            if timed_out or proc.returncode != 0:
                ok = False
                break
        result = CheckResult(ok, "".join(parts))
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(result.output, encoding="utf-8")
    return result
