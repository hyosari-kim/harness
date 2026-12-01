# Harness v2 설계

> 상태: 초안 (축소판) · 2026-11-12
> 표기: **[결정]** 사용자와 합의한 것 · **[판단]** 설계자가 정한 것(검토 대상) · **[빌더]** 구현자에게 맡기는 것

> **구현(v2.0.0)과 달라진 점.** 본문은 구현 전 설계다. 리뷰를 거치며 코드에 더해진 것:
> - `run` 시작 거부 조건 추가: `{prompt_file}` 없음, design.md·step 파일 없음, 없는 `--from` 번호, `work/*/state.json`·`state.json.*`·`runs/`가 gitignore되지 않음.
> - 변조 범위 확대(§8.2): 모든 `.gitignore`·`.git/info/exclude`·`core.excludesFile` 변경, 자기 report 외의 `work/<task>/` 변경, index 플래그(assume-unchanged/skip-worktree)로 숨긴 수정. 도구 캐시(`CACHEDIR.TAG`가 있는 폴더)의 자기 무시 `.gitignore`는 보호 대상을 숨기지 않으면 허용.
> - step마다 체크 후 변조 재검사, 브랜치 변경은 그 시도 실패, 에이전트 자체 커밋은 soft reset 후 판정.
> - 멈춘 step의 변경은 `runs/step{N}-stopped.patch`로 빼고 작업 트리를 되돌림. git 오류(예: pre-commit 훅)도 `failed`로 저장.
> - 체크 명령에도 `session_timeout` 적용. 마지막 커밋은 `reports/`만 담음.
> - `harness check` CLI는 `runs/`에 로그를 남기지 않음(§9). `schema`는 정확히 일치해야 함(§3).
> - 지시 문서(`workflow.md`, `setup.md`, `guides/visualize.md`)를 `.claude/skills/harness-*` skill 네 개로 옮김. 자세한 결정은 `docs/skills-design.md`. 본문의 해당 경로는 새 위치로 고쳤다.

## 1. 의도

에이전트로 개발할 때 쓰는 워크플로우를 **어느 코드베이스에든 셋팅**하고, **어느 코딩 에이전트**(Claude Code, Codex, Cursor 등)로든 같은 방식으로 돌리며, 작업을 거듭할수록 **그 코드베이스가 에이전트에게 더 좋은 상태가 되게** 한다.

참고한 v1(`hyosari-kim/harness_framework` 레포의 `scripts/execute.py`, `.claude/commands/`)에서 바꾸려는 것:

- v1은 step 완료를 **에이전트가 스스로 보고**한다. v2는 하네스가 직접 체크를 돌려 판정한다.
- v1은 Claude Code에 묶여 있다(`claude -p`, CLAUDE.md 중심, Claude 전용 훅). v2는 AGENTS.md와 명령 템플릿으로 에이전트 중립.
- v1은 매 프롬프트에 CLAUDE.md와 `docs/*.md` 전문을 붙인다. v2는 경로만 알려 주고 관련 있는 것만 읽게 한다.
- v1은 실행 중 계획이 틀렸을 때 돌아갈 길이 없다. v2는 에이전트가 "계획이 틀렸다"고 신고하면 멈추고 사람에게 돌아온다.
- v1은 Next.js 템플릿에 묶여 있다. v2는 체크 명령과 테스트 판별 패턴을 설정 파일에서 읽는다.

**이 문서는 축소판이다.** 처음 설계에서 과하다고 판단한 장치는 §12에 "다음 버전으로 미룬 것"으로 남겼다. v2.0은 핵심 가치만 구현한다: **사람과 함께 계획하고, 무인으로 실행하되, step 완료는 에이전트가 아니라 하네스가 판정한다.**

## 2. 목표 · 비목표 · 반목표

