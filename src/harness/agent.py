import os
import shlex
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .check import TAIL_CHARS, tail

KILL_WAIT = 5


@dataclass
class AgentResult:
    failed: bool
    output_tail: str


def _killpg(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _read_tail(log_path: Path) -> str:
    max_bytes = TAIL_CHARS * 4
    with open(log_path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(0, size - max_bytes))
        data = f.read()
    return tail(data.decode("utf-8", errors="replace"))


def run_agent(
    command_template: str,
    prompt_path: Path,
    root: Path,
    timeout: int,
    log_path: Path,
) -> AgentResult:
    command = command_template.replace("{prompt_file}", shlex.quote(str(prompt_path)))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timed_out = False
    with open(log_path, "wb") as log:
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _killpg(proc)
            try:
                proc.wait(timeout=KILL_WAIT)
            except subprocess.TimeoutExpired:
                pass
        except BaseException:
            _killpg(proc)
            raise
        if timed_out:
            log.write(f"\n타임아웃({timeout}초)\n".encode("utf-8"))
    return AgentResult(timed_out or proc.returncode != 0, _read_tail(log_path))
