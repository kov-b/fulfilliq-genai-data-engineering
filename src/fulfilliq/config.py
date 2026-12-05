"""Configuration loading for FulfillIQ V3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "default.yaml"
PROFILE_DIR = ROOT / "configs" / "profiles"


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or DEFAULT_CONFIG
    with cfg_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid config at {cfg_path}")
    data["_root"] = str(ROOT)
    return data


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_profile(name: str) -> dict[str, Any]:
    """Default config with ``configs/profiles/<name>.yaml`` merged on top (lists replace)."""
    with (PROFILE_DIR / f"{name}.yaml").open("r", encoding="utf-8") as fh:
        overlay = yaml.safe_load(fh) or {}
    return _deep_merge(load_config(), overlay)


def repo_path(*parts: str) -> Path:
    return ROOT.joinpath(*parts)
