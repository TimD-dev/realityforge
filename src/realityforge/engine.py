"""The reconstruction engine interface and its fake implementation."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Protocol

from realityforge.settings import ScanSettings

ProgressCallback = Callable[[float, str], None]


class EngineError(Exception):
    """The engine could not run; the message is meant for the user."""


class Engine(Protocol):
    """Turns a photo folder plus an optional boundary into a textured mesh."""

    def reconstruct(
        self,
        photo_dir: Path,
        boundary_path: Path | None,
        settings: ScanSettings,
        output_dir: Path,
        progress: ProgressCallback,
    ) -> Path:
        """Run the reconstruction into ``output_dir`` and return the directory holding the OBJ."""
        ...


class FakeEngine:
    """Copies the fixture folder into the output folder.

    The fixture holds a textured OBJ with its MTL and texture, plus the engine's georeferencing
    offset file in the same layout the real engine output has. The fake engine also records what it was asked to do in ``fake_engine_request.json`` so tests can
    check the settings and boundary handed to the engine through the work folder.
    """

    REQUEST_FILENAME = "fake_engine_request.json"

    def __init__(self, fixture_dir: Path) -> None:
        self.fixture_dir = fixture_dir

    def reconstruct(
        self,
        photo_dir: Path,
        boundary_path: Path | None,
        settings: ScanSettings,
        output_dir: Path,
        progress: ProgressCallback,
    ) -> Path:
        if not self.fixture_dir.is_dir():
            raise EngineError(f"Fake engine fixture folder not found: {self.fixture_dir}")
        shutil.copytree(self.fixture_dir, output_dir, dirs_exist_ok=True)
        request = {
            "photo_dir": str(photo_dir),
            "boundary_path": None if boundary_path is None else str(boundary_path),
            "settings": asdict(settings),
        }
        (output_dir / self.REQUEST_FILENAME).write_text(json.dumps(request, indent=2))
        progress(1.0, "fake reconstruction complete")
        return output_dir
