import pytest

from harness.cli import main
from harness.config import ConfigError, load_config, version_warning

VALID = '''
harness_version = "2.0.0"
schema = 1
[checks]
unit = "true"
[stages]
step = ["unit"]
final = []
[tests]
patterns = ["tests/**"]
[guarded]
paths = ["tests/guarded/**"]
[agent]
command = "agent < {prompt_file}"
'''


def write(root, text):
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness/config.toml").write_text(text)


def test_load_valid_uses_run_defaults(tmp_path):
    write(tmp_path, VALID)
    cfg = load_config(tmp_path)
    assert cfg.stages == {"step": ["unit"], "final": []}
    assert cfg.max_retries == 3 and cfg.session_timeout == 1800


def test_missing_file_mentions_init(tmp_path):
    with pytest.raises(ConfigError, match="harness init"):
        load_config(tmp_path)


def test_schema_mismatch_refuses(tmp_path):
    write(tmp_path, VALID.replace("schema = 1", "schema = 2"))
    with pytest.raises(ConfigError, match="schema"):
        load_config(tmp_path)


def test_stage_referencing_unknown_check_refuses(tmp_path):
    write(tmp_path, VALID.replace('step = ["unit"]', 'step = ["lint"]'))
    with pytest.raises(ConfigError, match="lint"):
        load_config(tmp_path)


def test_missing_stage_key_refuses(tmp_path):
    write(tmp_path, VALID.replace("final = []\n", ""))
    with pytest.raises(ConfigError, match="final"):
        load_config(tmp_path)


def test_wrong_field_type_refuses(tmp_path):
    write(tmp_path, VALID.replace('unit = "true"', "unit = 1"))
    with pytest.raises(ConfigError, match="checks"):
        load_config(tmp_path)


def test_run_table_overrides_defaults(tmp_path):
    write(tmp_path, VALID + "[run]\nmax_retries = 5\nsession_timeout = 60\n")
    cfg = load_config(tmp_path)
    assert cfg.max_retries == 5 and cfg.session_timeout == 60


def test_version_mismatch_only_warns(tmp_path):
    write(tmp_path, VALID.replace('"2.0.0"', '"2.1.0"'))
    cfg = load_config(tmp_path)
    assert "2.1.0" in version_warning(cfg)


def test_version_match_no_warning(tmp_path):
    write(tmp_path, VALID)
    assert version_warning(load_config(tmp_path)) is None


def test_cli_version(capsys):
    assert main(["--version"]) == 0
    assert "2.0.0" in capsys.readouterr().out


def test_invalid_utf8_refuses(tmp_path):
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness/config.toml").write_bytes(b'harness_version = "\xff\xfe"\n')
    with pytest.raises(ConfigError, match="읽"):
        load_config(tmp_path)


def test_unreadable_file_refuses(tmp_path):
    write(tmp_path, VALID)
    (tmp_path / ".harness/config.toml").chmod(0)
    try:
        with pytest.raises(ConfigError, match="읽"):
            load_config(tmp_path)
    finally:
        (tmp_path / ".harness/config.toml").chmod(0o644)


def test_trailing_slash_patterns_are_normalised(tmp_path):
    write(tmp_path, VALID.replace('patterns = ["tests/**"]', 'patterns = ["tests/", "e2e/**"]')
          .replace('paths = ["tests/guarded/**"]', 'paths = ["tests/guarded/", ".harness/**"]'))
    cfg = load_config(tmp_path)
    assert cfg.test_patterns == ["tests/**", "e2e/**"]
    assert cfg.guarded_paths == ["tests/guarded/**", ".harness/**"]
