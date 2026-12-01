# 지시 문서의 skill 전환 설계

> 상태: 구현됨 · 2026-12-01
> 표기: **[결정]** 사용자와 합의한 것 · **[판단]** 설계자가 정한 것(검토 대상) · **[빌더]** 구현자에게 맡기는 것
> 기준 문서: `docs/design.md` (v2.0). 이 문서는 그중 §4 지시의 배치, §6 파일 배치, §7 워크플로우, §10 개선 루프, §11 셋팅을 바꾼다.

## 1. 목표 / 비목표

**목표**
1. `init`이 레포에 복사하는 지시 문서(`workflow.md`, `setup.md`, `guides/visualize.md`)를 skill 형식으로 바꾼다. skill을 지원하는 에이전트는 필요한 단계의 지시만 불러온다.
2. skill을 지원하지 않는 에이전트도 지금처럼 동작한다. 별도 판정 없이 AGENTS.md가 같은 파일을 가리키게 한다.
3. "지시와 강제의 분리"를 유지한다. 강제 코드(`run`, `check`, 변조 검사)는 바뀌지 않는다.

**비목표**
- 강제 코드를 skill로 옮기거나 줄이는 것. `harness` CLI는 지금처럼 따로 설치하는 도구로 남는다(design.md §3).
- 업그레이드(`init` 재실행, 이미 셋팅된 레포의 이전). design.md §12에 미룬 그대로 둔다. 이미 셋팅된 레포는 `.harness/workflow.md`를 계속 쓴다.
- 무인 step 세션의 역할 프롬프트(`role_prompt.md`)를 skill로 바꾸는 것. 하네스가 `{prompt_file}`로 직접 넣어야 하므로 그대로 둔다.
- 에이전트별 hook, 플러그인 배포.

## 2. 결정

### 2.1 skill은 레포 안에 둔다 **[결정]**
- **선택**: `init`이 대상 레포에 skill 파일을 만든다.
- **대안**: 사용자 전역(`~/.claude/skills` 등)이나 플러그인으로 배포.
- **트레이드오프**: 레포마다 그 시점 버전으로 굳는다(업그레이드 문제는 그대로). 대신 아래 셋을 지킨다.
- **이유**
  - skill을 지원하지 않는 에이전트가 AGENTS.md를 따라 파일을 읽으려면 레포 안에 있어야 한다(design.md §6의 "에이전트가 레포 밖 경로를 읽지 못하는 경우" 와 같은 이유).
  - 개선 루프의 "계획 체크리스트"(design.md §10)는 레포별로 지시를 고친다. 전역에 두면 이 흐름이 사라진다.
  - 보호 경로로 무인 세션의 수정을 막을 수 있다.

### 2.2 지원 여부를 판정하지 않고 같은 파일로 모은다 **[결정]**
- AGENTS.md의 harness 블록이 skill 파일의 경로를 직접 가리킨다.
- skill을 지원하는 에이전트는 description을 보고 불러오고, 지원하지 않는 에이전트는 블록의 지시대로 파일을 일반 문서로 읽는다. 원본은 하나다.
- **이유**: 에이전트는 자기가 모르는 기능을 모른다고 판단할 수 없다. 하네스도 사람이 대화에 쓰는 에이전트를 알 수 없다(`[agent] command`는 무인 세션용이다). 지원 목록 표는 금방 낡는다.

### 2.3 단계별로 skill 네 개로 나눈다 **[판단]**
- **선택**: `workflow.md` 한 파일을 쓰는 시점에 따라 나눈다.

  | skill | 원래 위치 | 쓰는 때 |
  |---|---|---|
  | `harness-setup` | `setup.md` | `init` 직후 셋팅 세션 |
  | `harness-plan` | `workflow.md` 0~6단계, `guides/visualize.md` | "harness로 X 하자" |
  | `harness-recover` | `workflow.md` 7단계 | `harness run`이 멈춰 대화로 돌아왔을 때 |
  | `harness-retro` | `workflow.md` 8단계 | `harness run`이 끝난 뒤, PR 전 |

- **대안**: `workflow.md`를 skill 하나로 그대로 옮긴다.
- **트레이드오프**: 파일과 진입점이 늘어난다. 단계 사이 연결(예: plan 끝에서 "멈추면 recover를 쓴다")을 문서에 적어 둬야 한다.
- **이유**: 지금은 어느 단계든 172줄 전체를 읽는다. 단계마다 필요한 부분만 읽게 되고, 각 skill의 description이 트리거 상황과 1:1로 맞는다.
- 이름 앞의 `harness-`는 사용자가 가진 다른 skill과 겹치지 않게 하려는 것이다.

