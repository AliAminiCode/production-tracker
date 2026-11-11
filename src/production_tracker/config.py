"""Application settings: reads config.toml and builds absolute paths."""

import tomllib
from pathlib import Path

# config.py -> production_tracker -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]

with open(PROJECT_ROOT / "config.toml", "rb") as f:
    _settings = tomllib.load(f)

DB_PATH: Path = PROJECT_ROOT / _settings["db_path"]
DRAWINGS_DIR: Path = PROJECT_ROOT / _settings["drawings_dir"]
LOG_FILE: Path = PROJECT_ROOT / _settings["log_file"]
ASSETS_DIR: Path = PROJECT_ROOT / _settings["assets_dir"]
