"""The engine output: where the textured OBJ and the georeferencing offset sit in what the engine produced."""

from __future__ import annotations

from pathlib import Path

from realityforge.engine import EngineError
from realityforge.orbit import Georeference

GEOREFERENCE_FILENAME = "odm_georeferencing_model_geo.txt"


def find_obj(engine_output: Path) -> Path:
    """The textured OBJ the engine wrote, wherever it sits under ``engine_output``."""
    objs = sorted(engine_output.rglob("*.obj"))
    if not objs:
        raise EngineError(f"Engine produced no OBJ file under {engine_output}")
    return objs[0]


def read_georeference(engine_output: Path) -> Georeference:
    """The engine's local frame, read from the offset file it writes next to its output."""
    files = sorted(engine_output.rglob(GEOREFERENCE_FILENAME))
    if not files:
        raise EngineError(
            f"Engine output carries no {GEOREFERENCE_FILENAME} under {engine_output}, "
            "so the orbit centre cannot be placed in its frame"
        )
    try:
        return Georeference.parse(files[0].read_text())
    except ValueError as error:
        raise EngineError(f"Cannot read {files[0]}: {error}") from error
