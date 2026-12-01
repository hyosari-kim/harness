---
name: harness-recover
description: harness run이 멈춰(blocked, plan_invalid, failed, final_failed) 사람이 대화로 돌아왔을 때 쓴다. 멈춘 이유별로 원인을 파악하고 고친 뒤 harness run 재실행(필요하면 --from N)을 안내한다. harness run이 무엇을 하는지 묻는 질문에도 쓴다.
---

# Harness 워크플로우: 멈췄을 때

`harness run`이 멈추면 사람이 대화로 돌아온다. 이 문서는 **지시**다. 재실행과 판정은 `harness run`이 강제한다. `harness run`이 무엇을 하는지는 `references/run.md`에 있다.

멈춘 step의 변경은 `work/<task>/runs/step{N}-stopped.patch`에, 그 step의 report는 `runs/step{N}-report.json`에 저장되고 작업 트리는 깨끗하게 되돌려져 있다. 먼저 이 파일들과 `runs/`의 출력을 읽는다.

| 이유 | 대처 |
|---|---|
| `blocked` | report의 이유를 읽는다(API 키, 권한, 환경 등). 외부 조건은 사람이 해결한다. 해결되면 `harness run <task>` 재실행 — 멈춘 step부터 이어 간다. |
| `plan_invalid` | report의 `reason`과 `what_plan_missed`를 보고 design.md·steps/를 사람과 함께 고치고 커밋한다. 고친 것이 이미 끝난 step에 영향을 주면 어디부터 다시 돌릴지 사람이 정해 `harness run <task> --from N`. |
| `failed` | `runs/`의 실패 출력과 `step{N}-stopped.patch`를 보고 원인을 파악한다. 대화에서 고치거나(커밋 후) 계획을 고치고 재실행한다. |
| `final_failed` | 모든 step은 끝났지만 `check final`이 실패한 것이다. `runs/final.check.log`를 보고 원인을 파악해 고치고 커밋한 뒤 재실행한다. |

- **`--from N`**은 하네스가 만든 step N 이후의 커밋을 `git revert`로 되돌리고 step N부터 다시 돈다. 기록을 고쳐 쓰지 않고 되돌리는 커밋을 쌓는다. 사람이 대화에서 한 커밋은 건드리지 않는다. revert가 충돌하면 하네스가 멈추고 상태는 바뀌지 않으므로, 충돌을 사람이 풀어야 한다. 계획이 바뀌어 틀린 것이 된 이전 단위 테스트가 새 구현을 막는 일을 없애려는 장치다.
- 대화에서 테스트나 코드를 고칠 때는 반드시 커밋한 뒤 재실행한다(커밋 안 된 변경이 있으면 `run`이 거부한다).
- 보호 경로는 `run`의 무인 세션만 막는다. 대화에서 사람이 고른 변경은 막지 않는다.
- 재실행은 사람이 터미널에서 한다. 에이전트가 직접 실행하지 않는다.

## 다음

- `harness run`이 끝나면(PR 전): `.claude/skills/harness-retro/SKILL.md`
