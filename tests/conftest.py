import json
import os
import shutil
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from realityforge.geometry import LocalPlane
from realityforge.nodeodm import ProgressCallback, Reconstruct, ReconstructionRequest
from realityforge.pipeline import RepoPaths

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
def repo(tmp_path: Path) -> RepoPaths:
    return RepoPaths(tmp_path)


def reconstruct_fixture(
    fixture_dir: Path, request: ReconstructionRequest, output_dir: Path, progress: ProgressCallback
) -> Path:
    shutil.copytree(fixture_dir, output_dir, dirs_exist_ok=True)
    record = {
        "photos": [photo.name for photo in request.photos],
        "boundary_path": None if request.boundary_path is None else str(request.boundary_path),
        "settings": asdict(request.settings),
    }
    (output_dir / "fake_engine_request.json").write_text(json.dumps(record))
    progress(1.0, "fake reconstruction complete")
    return output_dir


@pytest.fixture
def fake_engine() -> Reconstruct:
    return partial(reconstruct_fixture, FIXTURES / "fake_engine")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--nodeodm",
        action="store_true",
        default=False,
        help="Run the NodeODM integration test against the local node.",
    )


def tower_photos() -> list[Path]:
    """The real tower photos in order, all carrying DJI GPS EXIF. Skips when they are not on disk."""
    photos = sorted(TOWER_SCAN.glob("*.JPG"))
    if not photos:
        pytest.skip(f"tower scan photos not found at {TOWER_SCAN}")
    return photos


def link_tower_photos(repo: RepoPaths, photos: list[Path]) -> Path:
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
def tower_scan(repo: RepoPaths) -> Path:
    """A scan folder of a few real tower photos spread around the whole orbit."""
    return link_tower_photos(repo, tower_photos()[::TOWER_SAMPLE_STEP])


def boundary_radii(boundary: dict, latitude: float, longitude: float) -> np.ndarray:
    """Distance in metres of every vertex of a boundary GeoJSON polygon from the given point."""
    (ring,) = boundary["features"][0]["geometry"]["coordinates"]
    longitudes, latitudes = zip(*ring)
    east, north = LocalPlane(latitude, longitude).project(np.array(latitudes), np.array(longitudes))
    return np.hypot(east, north)
