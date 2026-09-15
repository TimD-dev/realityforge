"""The four pipeline stages: ingest, reconstruct, postprocess, export."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, UnidentifiedImageError

from realityforge.engine import Engine
from realityforge.geometry import Z_UP_TO_Y_UP
from realityforge.settings import ScanSettings

log = logging.getLogger("realityforge")

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}
MANIFEST_FILENAME = "manifest.json"
EXPORT_RECORD_FILENAME = "export.json"


class PipelineError(Exception):
    """A stage could not complete; the message is meant for the user."""


def _is_readable_photo(path: Path) -> bool:
    if path.suffix.lower() not in PHOTO_SUFFIXES:
        return False
    try:
        with Image.open(path) as image:
            image.verify()
    except (UnidentifiedImageError, OSError):
        return False
    return True


def ingest(scan: str, scan_dir: Path, output_dir: Path) -> Path:
    """Validate the scan folder and write its manifest. Returns the manifest path."""
    if not scan_dir.is_dir():
        raise PipelineError(f"Scan '{scan}' not found: no folder at {scan_dir}")
    photos = sorted(p.name for p in scan_dir.iterdir() if p.is_file() and _is_readable_photo(p))
    if not photos:
        raise PipelineError(
            f"Scan '{scan}' has no readable photos: expected at least one JPEG or PNG in {scan_dir}"
        )
    log.warning("Scan '%s': no GPS found, clipping skipped", scan)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"scan": scan, "photo_count": len(photos), "photos": photos, "gps_found": False}
    manifest_path = output_dir / MANIFEST_FILENAME
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest_path


def reconstruct(engine: Engine, scan_dir: Path, settings: ScanSettings, output_dir: Path) -> Path:
    """Hand the photos to the engine. Returns the engine output directory."""
    output_dir.mkdir(parents=True, exist_ok=True)

    def report(fraction: float, message: str) -> None:
        log.info("reconstruct %3.0f%% %s", fraction * 100, message)

    return engine.reconstruct(scan_dir, None, settings, output_dir, report)


def _find_obj(engine_output: Path) -> Path:
    objs = sorted(engine_output.rglob("*.obj"))
    if not objs:
        raise PipelineError(f"Engine produced no OBJ file under {engine_output}")
    return objs[0]


def postprocess(scan: str, engine_output: Path, output_dir: Path) -> Path:
    """Load the textured OBJ, stand it on the origin Y-up and write a GLB. Returns the GLB path."""
    loaded = trimesh.load(_find_obj(engine_output))
    if isinstance(loaded, trimesh.Scene):
        geometries = list(loaded.geometry.values())
        mesh = geometries[0] if len(geometries) == 1 else trimesh.util.concatenate(geometries)
    else:
        mesh = loaded
    low, high = mesh.bounds
    bottom_centre = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    mesh.apply_translation(-bottom_centre)
    mesh.apply_transform(Z_UP_TO_Y_UP)
    output_dir.mkdir(parents=True, exist_ok=True)
    glb_path = output_dir / f"{scan}.glb"
    trimesh.Scene(mesh).export(glb_path, file_type="glb")
    return glb_path


def export(glb_path: Path, assets_dir: Path, output_dir: Path) -> Path:
    """Copy the GLB into the viewer assets folder and record where it went.

    Returns the exported path.
    """
    assets_dir.mkdir(parents=True, exist_ok=True)
    target = assets_dir / glb_path.name
    shutil.copy2(glb_path, target)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / EXPORT_RECORD_FILENAME).write_text(json.dumps({"exported_to": str(target)}, indent=2))
    return target
