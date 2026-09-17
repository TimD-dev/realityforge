"""The ground of a reconstructed surface: where it is, and trimming what hangs below it."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import ArrayLike

if TYPE_CHECKING:
    from trimesh import Trimesh

log = logging.getLogger("realityforge")

# Height bands the surface is binned into when looking for the ground, in metres.
GROUND_BAND = 0.5
# How far below the ground a face may reach and still be kept, in metres: room for ground
# that slopes or undulates across the clipped disc.
GROUND_TOLERANCE = 1.0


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
    """Remove the faces hanging below the ground of a Z-up mesh, in place; return the ground height.

    The engine closes the surface around the clipped point cloud, which leaves a curtain
    hanging from the rim of the ground disc, and the cameras outside the disc see it since
    nothing there occludes it. Every face lying entirely ``GROUND_TOLERANCE`` or more below
    the ground goes, which takes the curtain away without touching a sloping ground (ADR 0002).
    """
    ground = ground_level(mesh.triangles_center[:, 2], mesh.area_faces * np.abs(mesh.face_normals[:, 2]))
    below = (mesh.vertices[mesh.faces][:, :, 2] <= ground - GROUND_TOLERANCE).all(axis=1)
    if below.any():
        log.info("postprocess dropping %d of %d faces below the ground", int(below.sum()), len(mesh.faces))
        mesh.update_faces(~below)
        mesh.remove_unreferenced_vertices()
    return ground
