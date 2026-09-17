"""The four pipeline stages: ingest, reconstruct, postprocess, export."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import asdict
from pathlib import Path

import numpy as np

from realityforge.engine import Engine
from realityforge.geometry import Z_UP_TO_Y_UP
from realityforge.orbit import MIN_GPS_PHOTOS, Georeference, Orbit, boundary_geojson, fit_orbit
from realityforge.photos import read_photo
from realityforge.settings import ScanSettings

log = logging.getLogger("realityforge")

MANIFEST_FILENAME = "manifest.json"
BOUNDARY_FILENAME = "boundary.geojson"
GEOREFERENCE_FILENAME = "odm_georeferencing_model_geo.txt"
EXPORT_RECORD_FILENAME = "export.json"


class PipelineError(Exception):
    """A stage could not complete; the message is meant for the user."""


def ingest(scan: str, scan_dir: Path, settings: ScanSettings, output_dir: Path) -> Path:
    """Validate the scan folder, fit the orbit, write the boundary and the manifest.

    Returns the manifest path. The orbit needs at least three photos with GPS; the boundary is
    written only when the orbit exists and clipping is enabled in the scan settings.
    """
    if not scan_dir.is_dir():
        raise PipelineError(f"Scan '{scan}' not found: no folder at {scan_dir}")
    photos = sorted(
        (photo for photo in map(read_photo, scan_dir.iterdir()) if photo is not None),
        key=lambda photo: photo.name,
    )
    if not photos:
        raise PipelineError(
            f"Scan '{scan}' has no readable photos: expected at least one JPEG or PNG in {scan_dir}"
        )
    positions = [photo.gps for photo in photos if photo.gps is not None]
    orbit = fit_orbit(positions) if len(positions) >= MIN_GPS_PHOTOS else None
    output_dir.mkdir(parents=True, exist_ok=True)
    boundary_name = None
    if orbit is None and not positions:
        log.warning("Scan '%s': no GPS found, clipping skipped", scan)
    elif orbit is None:
        log.warning(
            "Scan '%s': GPS found in only %d of %d photos, at least %d needed, clipping skipped",
            scan, len(positions), len(photos), MIN_GPS_PHOTOS,
        )
    elif not settings.clipping:
        log.warning("Scan '%s': clipping disabled in scan settings, clipping skipped", scan)
    else:
        boundary_name = BOUNDARY_FILENAME
        (output_dir / boundary_name).write_text(
            json.dumps(boundary_geojson(orbit, settings.clip_fraction), indent=2)
        )
    manifest = {
        "scan": scan,
        "photo_count": len(photos),
        "photos": [photo.name for photo in photos],
        "gps_found": bool(positions),
        "gps_count": len(positions),
        "orbit": None if orbit is None else asdict(orbit),
        "boundary": boundary_name,
    }
    manifest_path = output_dir / MANIFEST_FILENAME
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest_path


def find_boundary(ingest_output: Path) -> Path | None:
    """The boundary GeoJSON ingest wrote, or None when the scan is not clipped."""
    boundary = ingest_output / BOUNDARY_FILENAME
    return boundary if boundary.is_file() else None


def read_orbit(ingest_output: Path) -> Orbit | None:
    """The orbit ingest recorded in its manifest, or None when the scan has none."""
    manifest = json.loads((ingest_output / MANIFEST_FILENAME).read_text())
    orbit = manifest.get("orbit")
    return None if orbit is None else Orbit(**orbit)


def reconstruct(
    engine: Engine, scan_dir: Path, boundary_path: Path | None, settings: ScanSettings, output_dir: Path
) -> Path:
    """Hand the photos and the boundary, if any, to the engine. Returns the engine output directory."""
    output_dir.mkdir(parents=True, exist_ok=True)

    def report(fraction: float, message: str) -> None:
        log.info("reconstruct %3.0f%% %s", fraction * 100, message)

    return engine.reconstruct(scan_dir, boundary_path, settings, output_dir, report)


def _find_obj(engine_output: Path) -> Path:
    objs = sorted(engine_output.rglob("*.obj"))
    if not objs:
        raise PipelineError(f"Engine produced no OBJ file under {engine_output}")
    return objs[0]


def _read_georeference(engine_output: Path) -> Georeference:
    files = sorted(engine_output.rglob(GEOREFERENCE_FILENAME))
    if not files:
        raise PipelineError(
            f"Engine output carries no {GEOREFERENCE_FILENAME} under {engine_output}, "
            "so the orbit centre cannot be placed in its frame"
        )
    try:
        return Georeference.parse(files[0].read_text())
    except ValueError as error:
        raise PipelineError(f"Cannot read {files[0]}: {error}") from error


def postprocess(engine_output: Path, orbit: Orbit | None, glb_path: Path) -> Path:
    """Load the textured OBJ, stand it on the origin Y-up and write it to ``glb_path``.

    With an orbit, the horizontal origin is the orbit centre placed in the engine's frame through
    the offset file the engine output carries. Without one, it is the bounding-box centre. The
    vertical origin is the lowest vertex either way.
    """
    # Imported here: trimesh takes about a second to import, which would dominate a run
    # that skips every stage, or a status check.
    import trimesh

    geometries = list(trimesh.load_scene(_find_obj(engine_output)).geometry.values())
    mesh = geometries[0] if len(geometries) == 1 else trimesh.util.concatenate(geometries)
    low, high = mesh.bounds
    if orbit is None:
        east, north = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    else:
        east, north = _read_georeference(engine_output).local_position(orbit.latitude, orbit.longitude)
    mesh.apply_translation(-np.array([east, north, low[2]]))
    mesh.apply_transform(Z_UP_TO_Y_UP)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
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
