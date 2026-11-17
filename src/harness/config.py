import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import SCHEMA, __version__

CONFIG_PATH = ".harness/config.toml"
DEFAULT_MAX_RETRIES = 3
DEFAULT_SESSION_TIMEOUT = 1800


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    harness_version: str
    checks: dict[str, str]
    stages: dict[str, list[str]]
    test_patterns: list[str]
    guarded_paths: list[str]
    agent_command: str
    max_retries: int
    session_timeout: int


def _table(data: dict, key: str) -> dict:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"설정 오류: [{key}] 테이블이 필요합니다")
    return value


def _str_list(value: object, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"설정 오류: {where}은(는) 문자열 목록이어야 합니다")
    return value


def _int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"설정 오류: {where}은(는) 정수여야 합니다")
    return value


def _globs(value: object, where: str) -> list[str]:
    # "dir/"는 "dir/**"로 읽는다(디렉터리 아래 전부).
    return [p + "**" if p.endswith("/") else p for p in _str_list(value, where)]


def load_config(root: Path) -> Config:
    path = root / CONFIG_PATH
    if not path.is_file():
        raise ConfigError(f"{CONFIG_PATH} 파일이 없습니다. 먼저 `harness init`을 실행하세요")
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"{CONFIG_PATH}을(를) 읽을 수 없습니다: {e}") from e
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{CONFIG_PATH} 파싱 실패: {e}") from e

    schema = data.get("schema")
    if schema != SCHEMA:
        raise ConfigError(
            f"설정 schema가 맞지 않습니다 (파일: {schema}, 필요: {SCHEMA}). "
            "harness를 업그레이드하거나 설정을 수정하세요"
        )
    version = data.get("harness_version")
    if not isinstance(version, str):
        raise ConfigError("설정 오류: harness_version은 문자열이어야 합니다")

    checks = _table(data, "checks")
    if not all(isinstance(v, str) for v in checks.values()):
        raise ConfigError("설정 오류: [checks] 값은 모두 문자열 명령이어야 합니다")

    stages_raw = _table(data, "stages")
    stages: dict[str, list[str]] = {}
    for name in ("step", "final"):
        if name not in stages_raw:
            raise ConfigError(f"설정 오류: [stages]에 {name} 키가 필요합니다")
        stages[name] = _str_list(stages_raw[name], f"[stages].{name}")
        for check in stages[name]:
            if check not in checks:
                raise ConfigError(
                    f"설정 오류: [stages].{name}이(가) 정의되지 않은 check를 참조합니다: {check}"
                )

    agent = _table(data, "agent")
    command = agent.get("command")
    if not isinstance(command, str):
        raise ConfigError("설정 오류: [agent].command는 문자열이어야 합니다")

    run = data.get("run", {})
    if not isinstance(run, dict):
        raise ConfigError("설정 오류: [run]은 테이블이어야 합니다")

    return Config(
        harness_version=version,
        checks=dict(checks),
        stages=stages,
        test_patterns=_globs(_table(data, "tests").get("patterns"), "[tests].patterns"),
        guarded_paths=_globs(_table(data, "guarded").get("paths"), "[guarded].paths"),
        agent_command=command,
        max_retries=_int(run.get("max_retries", DEFAULT_MAX_RETRIES), "[run].max_retries"),
        session_timeout=_int(
            run.get("session_timeout", DEFAULT_SESSION_TIMEOUT), "[run].session_timeout"
        ),
    )


def version_warning(cfg: Config) -> str | None:
    if cfg.harness_version == __version__:
        return None
    return (
        f"경고: 설정의 harness_version({cfg.harness_version})이 "
        f"설치된 버전({__version__})과 다릅니다"
    )
