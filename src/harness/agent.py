import os
import shlex
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .check import tail

DRAIN_TIMEOUT = 5


@dataclass
class AgentResult:
    failed: bool
    output_tail: str


def run_agent(
    command_template: str,
    prompt_path: Path,
    root: Path,
    timeout: int,
    log_path: Path,
) -> AgentResult:
    command = command_template.replace("{prompt_file}", shlex.quote(str(prompt_path)))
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
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            out, _ = proc.communicate(timeout=DRAIN_TIMEOUT)
        except subprocess.TimeoutExpired:
            out = b""
    text = (out or b"").decode("utf-8", errors="replace")
    if timed_out:
        text += f"\n타임아웃({timeout}초)\n"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(text)
    return AgentResult(timed_out or proc.returncode != 0, tail(text))