### 2.4 skill 디렉터리는 `.claude/skills/` **[결정]**
조사한 지원 현황(2026-12 기준 문서·검색 결과, 이 기계에서 실측하지 않음):

| 위치 | Claude Code | Codex | Cursor |
|---|---|---|---|
| `.claude/skills/` | 읽음 | 문서에 없음 | 읽음(호환용) |
| `.agents/skills/` | 문서에 없음 | 읽음 | 읽음(목록에 안 뜬다는 버그 보고 있음) |

- **선택**: `.claude/skills/`. Claude Code·Cursor는 skill로 불러오고, Codex는 AGENTS.md 블록을 따라 같은 파일을 일반 문서로 읽는다.
- **대안**
  - `.agents/skills/`: Codex·Cursor는 skill로 읽지만, Claude Code는 CLAUDE.md의 `@AGENTS.md`를 거쳐야 한다. 이 불러오기는 setup.md에서 "확인 필요"로 남아 있다.
  - 두 곳 모두(한쪽은 symlink): Cursor가 같은 이름을 두 번 볼 수 있고 Windows에서 symlink가 깨질 수 있다.
- **이유**: 대체 경로(AGENTS.md)를 타는 쪽이 Codex인데, Codex는 AGENTS.md를 직접 읽는다. 확인되지 않은 `@AGENTS.md` 불러오기에 기대지 않는다.
- **이름**: `harness-setup`처럼 하이픈으로 짓는다 **[결정]**. 공통 형식의 `name`은 소문자·숫자·하이픈만 허용하고, `harness:setup` 같은 콜론 이름은 Claude Code 플러그인 이름공간이라 레포 배치와 맞지 않는다.

### 2.5 skill의 형식 **[판단]**
- 에이전트 공통 형식만 쓴다: `.claude/skills/<name>/SKILL.md`, frontmatter는 `name`, `description` 두 개. 에이전트 전용 필드(Codex의 `agents/openai.yaml` 등)는 쓰지 않는다.
- 긴 형식 예시는 `references/`로 뺀다. SKILL.md 본문은 순서와 규칙만 담는다.
- **description은 "harness"를 명시했을 때만 맞도록** 쓴다. design.md §5의 [결정] "작업은 명시적으로 시작한다"를 지키기 위해서다. 예:
  - `harness-plan`: "사용자가 'harness로 X 하자'처럼 harness를 명시해 작업을 요청할 때 쓴다. 설계·구현 계획·통합 테스트까지 진행하고 `harness run` 실행을 안내한다."
  - 문구는 [빌더].

### 2.6 무인 세션이 skill을 쓰지 않게 한다 **[판단]**
- 문제: 무인 step 세션도 레포에서 돌기 때문에 skill 목록에 `harness-*`가 보인다. 프롬프트에 "harness"가 들어 있어 `harness-plan`을 불러오면 브랜치를 만들거나 커밋하려 할 수 있다.
- **선택**: `role_prompt.md`의 기존 문장 "`.harness/workflow.md`(대화용 워크플로우)를 따르지 않는다"를 "`harness-*` skill(대화용 워크플로우)을 쓰지 않는다"로 바꾼다.
- 어겨도 강제 코드가 잡는다: 브랜치 변경은 그 시도 실패, 자체 커밋은 soft reset 후 판정, `work/<task>/` 변경은 변조(design.md 맨 위 "달라진 점"). 지시는 헛도는 시도를 줄이는 용도다.

### 2.7 skill 파일을 보호 경로에 넣는다 **[판단]**
- `config.toml` 템플릿의 `[guarded] paths` 기본값에 `.claude/skills/harness-*/**`를 추가한다. 지금 `.harness/**`가 `workflow.md`를 보호하는 것과 같다.
- 대화에서 사람이 고른 개선(개선 루프의 계획 체크리스트)은 지금처럼 막지 않는다.

## 3. 바뀌는 파일 배치

```
AGENTS.md                         harness 블록: skill 경로를 가리킴
CLAUDE.md                         @AGENTS.md (그대로)
.harness/
  config.toml                     그대로 (guarded 기본값만 추가)
.claude/skills/
  harness-setup/SKILL.md
  harness-plan/SKILL.md
  harness-plan/references/design-format.md   design.md 형식, 동작 ID 규칙, 미결 사항 규칙
  harness-plan/references/step-format.md     step 설계 원칙, 형식 예
  harness-plan/references/visualize.md       guides/visualize.md 이동
  harness-recover/SKILL.md
  harness-retro/SKILL.md
```