**목표**
1. `harness init`으로 기존 코드베이스와 빈 레포 모두에 셋팅한다.
2. agent agnostic: 지시는 모든 에이전트가 읽는 문서(AGENTS.md)로, 강제는 에이전트 바깥의 도구로 한다.
3. **지시와 강제를 분리한다.** 틀리면 비싸고 기계가 판정할 수 있는 것은 강제하고, 판단이 필요한 것은 지시로 둔다.
4. 사람은 세 곳에서 개입한다: 앞단(설계·계획), 뒷단(멈췄을 때), PR(변경 확인과 책임).
5. 작업마다 개선 루프를 돈다: 메모리 갱신·정리, 보호 테스트 추가, 계획 체크리스트 개선. 사람이 고른 것만 반영한다.

**비목표 (v2.0)**
- 설계 대화를 어떻게 진행할지 고정하지 않는다. 산출물 형식만 정하고 진행은 모델에 맡긴다.
- 셋팅 단계에서 보호 테스트의 실제 내용(E2E, 테넌시 등)을 쓰지 않는다. 셋팅 뒤 첫 harness 작업으로 한다.
- step 병렬 실행.
- §12의 미룬 것들.

**반목표** (기술적으로 동작해도 이렇게 되면 실패)
- 에이전트가 스스로 "완료"를 선언해 다음 step으로 넘어갈 수 있다.
- `run` 중 에이전트가 보호 테스트나 이미 커밋된 테스트를 바꿔서 통과한다.
- `init`이 기존 파일을 몰래 덮어쓴다.
- 특정 에이전트에서만 워크플로우가 동작한다.
- 메모리가 쌓이기만 해서 라우팅이 점점 나빠진다.
- 매 작업 끝의 개선 제안이 번거로워 사람이 습관적으로 무시하게 된다.

## 3. 제약

- **[결정]** 하네스는 **따로 설치하는 도구**다. 각 코드베이스에는 설정과 지시 문서만 둔다. `uv tool install git+<레포 URL>` 형태로 설치한다.
- **[결정]** 도구 이름은 `harness`. 문서에서 흐름 자체를 부를 때는 "워크플로우".
- **[판단]** Python 3.11+, **표준 라이브러리만** 사용한다(설정 파일 읽기는 `tomllib`).
- **[결정]** 설정 파일 형식은 TOML.
- **[결정]** 지시의 단일 원천은 AGENTS.md. CLAUDE.md는 `@AGENTS.md`로 가리키기만 한다.
- **[판단]** 원격 저장소는 GitHub을 가정한다(GitHub Actions).
- **[결정]** 설정 파일의 `harness_version`과 설치된 도구 버전이 다르면 **경고만** 한다. 설정 파일 스키마의 메이저 버전이 다를 때만 실행을 거부한다.

## 4. 전체 구조

| 층 | 언제 | 무엇 |
|---|---|---|
| 셋팅 | 처음 한 번 | `harness init` + 셋팅 세션: 체크 명령, 메모리 라우팅, 보호 테스트 자리, CI |
| 워크플로우 | 작업마다 | 대화(리서치 → 설계 → 구현 계획 → 통합 테스트) → 사람이 `harness run` → 무인 실행 → PR |
| 개선 루프 | 작업 끝마다, `run` 뒤 대화에서 | 메모리 추가·정리, 보호 테스트, 계획 체크리스트 제안 → 사람이 고름 → PR |

**지시와 강제의 배치**

| | 어디에 | 무엇을 |
|---|---|---|
| 지시 | AGENTS.md, `.claude/skills/harness-*` (setup, plan, recover, retro) | 리서치·설계·계획 진행, 문서 형식, 검토, 개선 제안 |
| 강제 | `harness run`, `harness check`, CI | step 완료 판정, 테스트·보호 경로 변조 차단, 미결 사항 확인, PR 전 검증 |

## 5. 명령

```bash
harness init [--dry-run]        # 셋팅 (§11)
harness run <task> [--from N]   # 무인 실행. 다시 실행하면 멈춘 곳부터 (§8)
harness check <step|final>      # 검증 (§9)
```

- **[결정]** 작업은 에이전트 대화 안에서 "harness로 X 하자"처럼 **명시적으로** 시작한다.
- **[결정]** `harness run`은 **사람이 터미널에서 직접** 실행한다. 실행하는 것 자체가 계획 승인이다.

