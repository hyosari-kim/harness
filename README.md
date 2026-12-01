# harness

어떤 코드베이스에든 에이전트 중립 코딩 워크플로우를 셋팅하는 CLI. Python 3.11+, 표준 라이브러리만 사용한다.

핵심 원칙: **지시와 강제의 분리.** 리서치·설계·계획 같은 판단은 모든 에이전트가 읽는 문서(AGENTS.md → `.claude/skills/harness-*`)로 지시하고, step 완료 판정·테스트 변조 차단·미결 사항 확인은 에이전트 바깥의 `harness`가 강제한다. step이 끝났는지는 에이전트가 아니라 하네스가 체크를 돌려 판정한다.

## 설치

```bash
uv tool install git+https://github.com/hyosari-kim/harness
harness --version
```

## 명령

```bash
harness init [--dry-run]        # 셋팅 파일 생성. --dry-run은 목록만 출력
harness run <task> [--from N]   # 무인 실행. 다시 실행하면 멈춘 곳부터. --from N은 step N부터 다시
harness check <step|final>      # config.toml의 단계별 체크 실행
```

## 셋팅 순서

1. 코드베이스 루트에서 `harness init` (`.harness/`가 이미 있으면 거부)
2. 에이전트에게 "harness 셋팅을 진행하세요" — 에이전트가 `harness-setup` skill(`.claude/skills/harness-setup/SKILL.md`)을 따라 `config.toml`, `docs/`, AGENTS.md 라우팅, CI를 채운다
3. 셋팅 결과를 커밋

`harness init`이 만드는 것: `.harness/config.toml`, `.claude/skills/`의 skill 네 개(`harness-setup`, `harness-plan`, `harness-recover`, `harness-retro`), AGENTS.md의 harness 블록, CLAUDE.md(`@AGENTS.md`), `.github/workflows/harness.yml`(없을 때만), `tests/guarded/`, `.gitignore` 항목. 기존 파일은 덮어쓰지 않는다. 같은 이름의 skill이 이미 있으면 거부한다.

## 한 작업의 흐름

1. **대화**: 에이전트에게 "harness로 X 하자". 에이전트가 `harness/<task>` 브랜치를 만들고 리서치 → 설계(`work/<task>/design.md`) → 구현 계획(`steps/step{N}.md`) → 통합 테스트(사람이 보고 커밋) → 다른 모델 검토를 거친다. 사람과 주고받아 확정하고 모두 커밋한다.
2. **실행**: 사람이 터미널에서 `harness run <task>`. step마다 무인 세션이 단위 테스트와 코드를 쓰고, 하네스가 변조 검사와 `check step`으로 판정해 step당 커밋 하나를 만든다. 끝에 `check final`.
3. **멈췄을 때**: 대화로 돌아와 이유(`blocked`, `plan_invalid`, `failed`, `final_failed`)별로 대처하고 `harness run <task>`(필요하면 `--from N`)로 재실행. 멈춘 step의 변경은 `work/<task>/runs/step{N}-stopped.patch`에 저장된다.
4. **개선 제안**: 실행 뒤 에이전트가 메모리·보호 테스트·계획 체크리스트 개선을 짧게 제안하고, 사람이 고른 것만 별도 커밋으로 반영한다.
5. **PR**: 사람이 올린다. CI가 `harness check final`을 돈다.

`harness run`이 거부하는 경우: design.md `## 미결 사항`에 항목이 있음, step 파일 없음, 커밋 안 된 변경, 현재 브랜치가 `harness/<task>`가 아님, `work/<task>/state.json`·`state.json.*`·`runs/`가 gitignore 안 됨, 에이전트 명령에 `{prompt_file}` 없음, 모르는 `--from` step.

## skill 사용법

`harness init`은 워크플로우 지시를 `.claude/skills/`에 skill 네 개로 둔다. 단계마다 필요한 지시만 불러오도록 나눴다.

| skill | 언제 | 이렇게 말한다 |
|---|---|---|
| `harness-setup` | `init` 직후 한 번 | "harness 셋팅을 진행하세요" |
| `harness-plan` | 새 작업 시작 (흐름 1) | "harness로 결제 환불 하자" |
| `harness-recover` | `harness run`이 멈췄을 때 (흐름 3) | "harness run이 plan_invalid로 멈췄어" |
| `harness-retro` | `harness run`이 끝난 뒤 (흐름 4) | "harness run 끝났어, 개선 제안해 줘" |

- **"harness"를 꼭 말한다.** skill은 harness를 명시한 요청에만 맞도록 설명돼 있어서, 일반 작업 요청에는 불러와지지 않는다.
- **Claude Code**: 위처럼 말하면 skill이 불러와진다. `/harness-plan`처럼 이름으로 직접 부를 수도 있다.
- **skill을 읽지 않는 에이전트**(예: Codex는 `.agents/skills/`를 읽는다): AGENTS.md의 harness 블록이 같은 파일 경로를 가리키므로, 위처럼 말하면 그 파일을 일반 문서로 읽고 따른다. 따로 설정할 것은 없다.
- **무인 step 세션**(`harness run`)은 이 skill을 쓰지 않는다. 하네스가 역할 프롬프트를 직접 넣는다.
- **고쳐 쓰기**: skill은 레포에 커밋되는 파일이라 레포에 맞게 고칠 수 있다. `harness-retro`가 제안하는 "계획 체크리스트" 개선도 `harness-plan`을 고친다. 보호 경로(`.claude/skills/harness-*/**`)라서 `harness run`의 무인 세션은 고치지 못하고, 대화에서 사람이 고른 변경만 들어간다.
- 이 방식 이전에 셋팅한 레포는 `.harness/workflow.md`를 그대로 쓴다. 옮기는 기능은 없다(업그레이드는 범위 밖).

## 제한 (v2.0)

- sparse checkout으로 테스트 경로나 보호 경로(`guarded.paths`)를 제외한 작업 트리는 지원하지 않는다. 제외된 파일이 삭제된 것으로 읽혀 변조로 판정된다.
- 재셋팅·업그레이드(`init`을 다시 실행), step 병렬 실행은 범위 밖이다.

## 설계 문서

`docs/design.md`, skill 전환: `docs/skills-design.md`