- `.harness/workflow.md`, `.harness/setup.md`, `.harness/guides/`는 새로 셋팅하는 레포에는 만들지 않는다.
- `workflow.md` 6단계의 "`harness run`이 하는 일"은 사람의 질문에 답하려는 참고 정보다. `harness-recover`의 references로 옮기고 `harness-plan`에서 경로로 가리킨다 **[판단]**.
- 각 SKILL.md의 마지막에 다음 단계 skill을 적는다. 예: plan 끝 "멈추면 `harness-recover`, 끝나면 `harness-retro`".

AGENTS.md 블록 (문구는 [빌더]):

```markdown
<!-- harness:start -->
## Harness 워크플로우
사용자가 "harness"로 작업을 요청하면 아래 파일을 읽고 그대로 따른다. skill로 이미 불러왔다면 다시 읽지 않는다.
- 셋팅: `.claude/skills/harness-setup/SKILL.md`
- 작업 시작(설계·계획): `.claude/skills/harness-plan/SKILL.md`
- `harness run`이 멈췄을 때: `.claude/skills/harness-recover/SKILL.md`
- `harness run`이 끝난 뒤: `.claude/skills/harness-retro/SKILL.md`
<!-- harness:end -->
```

## 4. 코드 변경 범위

| 파일 | 변경 |
|---|---|
| `src/harness/templates/` | `workflow.md`·`setup.md`·`visualize.md`를 `skills/harness-*/` 구조로 옮기고 나눈다. `agents_block.md`는 §3 블록으로. `config.toml`은 guarded 기본값 추가. `role_prompt.md`는 §2.6 문장. |
| `src/harness/init.py` | `.harness/workflow.md`·`setup.md`·`guides/visualize.md` 생성을 skill 파일 생성으로 바꾼다. 끝 안내 문구의 `.harness/setup.md`를 새 경로로. |
| `src/harness/init.py` | skill 디렉터리 충돌: 같은 이름(`.claude/skills/harness-*`)이 이미 있으면 **거부**한다 **[판단]**. 이유: 건너뛰면 AGENTS.md가 내용이 다른 파일을 가리키게 되고, 덮어쓰면 반목표("init이 기존 파일을 몰래 덮어쓴다")에 걸린다. 거부는 아무 파일도 쓰기 전에 한다(`.harness/` 존재 검사와 같은 자리). |
| `tests/test_templates.py` | 경로를 새 위치로. 지금 확인하는 단어는 나뉜 파일들을 합쳐서 확인한다(내용이 빠지지 않았는지). 추가: 각 SKILL.md의 frontmatter에 `name`·`description`이 있고 `name`이 디렉터리 이름과 같다. AGENTS.md 블록의 경로가 실제 템플릿 파일과 맞는다. |
| `tests/test_init.py` | 만들어지는 파일 목록, 충돌 거부, 실패 시 "실행하지 않음" 목록 경로. |
| `docs/design.md` | §4, §6, §7, §10, §11, §13을 이 문서에 맞게 고친다. |
| `README.md` | `init`이 만드는 것, 셋팅 순서의 경로. |

- `run`, `check`, `tamper`, `state`, `git`, `prompt`(역할 프롬프트 읽기 외)는 바꾸지 않는다.
- 템플릿 디렉터리를 재귀로 복사할지, 파일 목록을 코드에 둘지는 [빌더]. 단 `--dry-run` 목록에 파일이 하나씩 보여야 한다(지금과 같다).

## 5. 미결 사항

없음

**확인 필요** (구현을 막지 않음): §2.4 표는 문서·검색 결과이고 이 기계에서 실측하지 않았다. Cursor가 `.claude/skills/`를 실제로 불러오는지, Codex가 AGENTS.md 블록을 따라 skill 파일을 읽는지는 §6에서 확인한다.

## 6. 확인 방법

- `uv run pytest` 통과(§4의 테스트 변경 포함).
- 빈 git 레포에서 `harness init --dry-run`과 `harness init`: skill 파일이 정해진 위치에 생기고, `.harness/`에는 `config.toml`만 생긴다.
- 같은 레포를 Claude Code로 열어 "harness로 X 하자"라고 했을 때 `harness-plan`이 불러와지는지, "harness"를 말하지 않은 일반 요청에는 불러와지지 않는지 본다.
- skill을 쓰지 않는 경로: Codex로 같은 요청을 했을 때 AGENTS.md 블록을 따라 `.claude/skills/harness-plan/SKILL.md`를 읽는지 본다. Codex가 없으면 skill 디렉터리를 일시로 옮겨 숨긴 Claude Code에서 본다.
- Cursor를 쓴다면 `.claude/skills/`의 `harness-*`가 skill 목록에 뜨는지 본다.
