---
name: harness-setup
description: harness init을 실행한 직후, 사용자가 "harness 셋팅을 진행하세요"처럼 harness 셋팅을 요청할 때 쓴다. .harness/config.toml의 체크 명령·보호 경로·에이전트 명령, docs/ 메모리, AGENTS.md 라우팅, CI를 이 코드베이스에 맞게 채운다.
---

# Harness 셋팅

`harness init`이 파일 뼈대를 만들었다. 이 문서는 그 뼈대를 이 코드베이스에 맞게 채우는 **셋팅 세션**의 지시다. 에이전트와 사람이 함께 진행한다. 판단이 갈리는 곳은 혼자 정하지 말고 사람에게 묻는다.

채울 곳은 `.harness/config.toml`(체크 명령, 단계, 테스트 패턴, 보호 경로, 에이전트 명령), `docs/`(코드베이스 메모리), AGENTS.md(라우팅), `.github/workflows/harness.yml`(CI)이다.

## 1. 기존 코드베이스

### 1-1. 체크 명령 채우기

- 기술 스택을 확인하고 `config.toml`을 채운다.
  - `[checks]`: 이름 = 명령 (예: `lint`, `typecheck`, `unit`, `integration`, `e2e`, `secrets`)
  - `[stages]`: `step`은 step마다 돌릴 체크 이름 목록, `final`은 마지막(그리고 CI)에 돌릴 체크 이름 목록
  - `[tests] patterns`: 테스트 파일 glob (예: `**/*.test.ts`, `tests/**`, `**/test_*.py`). `harness run`은 이 패턴에 맞는 **이미 있는 파일의 수정·삭제를 변조로 판정**한다. 새 테스트 파일 추가는 허용된다.
- **없는 체크는 빼고** 사람에게 알린다(예: "이 레포에는 typecheck가 없어 뺐습니다").
- **`step` 단계의 단위 테스트 명령은 통합 테스트를 포함하지 않게 한다.** 통합 테스트는 구현 전에 사람이 커밋해 두는 것이라 step 중에는 실패하는 것이 정상이다. 통합 테스트는 `final`에만 둔다. 단위 테스트와 통합 테스트가 같은 러너·같은 디렉터리에 섞여 있으면 경로나 이름 규칙으로 갈라서 명령을 둘로 나눈다.
- **이미 실패하는 체크가 있으면** 먼저 지금 상태에서 각 체크를 돌려 본다. 실패하는 것이 있으면 다음 중 하나를 **사람과 정한다**: 고친다 / 그 단계에서 뺀다 / 범위를 좁힌 명령으로 바꾼다. 방치하면 모든 step이 이 실패 때문에 멈춘다(기준선 장치는 없다).

### 1-2. 보호 경로

- `[guarded] paths`에는 기본으로 `tests/guarded/**`, `.harness/**`, `.claude/skills/harness-*/**`(harness 지시 문서)가 들어 있다. 여기에 **테스트 러너 설정 파일**을 추가한다: `**/vitest.config.*`, `**/vitest.integration.*`, `**/playwright.config.*`, `**/jest.config.*`, `**/pytest.ini`, `**/conftest.py`, `**/tox.ini`, `pyproject.toml`의 테스트 설정이 있다면 그 파일 등. 이유: 테스트 파일은 그대로 두고 러너 설정만 바꿔 테스트를 빼는 우회를 막는다. **러너 설정 이름 앞에는 반드시 `**/`를 붙인다.** 이 glob은 경로 전체와 맞춰 보므로 `**/` 없이 쓴 이름(예: conftest.py)은 레포 루트의 파일에만 맞는다. `**/` 없이 두면 무인 세션이 `tests/integration/conftest.py`를 새로 만들어(새 파일은 허용) 통합 테스트를 빼 버릴 수 있다.
- `package.json`처럼 의존성 추가 때문에 무인 세션이 고쳐야 하는 파일은 넣지 않는다. 이 틈은 PR에서 사람이 확인한다.
- **ignore 규칙 변경**도 변조로 취급된다: 어느 위치든 `.gitignore`의 추가·수정·삭제, `.git/info/exclude` 내용 변경, `core.excludesFile` 설정 변경. 무시된 파일 자체(`__pycache__/`, `.env.local` 등)는 검사하지도 지우지도 않는다. 무인 세션이 `.gitignore`를 고쳐야 하는 작업이면 그 변경은 사람이 미리 커밋해 둔다.

