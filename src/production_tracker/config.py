"""Application settings: reads config.toml and builds absolute paths."""

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path

# config.py -> production_tracker -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.toml"
# Names the settings file to read instead of the default one
CONFIG_ENV_VAR = "PRODUCTION_TRACKER_CONFIG"

# The settings that hold a path
PATH_KEYS = ("db_path", "drawings_dir", "assets_dir", "log_file")
# The API server of this machine (see server.py)
DEFAULT_SERVER_URL = "http://127.0.0.1:8000"


def find_config_path(environ: Mapping[str, str], default: Path) -> Path:
    """Return the settings file: the one named by the environment, else `default`."""
    value = environ.get(CONFIG_ENV_VAR, "").strip()
    # An empty variable counts as not set; a relative one starts at the current folder
    return Path(value).resolve() if value else default


def resolve_paths(settings: dict, base: Path) -> dict[str, Path]:
    """Return the configured paths; a relative path starts at `base`."""
    paths: dict[str, Path] = {}
    for key in PATH_KEYS:
        value = settings.get(key)
        # An empty text would resolve to `base` itself, which is never meant
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"config.toml: '{key}' must be a non-empty text")
        # Joining an absolute path to `base` keeps the absolute path unchanged
        paths[key] = base / value.strip()
    return paths


def read_server_url(settings: dict) -> str:
    """Return the address of the API server; a missing setting means this machine."""
    value = settings.get("server_url", DEFAULT_SERVER_URL)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("config.toml: 'server_url' must be a non-empty text")
    return value.strip()


CONFIG_PATH = find_config_path(os.environ, DEFAULT_CONFIG_PATH)

with open(CONFIG_PATH, "rb") as f:
    _settings = tomllib.load(f)

_paths = resolve_paths(_settings, CONFIG_PATH.parent)
DB_PATH: Path = _paths["db_path"]
DRAWINGS_DIR: Path = _paths["drawings_dir"]
LOG_FILE: Path = _paths["log_file"]
ASSETS_DIR: Path = _paths["assets_dir"]
SERVER_URL: str = read_server_url(_settings)