## 6. 파일 배치

```
AGENTS.md                      harness 안내 블록 (<!-- harness:start --> ~ <!-- harness:end -->)
CLAUDE.md                      @AGENTS.md
docs/                          코드베이스 메모리 (셋팅 세션과 개선 루프가 관리)

.harness/
  config.toml                  체크 명령, 단계, 테스트 패턴, 보호 경로, 에이전트 명령, 실행 설정
.claude/skills/
  harness-setup/               셋팅 세션 지시 (§11.2)
  harness-plan/                작업마다 따르는 지시 0~6단계 (§7). references/에 design.md·step 형식, visualize.md
  harness-recover/             멈췄을 때 (§7.6). references/run.md: harness run이 하는 일
  harness-retro/               끝난 뒤 개선 제안 (§10)
.github/workflows/harness.yml  harness check final
tests/guarded/                 보호 테스트

work/<task>/
  design.md                    설계 (원본)
  diagrams/*.md                (선택) 그림. 원본 아님
  steps/step{N}.md             구현 계획
  reports/step{N}.json         에이전트가 씀
  state.json                   하네스가 씀 (gitignore)
  runs/                        세션 출력, check 결과 (gitignore)
```

- 지시 문서(skill)는 도구 안에 기본값이 있고, `init`이 레포로 복사한다. 에이전트가 레포 밖 경로를 읽지 못하는 경우가 있기 때문이다. skill을 지원하지 않는 에이전트는 AGENTS.md 블록을 따라 같은 파일을 읽는다.
- **[판단]** `state.json`과 `runs/`는 커밋하지 않는다. step마다 상태 커밋이 생기면 PR이 지저분해지고 충돌이 난다. `design.md`, `steps/`, `reports/`는 커밋해서 PR에서 볼 수 있게 한다.

## 7. 워크플로우: 에이전트 대화 안 (지시) — `harness-plan`, `harness-recover`, `harness-retro` skill

AGENTS.md의 harness 블록:

```markdown
## Harness 워크플로우
사용자가 "harness"로 작업을 요청하면 아래 파일을 읽고 그대로 따른다. skill로 이미 불러왔다면 다시 읽지 않는다.
- 셋팅: `.claude/skills/harness-setup/SKILL.md`
- 작업 시작(설계·계획): `.claude/skills/harness-plan/SKILL.md`
- `harness run`이 멈췄을 때: `.claude/skills/harness-recover/SKILL.md`
- `harness run`이 끝난 뒤: `.claude/skills/harness-retro/SKILL.md`
```

워크플로우의 구성 **[결정]** (문구는 [빌더]):

```
1. 리서치       AGENTS.md 라우팅을 따라 관련 코드·메모리만 탐색
2. 설계         work/<task>/design.md 작성 → 사람과 주고받기
3. 구현 계획    work/<task>/steps/step{N}.md 작성
4. 통합 테스트  design.md의 케이스로 작성 → 사람이 보고 커밋
5. 검토         다른 에이전트·모델로 design.md와 steps/를 한 번 검토받기
6. 실행 안내    "harness run <task>를 실행하세요" 후 멈춤
7. 멈췄을 때    stopped 이유별 대처
8. 끝난 뒤      개선 제안
```

### 7.1 리서치
- 작업 요청을 받으면 AGENTS.md 라우팅을 따라 **관련 있는 코드와 메모리만** 탐색한다. 결과는 design.md의 "영향 범위"에 남긴다.
- 라우팅이 잘 되어 있다는 전제는 셋팅 세션(§11.2)과 개선 루프(§10)가 만든다.

### 7.2 설계 — `design.md`
에이전트가 초안을 쓰고 사람과 주고받아 확정한다. 대화 방식은 모델에 맡긴다. **[결정]** 형식:

