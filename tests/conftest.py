import subprocess
from pathlib import Path

import pytest


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    )
    return result.stdout


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.com")
    (root / "README.md").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


import json
import sys

from harness.config import load_config
from harness.init import GITIGNORE_LINES
from harness.run import RunContext
from harness.state import load_state
from harness.task import TaskFiles

FAKE_AGENT = Path(__file__).parent / "fake_agent.py"

OK = {"write": {"impl.txt": "v1", "tests/test_new.py": "ok"}, "report": {"summary": "done"}}

_UNIT = f"{sys.executable} -c \"import os,sys; sys.exit(0 if os.path.exists('impl.txt') else 1)\""
_INTEGRATION = f"{sys.executable} -c \"import sys; sys.exit(0 if 'final-ok' in open('impl.txt').read() else 1)\""
_AGENT = f"{sys.executable} {FAKE_AGENT} < {{prompt_file}}"

_CONFIG = f'''harness_version = "2.0.0"
schema = 1
[checks]
unit = {json.dumps(_UNIT)}
integration = {json.dumps(_INTEGRATION)}
[stages]
step = ["unit"]
final = ["integration"]
[tests]
patterns = ["tests/**"]
[guarded]
paths = ["tests/guarded/**", ".harness/**"]
[agent]
command = {json.dumps(_AGENT)}
[run]
max_retries = 3
session_timeout = 30
'''


@pytest.fixture
def harness_repo(git_repo: Path, tmp_path: Path) -> Path:
    files = {
        ".harness/config.toml": _CONFIG,
        ".gitignore": "\n".join(GITIGNORE_LINES) + "\n",
        "tests/test_existing.py": "def test_x():\n    pass\n",
        "work/demo/design.md": "# demo\n\n## 미결 사항\n",
        "work/demo/steps/step1.md": "# 첫 step\n\n내용\n",
        "work/demo/steps/step2.md": "# 둘째 step\n\n내용\n",
    }
    for rel, text in files.items():
        p = git_repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "setup")
    git(git_repo, "checkout", "-q", "-b", "harness/demo")
    return git_repo


def scenario(dir: Path, monkeypatch, actions: list[dict]) -> Path:
    dir.mkdir(parents=True, exist_ok=True)
    path = dir / "scenario.json"
    path.write_text(json.dumps(actions))
    monkeypatch.setenv("FAKE_AGENT_SCENARIO", str(path))
    return dir


def ctx(repo: Path) -> RunContext:
    return RunContext(repo, load_config(repo), TaskFiles(repo, "demo"), lambda s: None)


def fresh_state(repo: Path):
    return load_state(TaskFiles(repo, "demo").state_path, [1, 2])
