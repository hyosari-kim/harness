from harness import INSTALL_SOURCE
from harness.cli import main
from harness.init import run_init

YES = lambda _: "y"
SKILL_FILES = [
    ".claude/skills/harness-setup/SKILL.md",
    ".claude/skills/harness-plan/SKILL.md",
    ".claude/skills/harness-plan/references/design-format.md",
    ".claude/skills/harness-plan/references/step-format.md",
    ".claude/skills/harness-plan/references/visualize.md",
    ".claude/skills/harness-recover/SKILL.md",
    ".claude/skills/harness-recover/references/run.md",
    ".claude/skills/harness-retro/SKILL.md",
]


def test_fresh_repo_creates_everything(git_repo):
    assert run_init(git_repo, confirm=YES, out=lambda s: None) == 0
    for p in [".harness/config.toml", ".github/workflows/harness.yml", "tests/guarded/.gitkeep", "AGENTS.md",
              "CLAUDE.md", *SKILL_FILES]:
        assert (git_repo / p).exists(), p
    for p in [".harness/workflow.md", ".harness/setup.md", ".harness/guides"]:
        assert not (git_repo / p).exists(), p
    assert (git_repo / "CLAUDE.md").read_text().strip() == "@AGENTS.md"
    gi = (git_repo / ".gitignore").read_text()
    assert "work/*/state.json" in gi and "work/*/runs/" in gi


def test_existing_files_only_get_additions(git_repo):
    (git_repo / "AGENTS.md").write_text("# 기존 규칙\n")
    (git_repo / "CLAUDE.md").write_text("# 내 설정\n")
    (git_repo / ".gitignore").write_text("node_modules\nwork/*/runs/\n")
    (git_repo / ".github/workflows").mkdir(parents=True)
    (git_repo / ".github/workflows/harness.yml").write_text("mine")
    run_init(git_repo, confirm=YES, out=lambda s: None)
    agents = (git_repo / "AGENTS.md").read_text()
    assert agents.startswith("# 기존 규칙\n") and "<!-- harness:start -->" in agents
    assert (git_repo / "CLAUDE.md").read_text().startswith("# 내 설정\n") and "@AGENTS.md" in (git_repo / "CLAUDE.md").read_text()
    assert (git_repo / ".gitignore").read_text().count("work/*/runs/") == 1
    assert (git_repo / ".github/workflows/harness.yml").read_text() == "mine"


def test_claude_md_with_line_untouched(git_repo):
    (git_repo / "CLAUDE.md").write_text("@AGENTS.md\n# 추가\n")
    run_init(git_repo, confirm=YES, out=lambda s: None)
    assert (git_repo / "CLAUDE.md").read_text() == "@AGENTS.md\n# 추가\n"


def test_refuses_when_harness_dir_exists(git_repo):
    (git_repo / ".harness").mkdir()
    assert run_init(git_repo, confirm=YES, out=lambda s: None) == 2


def test_refuses_outside_git(tmp_path):
    assert run_init(tmp_path, confirm=YES, out=lambda s: None) == 2


def test_dry_run_and_decline_change_nothing(git_repo):
    lines = []
    assert run_init(git_repo, dry_run=True, out=lines.append) == 0 and not (git_repo / ".harness").exists()
    assert any("AGENTS.md" in l for l in lines)
    assert run_init(git_repo, confirm=lambda _: "n", out=lambda s: None) == 1 and not (git_repo / ".harness").exists()


def test_after_init_check_step_says_setup_first(git_repo, monkeypatch, capsys):
    run_init(git_repo, confirm=YES, out=lambda s: None)
    monkeypatch.chdir(git_repo)
    assert main(["check", "step"]) == 1 and "셋팅" in capsys.readouterr().out


def test_ci_template_installs_and_checks(git_repo):
    run_init(git_repo, confirm=YES, out=lambda s: None)
    yml = (git_repo / ".github/workflows/harness.yml").read_text()
    assert INSTALL_SOURCE in yml and "harness check final" in yml


def test_eof_on_confirm_declines(git_repo):
    def eof(_):
        raise EOFError

    assert run_init(git_repo, confirm=eof, out=lambda s: None) == 1
    assert not (git_repo / ".harness").exists()


def test_appends_without_gluing_lines(git_repo):
    (git_repo / "AGENTS.md").write_text("# 기존")
    (git_repo / "CLAUDE.md").write_text("# 내 설정")
    (git_repo / ".gitignore").write_text("node_modules")
    run_init(git_repo, confirm=YES, out=lambda s: None)
    assert (git_repo / "AGENTS.md").read_text().startswith("# 기존\n\n<!-- harness:start -->")
    assert (git_repo / "CLAUDE.md").read_text() == "# 내 설정\n@AGENTS.md\n"
    assert (git_repo / ".gitignore").read_text().startswith("node_modules\nwork/*/state.json\n")