### 1-3. 지원하지 않는 구성

- **sparse checkout으로 테스트 경로나 보호 경로를 제외한 작업 트리는 v2.0에서 지원하지 않는다.** 제외된 파일이 "삭제됨"으로 읽혀 변조로 판정된다. 전체 체크아웃에서 쓴다.

### 1-4. 에이전트 명령

`[agent] command`에 무인 실행 명령을 쓴다. 반드시 `{prompt_file}`을 포함해야 한다(없으면 `harness run`이 거부한다). 하네스는 프롬프트를 파일로 쓰고 이 자리에 파일 경로를 넣어 실행한 뒤 종료 코드와 출력만 본다.

| 에이전트 | 무인 실행 명령 | 프롬프트 전달 | 파일 수정 허용 | AGENTS.md 자동 로드 |
|---|---|---|---|---|
| Claude Code | `claude -p --permission-mode acceptEdits --allowedTools "Bash(pnpm test:*)" "Bash(pnpm lint:*)" < {prompt_file}` (Bash 패턴은 `[checks]`에 쓴 명령에 맞춘다) | stdin (`-p`/`--print`: 출력하고 종료). 로컬 `claude --help`로 `-p`, `--permission-mode`(choices: acceptEdits, auto, bypassPermissions, manual ...) 확인함(2.1.312) | `--permission-mode acceptEdits` | 아니오. CLAUDE.md만 읽는다. harness는 CLAUDE.md를 `@AGENTS.md`로 연결한다(불러오기 동작은 확인 필요: 이 기계에서 실측하지 않음) |
| Codex | `codex exec --sandbox workspace-write - < {prompt_file}` | stdin (`-` 또는 인자 생략 시 stdin을 읽음, 공식 문서) | `--sandbox workspace-write`(기본은 read-only). `--full-auto`는 더 이상 지원되지 않음 | 확인 필요 (문서 페이지에서 확인하지 못함) |
| Cursor CLI | `agent -p --force "$(cat {prompt_file})"` | 인자 (공식 문서에 stdin 언급 없음) | print 모드에서 워크스페이스 파일 쓰기 가능, 모든 동작 무승인은 `--force`/`--yolo` | 확인 필요 (CLI 동작 문서에서 확인하지 못함. 규칙 문서는 AGENTS.md 지원을 명시) |

- **Claude Code는 `acceptEdits`만으로는 부족하다.** 이 모드는 파일 수정만 허용하고, `-p`에서는 Bash 명령이 미리 허용되지 않아 세션이 단위 테스트를 돌리지 못할 수 있다. `--allowedTools`(로컬 `claude --help` 확인: 쉼표 또는 공백으로 구분, 예 `"Bash(git *) Edit"`)로 `[checks]`의 test/lint/typecheck 명령을 명시적으로 허용한다. 패턴 문법(`Bash(pnpm test:*)` 형태가 맞는지)은 `claude --help`로 확인되지 않으므로 **확인 필요**다. 허용 범위는 `[checks]` 명령까지만 둔다.
- **첫 작업 전에 시험한다**: 최종 명령으로 작은 무인 프롬프트(예: "테스트 명령을 실행하고 결과를 한 줄로 보고하라")를 한 번 돌려 테스트 명령이 실제로 실행되는지 확인한다. 막히면 허용 목록을 고친다.
- 출처: Claude Code는 이 기계의 `claude --help`. Codex는 OpenAI Codex 비대화형 모드 문서(`codex exec`). Cursor는 cursor.com/docs/cli/headless 와 cursor.com/docs/context/rules.
- **"확인 필요" 항목과 Codex·Cursor 명령은 이 기계에 해당 에이전트가 없어 실행해 보지 못한 것이다.** 쓰기 전에 사람이 해당 CLI에서 `--help`로 플래그를 확인하고, 작은 프롬프트로 파일 수정이 실제로 되는지 시험한다. 에이전트가 AGENTS.md를 읽지 않는 것으로 확인되면 프롬프트에 의존하지 말고 `.harness` 안내 블록의 내용을 해당 에이전트의 규칙 파일에서 AGENTS.md를 가리키게 한다.
- 무인 세션이 커밋하거나 브랜치를 바꾸지 않도록 하는 것은 하네스가 검사한다. 그래도 권한 플래그는 파일 수정 허용까지만 준다. 전체 우회(`--dangerously-skip-permissions`, `--yolo`, `danger-full-access`)는 격리된 환경이 아니면 쓰지 않는다.