```markdown
# 설계: {작업명}

## 목표 / 비목표
## 영향 범위        리서치 결과: 관련 파일·모듈·메모리
## 결정             결정마다: 선택 / 대안 / 트레이드오프 / 이유
## 경계             API, 이벤트, 스키마 — 통합 테스트가 기대는 곳
## 동작 명세        `ID: 상황 → 기대 결과`
  ### 정상 흐름          N1, N2, ...
  ### 예외 상황          E1, ...
  ### 비동기·동시성      C1, ...
  ### 데이터 정합성      D1, ...
## 통합 테스트 케이스  어떤 동작 ID들을 경계 수준에서 확인하는지
## 보호 테스트 영향   새로 보호할 회귀, 영향받는 보호 테스트
## 미결 사항         비어 있어야 실행 가능 (harness run이 확인)
```

- 동작 명세가 통합 테스트와 단위 테스트 케이스의 원천이다. 동작은 여기서 고정한다.
- **[결정]** 그림은 design.md에 넣지 않는다. 필요하면 `work/<task>/diagrams/*.md`(Mermaid)로 따로 만든다. 사람이 파악하기 위한 보조 자료이고, 계획·실행은 읽지 않는다. 그리는 요령은 `harness-plan/references/visualize.md`.

### 7.3 구현 계획 — `steps/step{N}.md`
v1 `harness.md`의 step 설계 원칙(scope 최소화, 자기완결성, 사전 준비, 시그니처 수준 지시, 구체적 주의사항, kebab-case 네이밍)을 그대로 쓴다. 바뀌는 점:

- 완료 기준은 "실행 가능한 AC 커맨드"가 아니라 **이 step이 맡는 동작의 단위 테스트**다. 판정은 하네스가 `check step`으로 한다.
- step 문서에 검증 절차·status 갱신 지시를 두지 않는다. 세션은 report만 쓴다.
- **그 step에 필요한 결정은 step 문서 안에 직접 적는다.** `docs/` 경로는 배경 참고용으로만 준다(문서 전문을 프롬프트에 넣지 않으므로, §8.4).
- **[결정]** 테스트 케이스는 다시 적지 않고 design.md의 동작 ID로 가리킨다. 그 step에서만 생기는 케이스만 직접 적되, 규칙과 경계값으로 쓴다. 맡는 동작이 대략 10개를 넘으면 step을 나눈다 **[판단]**.

```markdown
## 시그니처
- `src/payments/service.ts`: `pay(req: PayRequest): Promise<PayResult>`

## 테스트
- 맡는 동작: N1, E2, E3, D1
- 이 step에서만 생기는 케이스:
  - 금액 검증: 0, 음수, 상한 초과 → 거부 / 1, 상한 → 허용
```

- step 순서는 파일 이름 번호 순서다. step 목록 파일은 두지 않는다 **[판단]**.

### 7.4 통합 테스트 — 대화 안에서, 사람이 커밋 **[결정]**
- 에이전트가 design.md의 "통합 테스트 케이스"로 통합 테스트를 쓰고, 사람이 보고 커밋한다. **완료 기준의 핵심을 사람이 직접 승인한다.**
- 아직 구현 전이라 실패하는 것이 정상이다. 컴파일 언어라면 경계 인터페이스를 시그니처만 있는 껍데기로 함께 만들어 컴파일되게 한다(지시).
- 통합 테스트는 `final` 단계에서만 돈다. 셋팅 세션이 `step` 단계의 단위 테스트 명령이 통합 테스트를 포함하지 않게 설정한다.
- `run`은 이 테스트를 바꾸지 못하게 막고(§8.2), 마지막에 통과를 요구한다(§8.1).

### 7.5 검토 **[결정]**
- 사람에게 실행을 안내하기 전에, 다른 에이전트나 모델로 design.md와 steps/를 한 번 검토받으라고 지시한다. 검토 기준: 결정 누락, 동작 명세의 빈칸(예외·비동기·정합성), step의 자기완결성, 맡는 동작 수, 경계가 통합 테스트를 쓸 만큼 구체적인지.
- 강제하지 않는다. 판단이 필요한 일이기 때문이다.

