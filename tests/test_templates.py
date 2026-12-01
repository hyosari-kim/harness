from importlib.resources import files


SKILLS = ["harness-setup", "harness-plan", "harness-recover", "harness-retro"]


def text(name):
    return (files("harness") / "templates" / name).read_text()


def skill_text(skill):
    """skill 하나의 SKILL.md와 references를 합친 내용."""
    root = files("harness") / "templates" / "skills" / skill
    parts = [(root / "SKILL.md").read_text()]
    refs = root / "references"
    if refs.is_dir():
        parts += [f.read_text() for f in sorted(refs.iterdir(), key=lambda f: f.name)]
    return "\n".join(parts)


def workflow_text():
    return "\n".join(skill_text(s) for s in ["harness-plan", "harness-recover", "harness-retro"])


def test_skills_have_frontmatter_matching_dir():
    for skill in SKILLS:
        head = text(f"skills/{skill}/SKILL.md").split("---")
        assert head[0] == "", skill
        meta = dict(line.split(":", 1) for line in head[1].strip().splitlines())
        assert meta["name"].strip() == skill
        assert "harness" in meta["description"]


def test_skills_dir_has_only_known_skills():
    names = {d.name for d in (files("harness") / "templates" / "skills").iterdir()}
    assert names == set(SKILLS)


def test_agents_block_points_to_every_skill():
    t = text("agents_block.md")
    for skill in SKILLS:
        assert f"`.claude/skills/{skill}/SKILL.md`" in t, skill


def test_role_prompt_excludes_conversation_skills():
    t = text("role_prompt.md")
    assert "`harness-*` skill" in t and ".harness/workflow.md" not in t


def test_config_template_guards_skills():
    assert '".claude/skills/harness-*/**"' in text("config.toml")


def test_workflow_has_eight_stages_and_contracts():
    t = workflow_text()
    for word in ["리서치", "설계", "구현 계획", "통합 테스트", "검토", "harness run", "멈췄을 때", "개선"]:
        assert word in t, word
    for word in ["harness/<task>", "미결 사항", "N1", "plan_invalid", "--from", "stopped.patch"]:
        assert word in t, word


def test_workflow_design_format_sections():
    t = workflow_text()
    for h in ["## 목표 / 비목표", "## 영향 범위", "## 결정", "## 경계", "## 동작 명세",
              "## 통합 테스트 케이스", "## 보호 테스트 영향", "## 미결 사항"]:
        assert h in t, h


def test_setup_covers_required_items():
    t = skill_text("harness-setup")
    for word in ["config.toml", "이미 실패하는", "통합 테스트", "guarded", "vitest.config", "AGENTS.md",
                 "harness check step", "harness check final", "빈 레포", "ADR", "harness.yml",
                 "sparse", "claude -p", "codex exec", "확인 필요", "--allowedTools", "passWithNoTests", "종료 코드 0"]:
        assert word in t, word


def test_visualize_mentions_mermaid():
    assert "mermaid" in text("skills/harness-plan/references/visualize.md").lower()


def test_setup_runner_configs_use_any_depth_globs():
    t = skill_text("harness-setup")
    for word in ["**/conftest.py", "**/vitest.config.*", "**/playwright.config.*", "**/pytest.ini", "**/jest.config.*"]:
        assert word in t, word
    assert "`conftest.py`" not in t


def test_readme_install_line_matches_install_source():
    from pathlib import Path
    from harness import INSTALL_SOURCE
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    assert f"uv tool install {INSTALL_SOURCE}\n" in readme


def test_workflow_describes_retry_final_commit_and_from():
    t = workflow_text()
    assert "실패하면 되돌리고" not in t
    for word in ["위반한 파일만", "chore(<task>): reports", "N 이후", "step{N}-stopped.patch"]:
        assert word in t, word


def test_ci_workflow_is_read_only():
    assert "permissions:\n  contents: read\n" in text("harness.yml")
