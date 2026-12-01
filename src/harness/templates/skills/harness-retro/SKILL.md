---
name: harness-retro
description: harness run이 끝난 뒤(PR을 올리기 전) 이번 harness 작업을 돌아보고 메모리, 보호 테스트, 계획 체크리스트 개선을 짧은 목록으로 제안할 때 쓴다. 사람이 고른 것만 별도 커밋으로 반영한다.
---

# Harness 워크플로우: 끝난 뒤 개선 제안

`harness run`이 끝나면(PR 올리기 전) 이번 작업의 `design.md`, `steps/`, `reports/`, `runs/`의 실패·재시도 기록을 돌아보고 **짧은 목록**으로 제안한다. 종류는 넷이다:

1. **메모리 추가·수정** — 새로 알게 된 구조, 결정, 함정 → `docs/`와 AGENTS.md 라우팅. 커밋: `chore(memory): ...`
2. **메모리 정리** — 낡았거나 틀렸거나 중복된 메모리 삭제·병합. 커밋: `chore(memory): ...`
3. **보호 테스트** — 회귀로 지켜야 할 것 → `tests/guarded/`에 추가. 커밋: `test(guarded): ...`
4. **계획 체크리스트** — 계획이 놓친 것(`plan_invalid`의 `what_plan_missed` 등) → `.claude/skills/harness-plan/`(SKILL.md와 references)의 설계·계획 지시 개선. 커밋: `chore(harness): ...`

규칙:

- 매번 제안하되 건너뛰기 쉽게 한다. 항목은 한 줄씩, 번호를 붙여 사람이 번호로 고르게 한다.
- **사람이 고른 것만 반영한다.** 반영은 기능 PR 안에 **별도 커밋**으로 한다.
- 고를 만한 게 없으면 "이번엔 제안할 개선이 없습니다" 한 마디로 넘어간다. 억지로 채우지 않는다.
- 사람이 대화에서 고른 보호 테스트·`.harness/`·`.claude/skills/harness-*` 수정은 막히지 않는다.