### 7.6 멈췄을 때
`run`이 `stopped`로 끝나면 사람이 대화로 돌아온다. `harness-recover`는 이유별 대처를 지시한다:
- `blocked`: 외부 조건(API 키, 권한 등)을 사람이 해결 → `harness run <task>` 재실행
- `plan_invalid`: report의 이유를 보고 design.md·steps/를 함께 고침 → 어디부터 다시 돌릴지 사람이 정해 `harness run <task> --from N`
- `failed` / `final_failed`: `runs/`의 실패 출력을 보고 원인 파악 → 대화에서 고치거나 계획 수정 → 재실행

## 8. 실행: `harness run <task>` (강제)

### 8.1 순서

```
시작 확인        design.md "미결 사항"이 비어 있지 않으면 거부
                 커밋 안 된 변경이 있으면 거부 ("먼저 커밋하세요")
                 현재 브랜치가 harness/<task>가 아니면 거부
                 계획 요약(step 목록) 출력 후 바로 진행
step 1..N        구현 세션(단위 테스트 + 코드) → 변조 검사 → check step → 커밋
마무리           check final (처음 커밋한 통합 테스트가 이제 통과해야 함)
                 통과 → reports/ 커밋 → "PR을 올리세요"
                 실패 → stopped(final_failed), 출력은 runs/에
이후 (대화)      개선 제안 (§10)
```

- **[결정]** step마다 구현 세션 **하나**가 단위 테스트와 코드를 함께 쓴다. 테스트 세션 분리는 미룬다(§12).
- **[결정]** PR은 사람이 올린다. `run`은 브랜치와 커밋까지만 한다.
- **[판단]** 브랜치는 대화 단계에서 만든다. `harness-plan`은 작업을 시작할 때 `harness/<task>` 브랜치를 만들라고 지시하고, design.md·steps/·통합 테스트는 모두 이 브랜치에 커밋한다. `run`은 브랜치를 만들지 않고 확인만 한다. 이유: 계획 커밋이 main에 들어가지 않고 기능 PR 하나에 함께 담긴다. 또 클린 트리를 요구하면, 멈춘 뒤 대화에서 고친 테스트가 커밋 전이라 변조로 판정돼 되돌려지는 일이 없다.

### 8.2 step 하나의 처리

```python
def run_step(step):
    start = git_head()
    for attempt in range(MAX_RETRIES):          # config: run.max_retries (기본 3)
        result = agent(prompt(step, prev_failure))  # config: agent 명령 템플릿
        if result.crashed_or_timeout:
            prev_failure = result.stderr_tail; continue
        report = read_report(step)               # 형식 검증
        if report.blocked:      return stop(step, "blocked", report.reason)
        if report.plan_invalid: return stop(step, "plan_invalid", report.reason)
        violations = tampered(start)             # 보호 경로 · 기존 테스트 수정·삭제
        if violations:
            restore(violations); prev_failure = f"건드리면 안 되는 파일: {violations}"; continue
        ok, output = check("step")
        if ok:
            commit(step)                         # feat 커밋 한 번
            return set_status(step, "done")
        prev_failure = output_tail
    return stop(step, "failed", prev_failure)
```

- **완료는 하네스만 정한다.** 에이전트는 report로 `blocked`·`plan_invalid`를 신고할 수 있지만 완료는 신고할 수 없다.
- **재시도 횟수는 하네스만 센다.** 프롬프트에 자체 재시도 횟수를 지시하지 않는다(v1의 이중 재시도 제거).
- **변조 검사** (`start` 커밋 대비 diff):
  - 보호 경로(`guarded.paths`)의 추가·수정·삭제
  - `start` 시점에 이미 있던 테스트 파일(`tests.patterns`)의 수정·삭제 — 사람이 커밋한 통합 테스트와 이전 step의 테스트가 여기에 해당한다
  - 새 테스트 파일 추가는 허용