def test_agents_block_already_present_is_skipped(git_repo):
    text = "# x\n<!-- harness:start -->\nmine\n<!-- harness:end -->\n"
    (git_repo / "AGENTS.md").write_text(text)
    lines = []
    run_init(git_repo, confirm=YES, out=lines.append)
    assert (git_repo / "AGENTS.md").read_text() == text
    assert any("건너뜀" in l and "AGENTS.md" in l for l in lines)


def test_prints_setup_hint(git_repo):
    lines = []
    run_init(git_repo, confirm=YES, out=lines.append)
    assert any(".claude/skills/harness-setup/SKILL.md" in l for l in lines)


def test_dry_run_labels_actions(git_repo):
    (git_repo / "AGENTS.md").write_text("# a\n")
    (git_repo / "CLAUDE.md").write_text("# b\n")
    lines = []
    run_init(git_repo, dry_run=True, out=lines.append)
    joined = "\n".join(lines)
    assert "만듦" in joined and "블록 추가" in joined and "줄 추가" in joined


def test_failure_outside_harness_dir_keeps_reinit_possible(git_repo):
    (git_repo / "tests").write_text("a file, not a dir\n")
    lines = []
    assert run_init(git_repo, confirm=YES, out=lines.append) == 2
    assert not (git_repo / ".harness").exists()
    joined = "\n".join(lines)
    assert "tests/guarded/.gitkeep" in joined and "완료: " in joined


def test_failure_inside_harness_dir_reports_progress(git_repo, monkeypatch):
    import harness.init as mod

    real = mod._write

    def flaky(path, text):
        if path.parent.name == "harness-plan" and path.name == "SKILL.md":
            raise OSError("disk full")
        real(path, text)

    monkeypatch.setattr(mod, "_write", flaky)
    lines = []
    assert run_init(git_repo, confirm=YES, out=lines.append) == 2
    joined = "\n".join(lines)
    assert "완료: 만듦: .harness/config.toml" in joined
    assert "disk full" in joined and ".claude/skills/harness-plan/SKILL.md" in joined
    assert "실행하지 않음: 만듦: .claude/skills/harness-setup/SKILL.md" in joined


def test_claude_md_line_detection_ignores_whitespace(git_repo):
    (git_repo / "CLAUDE.md").write_text("  @AGENTS.md  \n")
    run_init(git_repo, confirm=YES, out=lambda s: None)
    assert (git_repo / "CLAUDE.md").read_text() == "  @AGENTS.md  \n"


def test_state_temp_files_are_ignored_after_init(git_repo):
    from conftest import git
    import subprocess
    assert run_init(git_repo, confirm=YES, out=lambda s: None) == 0
    r = subprocess.run(["git", "check-ignore", "-q", "work/demo/state.json.abc123.tmp"], cwd=git_repo)
    assert r.returncode == 0


def test_refuses_when_harness_skill_exists(git_repo):
    (git_repo / ".claude/skills/harness-plan").mkdir(parents=True)
    (git_repo / ".claude/skills/harness-plan/SKILL.md").write_text("mine")
    lines = []
    assert run_init(git_repo, confirm=YES, out=lines.append) == 2
    assert (git_repo / ".claude/skills/harness-plan/SKILL.md").read_text() == "mine"
    assert not (git_repo / "AGENTS.md").exists()
    assert any(".claude/skills/harness-plan" in l for l in lines)


def test_other_skills_are_left_alone(git_repo):
    (git_repo / ".claude/skills/mine").mkdir(parents=True)
    (git_repo / ".claude/skills/mine/SKILL.md").write_text("mine")
    assert run_init(git_repo, confirm=YES, out=lambda s: None) == 0
    assert (git_repo / ".claude/skills/mine/SKILL.md").read_text() == "mine"


def test_agents_block_paths_exist_after_init(git_repo):
    import re
    run_init(git_repo, confirm=YES, out=lambda s: None)
    paths = re.findall(r"`(\.claude/skills/[^`]+)`", (git_repo / "AGENTS.md").read_text())
    assert len(paths) == 4
    for p in paths:
        assert (git_repo / p).is_file(), p


def test_config_guards_skill_files(git_repo):
    import tomllib
    from harness.paths import match_any
    run_init(git_repo, confirm=YES, out=lambda s: None)
    guarded = tomllib.loads((git_repo / ".harness/config.toml").read_text())["guarded"]["paths"]
    for p in SKILL_FILES:
        assert match_any(p, guarded), p
