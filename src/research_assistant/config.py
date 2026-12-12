"""Non-secret settings, read from a TOML file."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ConfigError(Exception):
    pass


class ZoteroConfig(BaseModel):
    # Unknown keys are rejected, so a secret pasted here is noticed.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    library_id: int = Field(gt=0)


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    zotero: ZoteroConfig


def load_config(path: Path) -> Config:
    try:
        data = tomllib.loads(path.read_text())
        return Config.model_validate(data)
    except FileNotFoundError as error:
        raise ConfigError(f"{path} not found. Copy config.example.toml to {path}.") from error
    except (tomllib.TOMLDecodeError, ValidationError) as error:
        raise ConfigError(f"Invalid {path}: {error}") from error
