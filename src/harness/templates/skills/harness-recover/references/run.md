# `harness run`이 하는 일

알아 두면 사람의 질문에 답할 수 있다.

- step마다 무인 세션 하나가 단위 테스트와 코드를 쓰고 `work/<task>/reports/step{N}.json`을 남긴다. 에이전트는 커밋하거나 브랜치를 바꾸지 않는다.
- 하네스가 보호 경로(`guarded.paths`)와 기존 테스트 파일의 변조, `work/<task>/` 아래 자기 report 외의 변경을 검사하고, `check step`을 돌리고, 통과하면 `feat(<task>): step N — <제목>` 커밋 하나를 만든다. 실패하면 `max_retries`까지 재시도한다. 시도 사이에 작업 트리는 그대로 두고 **위반한 파일만** step 시작 상태로 되돌린다(다음 시도는 이전 시도의 변경 위에서 이어 간다). 재시도를 다 써서 멈추면 그 step의 변경은 `work/<task>/runs/step{N}-stopped.patch`에 저장하고 작업 트리를 step 시작 상태로 되돌린다.
- 모든 step이 끝나면 `check final`(통합 테스트 포함)을 돌린다. 통과하면 `work/<task>/reports/`의 변경만 `chore(<task>): reports` 커밋으로 남기고(바뀐 것이 없으면 커밋하지 않는다) "PR을 올리세요"라고 안내한다. `check final`이 남긴 다른 파일은 커밋하지 않고 목록만 알려 준다. **PR은 사람이 올린다.**
- `harness run <task> --from N`은 N 이후(N 포함)의 step마다 하네스가 만든 step 커밋을 revert하고 step N부터 다시 돌린다.
