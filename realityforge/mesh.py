"""Trim and align a reconstructed mesh and write a textured GLB."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np
from numpy.typing import ArrayLike

from realityforge.errors import PipelineError
from realityforge.geometry import Z_UP_TO_Y_UP, utm_from_latlon
from realityforge.scan import Orbit

if TYPE_CHECKING:
    from trimesh import Trimesh

log = logging.getLogger("realityforge")

GROUND_BAND = 0.5
GROUND_TOLERANCE = 1.0
GEOREFERENCE_FILENAME = "odm_georeferencing_model_geo.txt"


def ground_level(heights: ArrayLike, footprints: ArrayLike) -> float:
    """The height of the ground in a reconstructed surface.

    ``heights`` are the face heights and ``footprints`` their horizontally projected areas.
    The band of ``GROUND_BAND`` metres holding the most footprint is the ground, since the
    ground is the largest horizontal surface a clipped scan contains; on a tie the lower band
    wins. Returns the footprint-weighted mean height of the faces in that band, so a ground
    that sits anywhere inside the band comes out at its own height, not the band's edge.
    """
    heights = np.asarray(heights, dtype=float)
    footprints = np.asarray(footprints, dtype=float)
    if heights.size == 0:
        raise ValueError("ground_level needs at least one face")
    lowest = np.floor(heights.min() / GROUND_BAND) * GROUND_BAND
    edges = np.arange(lowest, heights.max() + 2 * GROUND_BAND, GROUND_BAND)
    footprint_per_band, _ = np.histogram(heights, bins=edges, weights=footprints)
    band = int(np.argmax(footprint_per_band))
    in_band = (heights >= edges[band]) & (heights < edges[band + 1])
    if footprints[in_band].sum() == 0:
        # Nothing horizontal anywhere: every band is empty and the lowest won. Fall back to
        # the plain mean so a surface with no ground still gets a level.
        return float(heights[in_band].mean())
    return float(np.average(heights[in_band], weights=footprints[in_band]))


def trim_to_ground(mesh: Trimesh) -> float:
    """Remove faces that hang below the ground, allowing for slopes (ADR 0002)."""
    ground = ground_level(
        mesh.triangles_center[:, 2], mesh.area_faces * np.abs(mesh.face_normals[:, 2])
    )
    below = (mesh.vertices[mesh.faces][:, :, 2] <= ground - GROUND_TOLERANCE).all(axis=1)
    if below.any():
        log.info(
            "postprocess dropping %d of %d faces below the ground",
            int(below.sum()),
            len(mesh.faces),
        )
        mesh.update_faces(~below)
        mesh.remove_unreferenced_vertices()
    return ground


def _find_output(engine_output: Path, pattern: str, missing_message: str) -> Path:
    files = sorted(engine_output.rglob(pattern))
    if not files:
        raise PipelineError(missing_message)
    return files[0]


def _orbit_origin(engine_output: Path, orbit: Orbit) -> tuple[float, float]:
    path = _find_output(
        engine_output,
        GEOREFERENCE_FILENAME,
        f"Engine output carries no {GEOREFERENCE_FILENAME} under {engine_output}, "
        "so the orbit centre cannot be placed in its frame",
    )
    text = path.read_text()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    header = re.fullmatch(r"WGS84 UTM (\d{1,2})([NS])", lines[0] if lines else "")
    if header is None or len(lines) < 2:
        raise PipelineError(f"Cannot read {path}: unrecognised georeferencing offset file")
    try:
        east_offset, north_offset = map(float, lines[1].split())
    except ValueError as error:
        raise PipelineError(f"Cannot read {path}: {error}") from error
    east, north = utm_from_latlon(orbit.latitude, orbit.longitude, int(header[1]), header[2] == "N")
    return east - east_offset, north - north_offset


def postprocess(engine_output: Path, orbit: Orbit | None, glb_path: Path) -> None:
    """Place the ground at Y=0 and centre the model on the orbit or bounding box."""
    import trimesh

    obj = _find_output(engine_output, "*.obj", f"Engine produced no OBJ file under {engine_output}")
    scene = trimesh.load_scene(obj)
    meshes = [mesh for mesh in scene.geometry.values() if isinstance(mesh, trimesh.Trimesh)]
    if not meshes:
        raise PipelineError(f"The OBJ under {engine_output} holds no mesh")
    mesh = (
        meshes[0] if len(meshes) == 1 else cast(trimesh.Trimesh, trimesh.util.concatenate(meshes))
    )
    ground = trim_to_ground(mesh)
    if orbit is None:
        low, high = mesh.bounds
        east, north = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    else:
        east, north = _orbit_origin(engine_output, orbit)
    mesh.apply_translation([-east, -north, -ground])
    mesh.apply_transform(Z_UP_TO_Y_UP)
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    trimesh.Scene(mesh).export(glb_path, file_type="glb")
