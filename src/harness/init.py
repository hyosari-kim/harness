from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from . import INSTALL_SOURCE, __version__
from .git import is_repo

START = "<!-- harness:start -->"
# state.json.* : save_state가 같은 디렉터리에 쓰는 임시 파일(중단 시 남을 수 있음)
GITIGNORE_LINES = ["work/*/state.json", "work/*/state.json.*", "work/*/runs/"]
CLAUDE_LINE = "@AGENTS.md"
SKILLS_DIR = ".claude/skills"


class InitError(Exception):
    pass


@dataclass
class Action:
    description: str
    apply: Callable[[], None]


def _template(name: str) -> str:
    text = (files("harness") / "templates" / name).read_text(encoding="utf-8")
    return text.replace("{version}", __version__).replace("{install_source}", INSTALL_SOURCE)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _append(path: Path, text: str, blank_line: bool) -> None:
    """기존 내용은 그대로 두고 끝에 덧붙인다. 마지막 줄에 줄바꿈이 없으면 먼저 채운다."""
    old = path.read_text(encoding="utf-8")
    if old and not old.endswith("\n"):
        old += "\n"
    if blank_line and old.strip() and not old.endswith("\n\n"):
        old += "\n"
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(old + text, encoding="utf-8")


def _create(root: Path, rel: str, text: str) -> Action:
    return Action(f"만듦: {rel}", lambda: _write(root / rel, text))


def _skip(rel: str, why: str) -> Action:
    return Action(f"건너뜀(이미 있음): {rel} - {why}", lambda: None)


def _skill_files(node=None, rel: str = "") -> list[tuple[str, str]]:
    """templates/skills 아래 파일을 (레포 기준 경로, 템플릿 이름)으로, 경로 순서대로."""
    node = node or files("harness") / "templates" / "skills"
    out = []
    for child in sorted(node.iterdir(), key=lambda c: c.name):
        child_rel = f"{rel}/{child.name}" if rel else child.name
        if child.is_dir():
            out += _skill_files(child, child_rel)
        else:
            out.append((f"{SKILLS_DIR}/{child_rel}", f"skills/{child_rel}"))
    return out


def _create_if_missing(root: Path, rel: str, text: str) -> Action:
    if (root / rel).exists():
        return _skip(rel, "기존 파일은 건드리지 않음")
    return _create(root, rel, text)


def _agents_action(root: Path) -> Action:
    block = _template("agents_block.md")
    path = root / "AGENTS.md"
    if not path.exists():
        return _create(root, "AGENTS.md", block)
    if START in path.read_text(encoding="utf-8"):
        return _skip("AGENTS.md", "harness 블록")
    return Action("블록 추가: AGENTS.md (harness 안내)", lambda: _append(path, block, blank_line=True))


def _claude_action(root: Path) -> Action:
    path = root / "CLAUDE.md"
    if not path.exists():
        return _create(root, "CLAUDE.md", CLAUDE_LINE + "\n")
    if CLAUDE_LINE in (l.strip() for l in path.read_text(encoding="utf-8").splitlines()):
        return _skip("CLAUDE.md", f"{CLAUDE_LINE} 줄")
    return Action(f"줄 추가: CLAUDE.md ({CLAUDE_LINE})", lambda: _append(path, CLAUDE_LINE, blank_line=False))


def _gitignore_action(root: Path) -> Action:
    path = root / ".gitignore"
    if not path.exists():
        return _create(root, ".gitignore", "\n".join(GITIGNORE_LINES) + "\n")
    have = {line.strip() for line in path.read_text(encoding="utf-8").splitlines()}
    missing = [line for line in GITIGNORE_LINES if line not in have]
    if not missing:
        return _skip(".gitignore", "필요한 줄이 모두 있음")
    return Action(
        f"줄 추가: .gitignore ({', '.join(missing)})",
        lambda: _append(path, "\n".join(missing), blank_line=False),
    )


def plan_init(root: Path) -> list[Action]:
    if not is_repo(root):
        raise InitError("git 저장소가 아닙니다. 저장소 안에서 실행하세요.")
    if (root / ".harness").exists():
        raise InitError(".harness/가 이미 있습니다. 재셋팅·업그레이드는 지원하지 않습니다.")
    skills = (files("harness") / "templates" / "skills").iterdir()
    taken = sorted(f"{SKILLS_DIR}/{d.name}" for d in skills if (root / SKILLS_DIR / d.name).exists())
    if taken:
        raise InitError(f"같은 이름의 skill이 이미 있습니다: {', '.join(taken)}. 옮기거나 지운 뒤 다시 실행하세요.")
    # .harness/와 skill 파일은 있으면 init을 거부하므로 마지막에 쓴다. 앞에서 실패해도 다시 init할 수 있다.
    return [
        _agents_action(root),
        _claude_action(root),
        _create_if_missing(root, ".github/workflows/harness.yml", _template("harness.yml")),
        _create_if_missing(root, "tests/guarded/.gitkeep", ""),
        _gitignore_action(root),
        _create(root, ".harness/config.toml", _template("config.toml")),
        *(_create(root, rel, _template(name)) for rel, name in _skill_files()),
    ]


def run_init(
    root: Path,
    dry_run: bool = False,
    confirm: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    try:
        actions = plan_init(root)
    except InitError as e:
        out(str(e))
        return 2
    out("harness init이 할 일:")
    for a in actions:
        out(f"  - {a.description}")
    if dry_run:
        return 0
    try:
        answer = confirm("진행할까요? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        out("취소했습니다. 아무것도 바꾸지 않았습니다.")
        return 1
    for i, a in enumerate(actions):
        try:
            a.apply()
        except OSError as e:
            out(f"실패: {a.description} ({e})")
            for rest in actions[i + 1 :]:
                out(f"실행하지 않음: {rest.description}")
            return 2
        out(f"완료: {a.description}")
    out("완료했습니다.")
    out(f"에이전트에서 harness 셋팅을 진행하세요 ({SKILLS_DIR}/harness-setup/SKILL.md)")
    return 0
