---
name: harness-plan
description: 사용자가 "harness로 X 하자"처럼 harness를 명시해 새 작업을 요청할 때 쓴다. harness/<task> 브랜치를 만들고 리서치, 설계(design.md), 구현 계획(steps/), 통합 테스트, 검토를 거쳐 사람에게 harness run 실행을 안내한다. harness를 언급하지 않은 일반 작업에는 쓰지 않는다.
---

# Harness 워크플로우: 계획

사용자가 "harness로 X 하자"처럼 작업을 요청하면 이 문서를 그대로 따른다. 이 문서는 **지시**다. step 완료 판정, 테스트·보호 경로 변조 차단, 미결 사항 확인은 `harness run` / `harness check`가 **강제**한다. 강제는 에이전트가 우회할 수 없으므로, 여기서는 판단이 필요한 일만 지시한다.

작업 이름 `<task>`는 kebab-case로 사람과 정한다(예: `payment-refund`).

```
1. 리서치        관련 코드·메모리만 탐색
2. 설계          work/<task>/design.md 작성 → 사람과 확정
3. 구현 계획     work/<task>/steps/step{N}.md 작성
4. 통합 테스트   design.md의 케이스로 작성 → 사람이 보고 커밋
5. 검토          다른 에이전트·모델로 한 번 검토
6. 실행 안내     "harness run <task>를 실행하세요" 후 멈춤
7. 멈췄을 때     이유별 대처 → harness-recover
8. 끝난 뒤       개선 제안 → harness-retro
```

이 문서는 0~6단계를 다룬다. 7단계는 `.claude/skills/harness-recover/SKILL.md`, 8단계는 `.claude/skills/harness-retro/SKILL.md`를 따른다.

## 0. 시작: 브랜치

- 작업을 시작할 때 **`harness/<task>` 브랜치를 만든다**(`git switch -c harness/<task>`). `harness run`은 이 브랜치가 아니면 실행을 거부한다.
- 이후 대화에서 만드는 모든 산출물(design.md, steps/, 통합 테스트, 그림)은 이 브랜치에 커밋한다. 계획 커밋이 main에 들어가지 않고 기능 PR 하나에 함께 담긴다.
- `harness run`은 커밋 안 된 변경이 있으면 거부한다. 단계를 마칠 때마다 커밋해 두면 된다.

## 1. 리서치

- AGENTS.md의 라우팅을 따라 **관련 있는 코드와 `docs/` 메모리만** 읽는다. 전부 읽지 않는다.
- 찾은 것(관련 파일·모듈·메모리)은 design.md의 "영향 범위"에 남긴다.
- 라우팅이 비어 있거나 틀려서 헤맸다면, 그 사실을 8단계 개선 제안의 재료로 기억해 둔다.

## 2. 설계 — `work/<task>/design.md`

초안은 에이전트가 쓰고 사람과 주고받아 확정한다. 대화를 어떻게 진행할지는 자유지만 **형식은 `references/design-format.md`의 섹션 제목 그대로** 지킨다. 쓰기 전에 그 파일을 읽는다.

- 동작 명세(`N1`, `E1`, `C1`, `D1`)가 통합 테스트와 단위 테스트 케이스의 **원천**이다. 동작은 여기서 고정한다.
- **`## 미결 사항`이 비어 있어야 `harness run`이 실행된다.** 다 정했으면 `없음`이라고 적는다.
- **그림은 design.md에 넣지 않는다.** 필요하면 `work/<task>/diagrams/*.md`에 따로 만든다(`references/visualize.md`).

## 3. 구현 계획 — `work/<task>/steps/step{N}.md`

step 순서는 **파일 이름의 번호 순서**다(`step1.md`, `step2.md`, ...). 별도 목록 파일은 없다. 각 step은 무인 세션 하나가 단위 테스트와 코드를 함께 쓰는 단위다. 설계 원칙과 형식은 `references/step-format.md`를 읽고 따른다.

## 4. 통합 테스트

- design.md의 "통합 테스트 케이스"로 **대화 안에서** 통합 테스트를 쓴다. **사람이 보고 커밋한다.** 완료 기준의 핵심을 사람이 직접 승인하는 자리다.
- 구현 전이므로 실패하는 것이 정상이다.
- 컴파일 언어라면 경계 인터페이스를 시그니처만 있는 **껍데기**로 함께 만들어 컴파일되게 한다.
- 통합 테스트는 `final` 단계에서만 돈다. `step` 단계의 단위 테스트 명령이 통합 테스트를 포함하고 있다면 `.harness/config.toml`을 사람과 고친다.
- `harness run`은 이 테스트를 바꾸지 못하게 막고(커밋된 기존 테스트 파일의 수정·삭제는 변조), 마지막에 통과를 요구한다.

## 5. 검토

사람에게 실행을 안내하기 전에 **다른 에이전트나 다른 모델**로 design.md와 steps/를 한 번 검토받으라고 사람에게 제안한다(같은 모델의 자기 검토는 같은 빈틈을 놓친다). 강제는 아니다. 검토 기준:

- 결정 누락이 없는가
- 동작 명세에 빈칸(예외·비동기·정합성)이 없는가
- 각 step이 자기완결적인가(대화 맥락 없이 읽혀도 되는가)
- step당 맡는 동작 수가 대략 10개를 넘지 않는가
- 경계가 통합 테스트를 쓸 만큼 구체적인가

지적은 사람과 확인한 뒤 반영하고 커밋한다.

## 6. 실행 안내

**"`harness run <task>`를 터미널에서 실행하세요"라고 말하고 멈춘다.** 에이전트가 직접 실행하지 않는다. 사람이 실행하는 것 자체가 계획 승인이다.

안내 전에 확인한다: 미결 사항이 비어 있고, steps/가 있고, 모든 산출물이 `harness/<task>`에 커밋돼 있는가.

`harness run`이 무엇을 하는지 사람이 물으면 `.claude/skills/harness-recover/references/run.md`를 읽고 답한다.

## 다음

- `harness run`이 멈춰 사람이 돌아오면: `.claude/skills/harness-recover/SKILL.md`
- `harness run`이 끝나면(PR 전): `.claude/skills/harness-retro/SKILL.md`
