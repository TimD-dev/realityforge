"""The four pipeline stages: ingest, reconstruct, postprocess, export."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import cast

import numpy as np

from realityforge.engine import Engine, ReconstructionRequest
from realityforge.engine_output import find_obj, read_georeference
from realityforge.geometry import Z_UP_TO_Y_UP
from realityforge.ground import trim_to_ground
from realityforge.manifest import BOUNDARY_FILENAME, Manifest
from realityforge.orbit import MIN_GPS_PHOTOS, boundary_geojson, fit_orbit
from realityforge.photos import read_photo
from realityforge.settings import ScanSettings

log = logging.getLogger("realityforge")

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
    manifest = Manifest(
        scan=scan,
        photos=tuple(photo.name for photo in photos),
        gps_count=len(positions),
        orbit=orbit,
        boundary=boundary_name,
    )
    return manifest.write(output_dir)


def reconstruct(
    engine: Engine, scan_dir: Path, settings: ScanSettings, ingest_output: Path, output_dir: Path
) -> Path:
    """Hand the photos ingest accepted and the boundary it wrote, if any, to the engine.

    Returns the engine output directory.
    """
    manifest = Manifest.read(ingest_output)
    request = ReconstructionRequest(
        scan=manifest.scan,
        photos=manifest.photo_paths(scan_dir),
        boundary_path=manifest.boundary_path(ingest_output),
        settings=settings,
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    def report(fraction: float, message: str) -> None:
        log.info("reconstruct %3.0f%% %s", fraction * 100, message)

    return engine.reconstruct(request, output_dir, report)


def postprocess(engine_output: Path, ingest_output: Path, glb_path: Path) -> Path:
    """Load the textured OBJ, trim what hangs below the ground, stand it on the origin Y-up
    and write it to ``glb_path``.

    With an orbit in the manifest, the horizontal origin is the orbit centre placed in the
    engine's frame through the offset file the engine output carries. Without one, it is the
    bounding-box centre. The vertical origin is the ground level either way, so the structure's
    base stands at Y=0 and a ground that slopes away from it dips below.
    """
    # Imported here: trimesh takes about a second to import, which would dominate a run
    # that skips every stage, or a status check.
    import trimesh

    orbit = Manifest.read(ingest_output).orbit
    scene = trimesh.load_scene(find_obj(engine_output))
    geometries = [geometry for geometry in scene.geometry.values() if isinstance(geometry, trimesh.Trimesh)]
    if not geometries:
        raise PipelineError(f"The OBJ under {engine_output} holds no mesh")
    # concatenate is typed as returning any geometry, but a list of meshes gives a mesh.
    mesh = geometries[0] if len(geometries) == 1 else cast(trimesh.Trimesh, trimesh.util.concatenate(geometries))
    ground = trim_to_ground(mesh)
    if orbit is None:
        low, high = mesh.bounds
        east, north = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    else:
        east, north = read_georeference(engine_output).local_position(orbit.latitude, orbit.longitude)
    mesh.apply_translation(-np.array([east, north, ground]))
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
