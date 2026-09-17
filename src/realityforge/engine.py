"""The reconstruction engine interface, what a scan asks it for, and the fake implementation."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Protocol

from realityforge.settings import ScanSettings

ProgressCallback = Callable[[float, str], None]


class EngineError(Exception):
    """The engine could not run, or what it produced is unusable; the message is meant for the user."""


@dataclass(frozen=True)
class ReconstructionRequest:
    """What one scan asks the engine for: its photos, its boundary if it is clipped, and its settings."""

    scan: str
    photos: tuple[Path, ...]
    """The readable photos ingest found, in name order; the engine uploads exactly these."""
    boundary_path: Path | None
    settings: ScanSettings


class Engine(Protocol):
    """Turns a request's photos plus its optional boundary into a textured mesh."""

    def reconstruct(self, request: ReconstructionRequest, output_dir: Path, progress: ProgressCallback) -> Path:
        """Run the reconstruction into ``output_dir`` and return the directory holding the OBJ."""
        ...


class FakeEngine:
    """Copies the fixture folder into the output folder.

    The fixture holds a textured OBJ with its MTL and texture, plus the engine's georeferencing
    offset file in the same layout the real engine output has. The fake engine also records the
    request it was handed in ``fake_engine_request.json`` so tests can check the photos, settings
    and boundary that reached the engine through the work folder.
    """

    REQUEST_FILENAME = "fake_engine_request.json"

    def __init__(self, fixture_dir: Path) -> None:
        self.fixture_dir = fixture_dir

    def reconstruct(self, request: ReconstructionRequest, output_dir: Path, progress: ProgressCallback) -> Path:
        if not self.fixture_dir.is_dir():
            raise EngineError(f"Fake engine fixture folder not found: {self.fixture_dir}")
        shutil.copytree(self.fixture_dir, output_dir, dirs_exist_ok=True)
        record = {
            "scan": request.scan,
            "photos": [photo.name for photo in request.photos],
            "boundary_path": None if request.boundary_path is None else str(request.boundary_path),
            "settings": asdict(request.settings),
        }
        (output_dir / self.REQUEST_FILENAME).write_text(json.dumps(record, indent=2))
        progress(1.0, "fake reconstruction complete")
        return output_dir
