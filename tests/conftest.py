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


@pytest.fixture
def tower_scan(repo: RepoSettings) -> Path:
    """A scan folder of a few real tower photos spread around the orbit, all carrying DJI GPS EXIF.

    Skips when the tower photos are not on disk. The photos are hard-linked into the temporary
    data folder where possible, since each is 14 MB, and copied otherwise.
    """
    photos = sorted(TOWER_SCAN.glob("*.JPG"))
    if not photos:
        pytest.skip(f"tower scan photos not found at {TOWER_SCAN}")
    scan_dir = repo.data_dir / "tower_001"
    scan_dir.mkdir(parents=True)
    for photo in photos[::TOWER_SAMPLE_STEP]:
        try:
            os.link(photo, scan_dir / photo.name)
        except OSError:
            shutil.copy2(photo, scan_dir / photo.name)
    return scan_dir


def boundary_radii(boundary: dict, latitude: float, longitude: float) -> np.ndarray:
    """Distance in metres of every vertex of a boundary GeoJSON polygon from the given point."""
    (ring,) = boundary["features"][0]["geometry"]["coordinates"]
    longitudes, latitudes = zip(*ring)
    east, north = LocalPlane(latitude, longitude).project(np.array(latitudes), np.array(longitudes))
    return np.hypot(east, north)
