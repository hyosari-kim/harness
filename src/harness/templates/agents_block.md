<!-- harness:start -->
## Harness 워크플로우
사용자가 "harness"로 작업을 요청하면 아래 파일을 읽고 그대로 따른다. skill로 이미 불러왔다면 다시 읽지 않는다.
- 셋팅: `.claude/skills/harness-setup/SKILL.md`
- 작업 시작(설계·계획): `.claude/skills/harness-plan/SKILL.md`
- `harness run`이 멈췄을 때: `.claude/skills/harness-recover/SKILL.md`
- `harness run`이 끝난 뒤: `.claude/skills/harness-retro/SKILL.md`
<!-- harness:end -->