- **[결정]** `.skip` 같은 탈출구는 없다. 테스트나 계획이 틀렸다고 판단하면 `plan_invalid`로 신고한다.
- 세션 타임아웃은 `config.toml`의 `run.session_timeout`. 넘으면 크래시와 같이 재시도한다.
- 커밋 메시지 형식은 [빌더](conventional commits, 예: `feat(<task>): step N — <name>`).

### 8.3 상태 — `state.json` (하네스만 씀, 커밋 안 함)

| 상태 | 의미 |
|---|---|
| `pending` | 아직 안 돔 |
| `done` | check 통과, 커밋됨 |
| `stopped` | 멈춤. `reason`: `blocked` · `plan_invalid` · `failed` · `final_failed`, 그리고 `detail` |

- `run`을 다시 실행하면 첫 `pending` 또는 `stopped` step부터(모두 `done`이면 마무리부터) 이어 간다.
- **[결정]** `--from N`은 step N부터 끝까지를 `pending`으로 되돌린다. 어디부터 다시 돌릴지는 사람이 정한다.
- **[결정]** 이때 이전 실행에서 하네스가 만든 step N 이후의 커밋을 `git revert`로 되돌린 뒤 다시 돌린다. 기록을 고쳐 쓰지 않고 되돌리는 커밋을 새로 쌓는다. 이유: 계획이 바뀌어 틀린 것이 된 이전 단위 테스트가 "이미 있는 테스트"로 보호되어 새 구현을 막는 일을 없앤다.
  - 되돌릴 커밋을 찾을 수 있게 하네스는 step마다 커밋 해시를 `state.json`에 기록한다 **[판단]**.
  - 되돌리는 범위는 하네스의 step 커밋뿐이다. 사람이 대화에서 한 커밋(계획 수정, 통합 테스트)은 건드리지 않는다.
  - revert가 충돌하면 중단하고 사람에게 알린다 **[판단]**.
- 실행 중에는 하네스가 상태를 메모리에 들고 있다가 파일에 덮어쓴다. 에이전트가 이 파일을 바꿔도 판정에 영향이 없다.

### 8.4 report와 프롬프트

**`reports/step{N}.json`** (에이전트가 씀, 하네스가 형식 검증) **[판단]**:
- `summary`: 이 step의 산출물
- `decisions`, `notes_for_next`: 다음 step에 넘길 것
- `blocked`: `{reason}` 또는 없음
- `plan_invalid`: `{reason, what_plan_missed}` 또는 없음 — `what_plan_missed`는 개선 루프의 재료

바뀐 파일 목록은 하네스가 git에서 구한다.

**프롬프트 조립** — 문서 전문을 넣지 않는다:
```
1. 구현 세션 역할 프롬프트 (도구 내장)
2. step{N}.md
3. 이전 step report의 summary · decisions · notes_for_next
4. 재시도일 때: 직전 실패 출력의 뒷부분
```
AGENTS.md는 각 에이전트가 스스로 읽으므로 넣지 않는다.

### 8.5 에이전트 호출 **[결정]**
어댑터 코드를 두지 않고 `config.toml`의 **명령 템플릿**으로 부른다. 하네스는 프롬프트를 파일로 쓰고 `{prompt_file}`을 바꿔 넣어 실행한 뒤 종료 코드와 출력만 본다.

```toml
[agent]
command = "claude -p --permission-mode acceptEdits < {prompt_file}"
# command = "codex exec - < {prompt_file}"
```

각 에이전트의 정확한 무인 실행 명령과 권한 플래그는 셋팅 세션이 정한다(§13 확인 필요).

## 9. 검증: `harness check <stage>` **[결정]**

- `config.toml`의 `stages.<stage>`에 적힌 체크를 차례로 실행하고, 하나라도 실패하면 0이 아닌 종료 코드로 끝난다. 출력은 표준 출력과 `runs/`에 남긴다.
- 단계는 둘:
  - `step`: step 완료 판정 (lint, typecheck, 단위 테스트 등)
  - `final`: PR 전 판정 (통합, E2E, 테넌시, 키 유출, 권한 등)
