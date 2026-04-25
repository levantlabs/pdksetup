from pathlib import Path
import pytest
from pdksetup.config import Config


def test_default_pdk_root():
    config = Config.load()
    assert config.pdk_root == Path.home() / ".pdk"


def test_default_volare_root():
    config = Config.load()
    assert config.volare_root == Path.home() / ".volare"


def test_env_var_overrides_default(monkeypatch):
    monkeypatch.setenv("PDK_ROOT", "/tmp/test_pdks")
    config = Config.load()
    assert config.pdk_root == Path("/tmp/test_pdks")


def test_flag_overrides_env_var(monkeypatch):
    monkeypatch.setenv("PDK_ROOT", "/tmp/from_env")
    config = Config.load(pdk_root_flag="/tmp/from_flag")
    assert config.pdk_root == Path("/tmp/from_flag")


def test_config_file_overrides_default(tmp_path, monkeypatch):
    config_file = tmp_path / "config.toml"
    config_file.write_text('[pdksetup]\npdk_root = "/tmp/from_file"\n')
    monkeypatch.setattr("pdksetup.config.CONFIG_PATH", config_file)
    config = Config.load()
    assert config.pdk_root == Path("/tmp/from_file")


def test_flag_overrides_config_file(tmp_path, monkeypatch):
    config_file = tmp_path / "config.toml"
    config_file.write_text('[pdksetup]\npdk_root = "/tmp/from_file"\n')
    monkeypatch.setattr("pdksetup.config.CONFIG_PATH", config_file)
    config = Config.load(pdk_root_flag="/tmp/from_flag")
    assert config.pdk_root == Path("/tmp/from_flag")


def test_config_set_writes_file(tmp_path, monkeypatch):
    config_file = tmp_path / "config.toml"
    monkeypatch.setattr("pdksetup.config.CONFIG_PATH", config_file)
    Config.set("pdk_root", "/tmp/new_root")
    assert config_file.exists()
    config = Config.load()
    assert config.pdk_root == Path("/tmp/new_root")


def test_tilde_in_config_file_is_expanded(tmp_path, monkeypatch):
    """`pdk_root = "~/pdk"` in config.toml must expand to the user's home."""
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.delenv("VOLARE_ROOT", raising=False)
    cfg_file = tmp_path / "cfg.toml"
    cfg_file.write_text('[pdksetup]\npdk_root = "~/pdk_test"\n')

    config = Config.load(config_path=cfg_file)
    assert config.pdk_root == Path.home() / "pdk_test"
    # No literal ~ anywhere in the resolved path
    assert "~" not in str(config.pdk_root)


def test_tilde_in_env_var_is_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("PDK_ROOT", "~/env_pdk")
    monkeypatch.delenv("VOLARE_ROOT", raising=False)
    config = Config.load(config_path=tmp_path / "nonexistent.toml")
    assert config.pdk_root == Path.home() / "env_pdk"


def test_envvar_in_path_is_expanded(tmp_path, monkeypatch):
    """$HOME-style variables should expand from config file values too."""
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.delenv("VOLARE_ROOT", raising=False)
    monkeypatch.setenv("MY_PDK_BASE", str(tmp_path))
    cfg_file = tmp_path / "cfg.toml"
    cfg_file.write_text('[pdksetup]\npdk_root = "$MY_PDK_BASE/area"\n')

    config = Config.load(config_path=cfg_file)
    assert config.pdk_root == tmp_path / "area"


def test_relative_path_from_flag_resolved_against_cwd(tmp_path, monkeypatch):
    """--pdk-root ./subdir must resolve to CWD/subdir, not stay relative."""
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    config = Config.load(pdk_root_flag="./pdks", config_path=tmp_path / "nope.toml")
    assert config.pdk_root == tmp_path / "pdks"
    assert config.pdk_root.is_absolute()
