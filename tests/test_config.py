"""Tests of the config helpers: where the settings file is and how paths resolve."""

import pytest

from production_tracker import config

SETTINGS = {
    "db_path": "production_tracker.db",
    "drawings_dir": "drawings",
    "assets_dir": "assets",
    "log_file": "logs/app.log",
}


# ---------------------------------------------------------------- find_config_path


def test_default_file_is_used_when_the_variable_is_not_set(tmp_path):
    default = tmp_path / "config.toml"

    assert config.find_config_path({}, default) == default


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_variable_counts_as_not_set(tmp_path, value):
    default = tmp_path / "config.toml"

    assert config.find_config_path({config.CONFIG_ENV_VAR: value}, default) == default


def test_variable_names_the_file_to_read(tmp_path):
    chosen = tmp_path / "other" / "my.toml"
    environ = {config.CONFIG_ENV_VAR: str(chosen)}

    assert (
        config.find_config_path(environ, tmp_path / "config.toml") == chosen.resolve()
    )


def test_relative_variable_starts_at_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    environ = {config.CONFIG_ENV_VAR: "my.toml"}

    result = config.find_config_path(environ, tmp_path / "config.toml")

    assert result == (tmp_path / "my.toml").resolve()


def test_other_variables_are_ignored(tmp_path):
    default = tmp_path / "config.toml"

    assert config.find_config_path({"PATH": "/usr/bin"}, default) == default


# ---------------------------------------------------------------- resolve_paths


def test_relative_paths_start_at_the_base_folder(tmp_path):
    paths = config.resolve_paths(SETTINGS, tmp_path)

    assert paths["db_path"] == tmp_path / "production_tracker.db"
    assert paths["log_file"] == tmp_path / "logs" / "app.log"


def test_absolute_path_is_kept_and_the_others_still_start_at_the_base(tmp_path):
    elsewhere = tmp_path / "elsewhere" / "drawings"
    settings = {**SETTINGS, "drawings_dir": str(elsewhere)}

    paths = config.resolve_paths(settings, tmp_path / "base")

    assert paths["drawings_dir"] == elsewhere
    assert paths["db_path"] == tmp_path / "base" / "production_tracker.db"


def test_value_is_stripped_before_use(tmp_path):
    settings = {**SETTINGS, "drawings_dir": "  drawings "}

    assert config.resolve_paths(settings, tmp_path)["drawings_dir"] == (
        tmp_path / "drawings"
    )


@pytest.mark.parametrize("key", config.PATH_KEYS)
def test_missing_key_is_rejected(tmp_path, key):
    settings = {k: v for k, v in SETTINGS.items() if k != key}

    with pytest.raises(ValueError, match=key):
        config.resolve_paths(settings, tmp_path)


@pytest.mark.parametrize("value", ["", "   ", None, 5])
def test_empty_or_non_text_value_is_rejected(tmp_path, value):
    settings = {**SETTINGS, "drawings_dir": value}

    with pytest.raises(ValueError, match="drawings_dir"):
        config.resolve_paths(settings, tmp_path)


# ---------------------------------------------------------------- read_server_url


def test_missing_server_url_means_this_machine():
    assert config.read_server_url({}) == config.DEFAULT_SERVER_URL


def test_server_url_is_stripped():
    settings = {"server_url": " http://127.0.0.1:9000 "}

    assert config.read_server_url(settings) == "http://127.0.0.1:9000"


@pytest.mark.parametrize("value", ["", "   ", None, 5])
def test_empty_or_non_text_server_url_is_rejected(value):
    with pytest.raises(ValueError, match="server_url"):
        config.read_server_url({"server_url": value})
