import pytest

from harness.paths import match_any


@pytest.mark.parametrize("path,patterns,expected", [
    ("a.test.ts", ["**/*.test.ts"], True),          # ** 는 0단위도 맞음
    ("src/x/a.test.ts", ["**/*.test.ts"], True),
    ("src/a.ts", ["**/*.test.ts"], False),
    ("tests/guarded/e2e/x.spec.ts", ["tests/guarded/**"], True),
    ("tests/guardedx/a", ["tests/guarded/**"], False),
    (".harness/config.toml", [".harness/**"], True),
    ("src/tests/a.py", ["tests/**"], False),          # 루트 기준
    ("vitest.config.ts", ["vitest.config.*"], True),
    ("a/vitest.config.ts", ["vitest.config.*"], False),
    ("x", [], False),
])
def test_match_any(path, patterns, expected):
    assert match_any(path, patterns) is expected


@pytest.mark.parametrize("path,patterns,expected", [
    ("a.ts", ["?.ts"], True),
    ("ab.ts", ["?.ts"], False),
    ("a/.ts", ["a?.ts"], False),          # ? 는 / 를 넘지 않음
    ("anything/at/all", ["**"], True),
    ("x", ["**"], True),
    ("a/b", ["a/**/b"], True),
    ("a/x/y/b", ["a/**/b"], True),
    ("a/x/c", ["a/**/b"], False),
    ("a.b", ["a.b"], True),
    ("axb", ["a.b"], False),              # . 는 리터럴
    ("a+b", ["a+b"], True),
    ("aab", ["a+b"], False),              # + 는 리터럴
    ("a[1]", ["a[1]"], True),
    ("a1", ["a[1]"], False),              # [ 는 리터럴
    ("tests/guarded/a\nb", ["tests/guarded/**"], True),   # 개행 포함 이름
    ("a\nb.test.ts", ["**/*.test.ts"], True),
])
def test_match_any_edge_cases(path, patterns, expected):
    assert match_any(path, patterns) is expected
