"""Repo-wide and per-scan settings, read from optional TOML files."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, TypeVar

REPO_SETTINGS_FILENAME = "realityforge.toml"
SCAN_SETTINGS_FILENAME = "scan.toml"
ROOT_MARKERS = (REPO_SETTINGS_FILENAME, "pyproject.toml", ".git")


@dataclass(frozen=True)
class RepoSettings:
    """Machine-wide settings. Defaults match the repository layout."""

    data_dir: Path = Path("data")
    work_dir: Path = Path("work")
    viewer_assets_dir: Path = Path("godot") / "viewer" / "assets"
    nodeodm_url: str = "http://localhost:3000"


@dataclass(frozen=True)
class ScanSettings:
    """Per-scan settings, stored next to the photos."""

    clip_fraction: float = 0.5
    clipping: bool = True
    mesh_size: int = 200_000
    quality: str = "medium"


SettingsT = TypeVar("SettingsT", RepoSettings, ScanSettings)


def _load(path: Path, settings_type: type[SettingsT]) -> SettingsT:
    """Build ``settings_type`` from the TOML at ``path``; absent file or field means the default."""
    raw: dict[str, Any] = {}
    if path.is_file():
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    known = {field.name for field in fields(settings_type)}
    return settings_type(**{key: value for key, value in raw.items() if key in known})


def find_repo_root(start: Path) -> Path:
    """Walk up from ``start`` to the nearest folder holding a settings file, pyproject or .git.

    Falls back to ``start`` when no marker is found.
    """
    for candidate in (start, *start.parents):
        if any((candidate / marker).exists() for marker in ROOT_MARKERS):
            return candidate
    return start


def load_repo_settings(root: Path) -> RepoSettings:
    """Read ``realityforge.toml`` from ``root``; relative paths resolve against ``root``."""
    settings = _load(root / REPO_SETTINGS_FILENAME, RepoSettings)
    return RepoSettings(
        data_dir=root / settings.data_dir,
        work_dir=root / settings.work_dir,
        viewer_assets_dir=root / settings.viewer_assets_dir,
        nodeodm_url=settings.nodeodm_url,
    )


def load_scan_settings(scan_dir: Path) -> ScanSettings:
    """Read ``scan.toml`` from the scan folder."""
    return _load(scan_dir / SCAN_SETTINGS_FILENAME, ScanSettings)
