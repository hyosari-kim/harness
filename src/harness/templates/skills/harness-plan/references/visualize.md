# 그림 그리기 (선택)

설계를 사람이 파악하기 어려울 때만 그린다. 상태가 여럿이거나, 데이터가 여러 곳을 거치거나, 모듈 관계가 얽혀 있을 때다. 글로 충분하면 그리지 않는다.

## 위치와 지위

- 그림은 `work/<task>/diagrams/*.md`에 둔다(파일 하나에 그림 하나, 한두 줄 설명 포함).
- **그림은 원본이 아니다.** 원본은 `design.md`다. 계획과 `harness run`은 그림을 읽지 않는다. 그림을 그리다 새 결정이나 빈틈을 발견하면 design.md에 되돌려 적고, 그림이 design.md와 어긋나면 design.md를 따른다.
- design.md에 그림을 직접 넣지 않는다.

## 어떤 그림을 쓰나

| 보여 줄 것 | Mermaid 종류 |
|---|---|
| 상태 머신(결제 상태, 작업 상태 등) | `stateDiagram-v2` |
| 데이터 흐름, 요청 순서(서비스 간 호출) | `sequenceDiagram` |
| 아키텍처, 모듈 의존 | `flowchart LR` 또는 `flowchart TD` |
| 스키마 관계 | `erDiagram` |

## 요령

- 그림 하나는 한 가지만 보여 준다. 노드가 대략 10개를 넘으면 쪼갠다.
- 노드와 상태 이름은 design.md의 동작 명세·경계에서 쓴 이름과 똑같이 쓴다. 가능하면 전이·화살표에 동작 ID(`N1`, `E2`)를 붙여 명세와 연결한다.
- 예외 경로(실패, 타임아웃)를 정상 경로와 구분되게 그린다(점선이나 라벨).
- 코드블록은 `mermaid`로 연다.

예:

````markdown
# 결제 상태

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> paid: N1
    pending --> failed: E2
    paid --> refunded: N3
```
````
