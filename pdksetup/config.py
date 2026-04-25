import os
import tomllib
from dataclasses import dataclass, fields as dc_fields
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "pdksetup" / "config.toml"


def _normalize(raw: str) -> Path:
    """Expand ~ and $VAR, then resolve to an absolute path.

    Applied to every path value that originates as a user-supplied string
    (config file, env var, CLI flag). TOML/env strings never get shell
    expansion for free, so without this a config like `pdk_root = "~/pdk"`
    creates a literal ~ directory. resolve(strict=False) makes relative
    paths absolute against CWD without requiring the directory to exist yet.
    """
    return Path(os.path.expandvars(os.path.expanduser(raw))).resolve()


def _write_toml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["[pdksetup]\n"]
    for k, v in data.items():
        escaped = str(v).replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'{k} = "{escaped}"\n')
    path.write_text("".join(lines), encoding="utf-8")


def _read_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f).get("pdksetup", {})


@dataclass(frozen=True)
class Config:
    pdk_root: Path
    volare_root: Path

    @classmethod
    def load(
        cls,
        pdk_root_flag: str | None = None,
        *,
        config_path: Path | None = None,
    ) -> "Config":
        path = config_path if config_path is not None else CONFIG_PATH
        file_data = _read_toml(path)

        pdk_root = (
            _normalize(pdk_root_flag)
            if pdk_root_flag
            else _normalize(os.environ["PDK_ROOT"])
            if "PDK_ROOT" in os.environ
            else _normalize(file_data["pdk_root"])
            if "pdk_root" in file_data
            else Path.home() / ".pdk"
        )

        volare_root = (
            _normalize(os.environ["VOLARE_ROOT"])
            if "VOLARE_ROOT" in os.environ
            else _normalize(file_data["volare_root"])
            if "volare_root" in file_data
            else Path.home() / ".volare"
        )

        return cls(pdk_root=pdk_root, volare_root=volare_root)

    @staticmethod
    def set(key: str, value: str, *, config_path: Path | None = None) -> None:
        valid = {f.name for f in dc_fields(Config)}
        if key not in valid:
            raise ValueError(f"Unknown config key {key!r}. Valid keys: {sorted(valid)}")
        path = config_path if config_path is not None else CONFIG_PATH
        existing = _read_toml(path)
        existing[key] = value
        _write_toml(path, existing)
