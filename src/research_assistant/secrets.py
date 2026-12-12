"""The only module that loads or stores credentials."""

import os
from pathlib import Path

import keyring
from keyring.errors import KeyringError
from pydantic import SecretStr

SERVICE = "research-assistant"
NAMES = ("zotero_api_key", "mistral_api_key", "smtp_password")


class SecretError(Exception):
    pass


def load(name: str) -> SecretStr:
    """Read a secret from systemd credentials if present, else the OS keychain."""
    _check_name(name)
    directory = os.environ.get("CREDENTIALS_DIRECTORY")
    value = None
    if directory and (path := Path(directory) / name).is_file():
        value = path.read_text().strip()
    else:
        try:
            value = keyring.get_password(SERVICE, name)
        except KeyringError as error:
            raise SecretError(f"Cannot read the keychain: {type(error).__name__}") from error
    if not value:
        raise SecretError(f"Secret '{name}' is not set. Run: ra secrets set {name}")
    return SecretStr(value)


def store(name: str, value: str) -> None:
    _check_name(name)
    value = value.strip()
    if not value:
        raise SecretError("Empty value, nothing stored.")
    try:
        keyring.set_password(SERVICE, name, value)
    except KeyringError as error:
        raise SecretError(f"Cannot write to the keychain: {type(error).__name__}") from error


def _check_name(name: str) -> None:
    if name not in NAMES:
        raise SecretError(f"Unknown secret '{name}'. Expected one of: {', '.join(NAMES)}")
