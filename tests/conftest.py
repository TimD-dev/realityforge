from pathlib import Path
from typing import Callable

import pytest
from PIL import Image

from realityforge.engine import FakeEngine
from realityforge.settings import RepoSettings

FIXTURES = Path(__file__).parent / "fixtures"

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
