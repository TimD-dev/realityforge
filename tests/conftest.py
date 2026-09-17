import os
import shutil
from pathlib import Path
from typing import Callable

import numpy as np
import pytest
from PIL import Image

from realityforge.engine import FakeEngine
from realityforge.geometry import LocalPlane
from realityforge.settings import RepoSettings

FIXTURES = Path(__file__).parent / "fixtures"
TOWER_SCAN = Path(__file__).parents[1] / "data" / "tower_001"
# Every 17th of the 104 tower photos: seven positions spread around the whole orbit.
TOWER_SAMPLE_STEP = 17

WritePhotos = Callable[[Path, int], None]


@pytest.fixture
def write_photos() -> WritePhotos:
    """Returns a helper that writes a few tiny JPEGs into a scan folder."""

    def _write(scan_dir: Path, count: int = 3) -> None:
        scan_dir.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            Image.new("RGB", (8, 8), (i * 40, 100, 200)).save(scan_dir / f"photo_{i:03d}.JPG")

    return _write


@pytest.fixture
def repo(tmp_path: Path) -> RepoSettings:
    """Repo settings pointing every directory at a temporary folder."""
    return RepoSettings(
        data_dir=tmp_path / "data",
        work_dir=tmp_path / "work",
        viewer_assets_dir=tmp_path / "godot" / "viewer" / "assets",
    )


@pytest.fixture
def fake_engine() -> FakeEngine:
    return FakeEngine(FIXTURES / "fake_engine")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--nodeodm",
        action="store_true",
        default=False,
        help="Run the NodeODM integration test against the node named in the repo settings.",
    )


def tower_photos() -> list[Path]:
    """The real tower photos in order, all carrying DJI GPS EXIF. Skips when they are not on disk."""
    photos = sorted(TOWER_SCAN.glob("*.JPG"))
    if not photos:
        pytest.skip(f"tower scan photos not found at {TOWER_SCAN}")
    return photos


def link_tower_photos(repo: RepoSettings, photos: list[Path]) -> Path:
    """Make ``photos`` the scan tower_001 in the temporary data folder and return the scan folder.

    The photos are hard-linked where possible, since each is 14 MB, and copied otherwise.
    """
    scan_dir = repo.data_dir / "tower_001"
    scan_dir.mkdir(parents=True)
    for photo in photos:
        try:
            os.link(photo, scan_dir / photo.name)
        except OSError:
            shutil.copy2(photo, scan_dir / photo.name)
    return scan_dir


@pytest.fixture
def tower_scan(repo: RepoSettings) -> Path:
    """A scan folder of a few real tower photos spread around the whole orbit."""
    return link_tower_photos(repo, tower_photos()[::TOWER_SAMPLE_STEP])


def boundary_radii(boundary: dict, latitude: float, longitude: float) -> np.ndarray:
    """Distance in metres of every vertex of a boundary GeoJSON polygon from the given point."""
    (ring,) = boundary["features"][0]["geometry"]["coordinates"]
    longitudes, latitudes = zip(*ring)
    east, north = LocalPlane(latitude, longitude).project(np.array(latitudes), np.array(longitudes))
    return np.hypot(east, north)