- 부르는 곳: `run`의 step 판정(`step`), `run` 마무리(`final`), CI(`final`).
- 체크 명령은 설정 파일에만 있고 강제 코드에는 없다.
- git 훅은 만들지 않는다. 원하면 사람이 `harness check step`을 기존 훅에 연결한다.

```toml
harness_version = "2.0.0"
schema = 1

[checks]
lint        = "pnpm lint"
typecheck   = "pnpm tsc --noEmit"
unit        = "pnpm vitest run"
integration = "pnpm vitest run -c vitest.integration.ts"
e2e         = "pnpm playwright test tests/guarded/e2e"
tenancy     = "pnpm vitest run tests/guarded/tenancy"
secrets     = "gitleaks detect --no-banner"

[stages]
step  = ["lint", "typecheck", "unit"]
final = ["integration", "e2e", "tenancy", "secrets"]

[tests]
patterns = ["**/*.test.ts", "**/*.test.tsx", "tests/**"]

[guarded]
paths = ["tests/guarded/**", ".harness/**", ".claude/skills/harness-*/**"]

[agent]
command = "claude -p --permission-mode acceptEdits < {prompt_file}"

[run]
max_retries     = 3
session_timeout = 1800
```

## 10. 개선 루프 — `run` 뒤 대화에서 **[결정]**

- `run`이 끝나면 `harness-retro`에 따라 에이전트가 이번 작업(`design.md`, `steps/`, `reports/`, `runs/`의 실패·재시도 기록)을 돌아보고 제안한다:
  - 메모리 추가·수정: 새로 알게 된 구조, 결정, 함정 → `docs/`와 AGENTS.md 라우팅
  - 메모리 정리: 낡았거나 틀렸거나 중복된 메모리 삭제·병합
  - 보호 테스트: 회귀로 지켜야 할 것 → `tests/guarded/`에 추가
  - 계획 체크리스트: 계획이 놓친 것(`plan_invalid`의 `what_plan_missed` 등) → `harness-plan`의 설계·계획 지시 개선
- **매번 제안하되, 건너뛰기 쉽게 한다.** 제안은 짧은 목록으로 내고, 사람이 고른 것만 반영한다. 고를 게 없으면 한 마디로 넘어간다.
- 반영은 **기능 PR 안에 별도 커밋**으로 한다(`chore(memory): ...`, `test(guarded): ...`, `chore(harness): ...`).
- 보호 경로는 `run`의 무인 세션만 막는다(§8.2). 대화에서 사람이 고른 변경은 막지 않는다.

## 11. 셋팅: `harness init` **[결정]**

### 11.1 도구가 하는 일

1. `.harness/`가 이미 있으면 **거부**한다(재셋팅·업그레이드는 v2.0 범위 밖).
2. 할 일을 목록으로 보여 주고 `y`를 받아 진행한다. `--dry-run`은 목록만 보여 준다.
3. 만드는 것:
   - `.harness/config.toml`(빈 틀), `.claude/skills/harness-*`(setup, plan, recover, retro). 같은 이름의 skill이 이미 있으면 거부한다
   - AGENTS.md: 없으면 만들고, 있으면 harness 블록만 추가
   - CLAUDE.md: 없으면 `@AGENTS.md` 한 줄로 만들고, 있으면 그 줄이 없을 때만 추가
   - `.github/workflows/harness.yml`: 없을 때만 만들고, 있으면 건너뛰고 알림. 기존 CI 파일은 건드리지 않음
   - `tests/guarded/`, `.gitignore`에 `work/*/state.json`, `work/*/runs/` 추가
4. 끝나면 "에이전트에서 harness 셋팅을 진행하세요"라고 안내한다.

### 11.2 셋팅 세션 — `harness-setup` skill (에이전트 + 사람)

