import pytest

from research_assistant import secrets
from research_assistant.config import ConfigError, load_config


def test_systemd_credential_is_read_and_masked(tmp_path, monkeypatch):
    (tmp_path / "zotero_api_key").write_text("s3cret\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    value = secrets.load("zotero_api_key")
    assert value.get_secret_value() == "s3cret"
    assert "s3cret" not in f"{value} {value!r}"


def test_unknown_secret_name_is_rejected():
    with pytest.raises(secrets.SecretError):
        secrets.load("other")


def test_secret_in_config_is_rejected_without_echoing_it(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[zotero]\nlibrary_id = 1\napi_key = "s3cret"\n')
    with pytest.raises(ConfigError) as caught:
        load_config(path)
    assert "s3cret" not in str(caught.value)