### 1-5. 메모리와 라우팅

- 코드베이스를 탐색해 `docs/`에 아키텍처, 모듈 지도, 주요 결정을 쓴다. **기존 문서는 살린다**(덮어쓰지 않고 연결한다).
- AGENTS.md에 라우팅을 쓴다: "어떤 일을 하려면 어떤 문서·디렉터리를 읽는가". harness 블록(`<!-- harness:start -->` ~ `<!-- harness:end -->`) 안은 건드리지 않는다. 라우팅은 블록 밖에 쓴다. 매 작업의 리서치(워크플로우 1단계)가 이 라우팅에 의존하므로 구체적으로 쓴다.

### 1-6. CI

- `.github/workflows/harness.yml`은 PR마다 `harness check final`을 돈다. **의존성 설치 단계를 넣는다**: 파일의 주석 "셋팅 세션: 이 아래에 의존성 설치 단계를 넣는다" 아래에 언어 런타임 설정과 패키지 설치(`actions/setup-node` + `pnpm install`, `uv sync` 등), 통합·E2E 테스트에 필요한 서비스를 추가한다. 이 단계가 없으면 CI에서 `final`이 항상 실패한다.
- `init`이 이미 있는 `harness.yml`을 건너뛰었다면 기존 CI 파일에 같은 내용을 사람과 정해 합친다.
- (선택, 팀으로 쓸 때) CODEOWNERS로 `tests/guarded/`와 `.harness/`에 리뷰어를 거는 방법을 안내한다. 예: `/tests/guarded/ @team-leads`. 기본 설치는 아니다.

### 1-7. 마지막 확인

- `harness check step`을 실행해 통과하는지 확인한다.
- `harness check final`을 실행해 **실제로 도는지** 확인한다. `harness check`는 **0이 아닌 종료 코드를 모두 실패로 본다.** 그런데 pytest(종료 코드 5)나 vitest는 테스트가 하나도 없으면 0이 아닌 코드로 끝나므로, 아직 통합·보호 테스트가 없으면 `check final`과 CI가 실패한다. **각 체크 명령은 테스트가 아직 없을 때도 0으로 끝나야 한다**: 예) `vitest run --passWithNoTests`, pytest는 `pytest tests/integration || [ $? -eq 5 ]`(종료 코드 5만 통과시킨다). 두 단계(`step`, `final`)가 모두 종료 코드 0으로 끝나는 것을 **셋팅 세션이 직접 확인**하고, 명령을 찾지 못하거나 설정 오류로 죽는 것은 고친다.
- 한 번 더 점검한다: `[agent] command`에 `{prompt_file}`이 있는가, `[checks]`에 쓴 모든 체크가 `[stages]`에서 참조되는가.
- 변경(`.harness/`, `docs/`, AGENTS.md, CI)을 커밋한다. 이후 `harness run`은 클린 트리와 `harness/<task>` 브랜치를 요구한다.
- `work/*/state.json`, `work/*/state.json.*`(상태 파일 임시본), `work/*/runs/`가 `.gitignore`에 있어야 `harness run`이 시작된다(`init`이 추가했다).

## 2. 빈 레포

- 사람과 **기술 스택을 정하고 ADR로 남긴다**(`docs/adr/` 또는 `docs/ADR.md`).
- **테스트 하나가 실제로 도는 최소 뼈대**(패키지 설정, 테스트 러너, lint)를 이 셋팅 세션 안에서 만든다. 이유: `harness run`은 `check step`으로만 완료를 판정하므로, 첫 작업 전에 체크 명령이 동작해야 한다.
- 그 뒤 위 1-1부터 같은 순서로 채운다. 메모리(`docs/`)는 ADR과 뼈대의 구조를 설명하는 것으로 시작한다.

## 3. 셋팅 뒤

보호 테스트의 실제 내용(E2E, 테넌시, 키 유출, 권한)은 이 세션에서 쓰지 않는다. **셋팅 뒤 첫 harness 작업으로** 쓰는 것을 사람에게 권한다(`tests/guarded/`에 둔다).