**기존 코드베이스**
- 기술 스택 확인 → `config.toml`의 체크 명령, 단계, 테스트 패턴, 에이전트 명령 채우기. 없는 체크는 빼고 사람에게 알린다.
- **이미 실패하는 체크가 있으면** 고치거나, 그 단계에서 빼거나, 범위를 좁힌 명령으로 바꾼다. 어느 쪽인지는 사람과 정한다(기준선 장치는 두지 않음).
- `step`의 단위 테스트 명령이 통합 테스트를 포함하지 않게 한다.
- **[판단]** 테스트 러너 설정 파일(`vitest.config.*`, `playwright.config.*`, `pytest.ini`, `conftest.py` 등)을 `guarded.paths`에 넣는다. 이유: 테스트 파일은 그대로 두고 러너 설정만 바꿔 테스트를 빼는 우회를 막는다. `package.json`처럼 의존성 추가 때문에 에이전트가 고쳐야 하는 파일은 넣지 않는다. 이 틈은 PR에서 사람이 확인한다.
- 코드베이스 탐색 → `docs/`에 아키텍처·모듈 지도·주요 결정 작성(기존 문서는 살림) → AGENTS.md 라우팅 작성.
- 팀으로 쓴다면 CODEOWNERS로 `tests/guarded/`와 `.harness/`에 리뷰어를 거는 방법을 안내한다(선택).
- 마지막에 `harness check step`과 `harness check final`이 실제로 도는지 확인한다.

**빈 레포**
- 사람과 기술 스택을 정하고 ADR로 남긴다.
- 테스트 하나가 실제로 도는 최소 뼈대(패키지 설정, 테스트 러너, lint)를 셋팅 세션 안에서 만든다. 이유: `run`은 `check step`으로만 완료를 판정하므로, 첫 작업 전에 체크 명령이 동작해야 한다.
- 그 뒤 기존 코드베이스와 같은 순서로 채운다.

셋팅 뒤 **첫 harness 작업**으로 보호 테스트의 실제 내용(E2E, 테넌시, 키 유출, 권한)을 쓰는 것을 권장한다.

## 12. 다음 버전으로 미룬 것

처음 설계에서 과하다고 판단해 v2.0에서 뺀 것. 실제로 써 보고 필요가 확인되면 되살린다.

| 미룬 것 | 되살릴 신호 |
|---|---|
| step마다 테스트 세션 분리, 스텁, 레드 확인 | 구현 세션이 자기 구현에 맞춘 약한 단위 테스트를 쓰는 일이 잦을 때 |
| 역할별 에이전트·모델 (테스트·구현 교차 검증) | 위와 함께 |
| 기준선(`baseline.json`) | 이미 실패하는 체크를 셋팅에서 정리하기 어려운 코드베이스가 많을 때 |
| 파일별 승인 해시, 동작 ID 단위 무효화 | `--from N`을 잘못 골라 문제가 생기는 일이 잦을 때 |
| `finalize` 재시도 루프 | `final_failed`가 잦고, 고치는 일이 기계적일 때 |
| `init --upgrade`, `--verify`, 기존 훅 도구 연동 | 셋팅한 레포가 늘고 도구 업그레이드가 잦을 때 |
| 문서 검토 명령(`check doc`) | 검토를 자주 건너뛰어 계획 품질이 떨어질 때 |
| 에이전트별 훅, CODEOWNERS 기본 설치 | 팀 사용이 늘 때 |
| 레포별 프롬프트 덮어쓰기 | 내장 프롬프트로 안 맞는 코드베이스가 생길 때 |

## 13. 확인이 필요한 것 (구현 전)

- 각 에이전트(Claude Code, Codex, Cursor)의 무인 실행 명령, 권한 플래그, 프롬프트 전달 방식(stdin/인자).
- 각 에이전트가 AGENTS.md를 자동으로 읽는지. CLAUDE.md의 `@AGENTS.md` 불러오기가 동작하는지.

## 14. 빌더에게 맡기는 것

- `harness-*` skill, 구현 세션 역할 프롬프트의 문구
- report·state JSON의 정확한 스키마(§8.3, §8.4 필드는 지킨다)
- 도구 내부 모듈 구조, CLI 출력 형태, 커밋 메시지 형식
- v1 코드(`execute.py`, 테스트) 중 재사용할 부분
