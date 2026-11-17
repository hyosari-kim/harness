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
