"""Pure geometry helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike

# Rotation about X that maps a Z-up frame to a Y-up frame: (x, y, z) -> (x, z, -y).
Z_UP_TO_Y_UP = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, -1.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
)


def fit_circle(points: np.ndarray) -> tuple[tuple[float, float], float]:
    """Least-squares circle through ``points`` (N by 2). Returns ``((cx, cy), radius)``.

    Algebraic fit: solve ``x² + y² + a·x + b·y + c = 0`` for a, b, c, which is linear in the
    unknowns and needs no starting guess. It recovers the circle exactly from noise-free points
    and stays well-behaved on a partial arc.
    """
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3:
        raise ValueError("fit_circle needs at least three 2D points")
    design = np.column_stack([points, np.ones(len(points))])
    target = -(points**2).sum(axis=1)
    (a, b, c), *_ = np.linalg.lstsq(design, target, rcond=None)
    centre = (-a / 2, -b / 2)
    radius = float(np.sqrt(centre[0] ** 2 + centre[1] ** 2 - c))
    return (float(centre[0]), float(centre[1])), radius


# WGS84 ellipsoid.
WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)


def _curvature_radii(latitude_rad: float) -> tuple[float, float]:
    """Metres per radian along a meridian (M) and along a parallel (N·cos φ) at ``latitude_rad``."""
    denominator = 1 - WGS84_E2 * np.sin(latitude_rad) ** 2
    meridian = WGS84_A * (1 - WGS84_E2) / denominator**1.5
    parallel = WGS84_A / np.sqrt(denominator) * np.cos(latitude_rad)
    return float(meridian), float(parallel)


@dataclass(frozen=True)
class LocalPlane:
    """A flat east/north metre grid tangent to the ellipsoid at one latitude and longitude.

    Accurate to well under a percent within a few kilometres of the origin, which is all an
    orbit ever spans.
    """

    latitude: float
    longitude: float

    def project(self, latitude: ArrayLike, longitude: ArrayLike) -> tuple[Any, Any]:
        """Degrees to metres east and north of the origin. Accepts scalars or arrays."""
        meridian, parallel = _curvature_radii(np.radians(self.latitude))
        east = np.radians(np.asarray(longitude, dtype=float) - self.longitude) * parallel
        north = np.radians(np.asarray(latitude, dtype=float) - self.latitude) * meridian
        return east, north

    def unproject(self, east: ArrayLike, north: ArrayLike) -> tuple[Any, Any]:
        """Metres east and north of the origin back to degrees. Accepts scalars or arrays."""
        meridian, parallel = _curvature_radii(np.radians(self.latitude))
        latitude = self.latitude + np.degrees(np.asarray(north, dtype=float) / meridian)
        longitude = self.longitude + np.degrees(np.asarray(east, dtype=float) / parallel)
        return latitude, longitude


def utm_from_latlon(
    latitude: float, longitude: float, zone: int, northern: bool
) -> tuple[float, float]:
    """WGS84 UTM easting and northing of a point, in the given zone and hemisphere.

    Krüger series to third order in the third flattening, which is accurate to well under a
    millimetre inside a zone. The zone is a parameter rather than derived from the longitude
    because the engine chooses it and the mesh must be placed in the engine's zone.
    """
    k0 = 0.9996
    n = WGS84_F / (2 - WGS84_F)
    big_a = WGS84_A / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    alpha = (
        n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16,
        13 * n**2 / 48 - 3 * n**3 / 5,
        61 * n**3 / 240,
    )
    phi = np.radians(latitude)
    delta_lambda = np.radians(longitude - (zone * 6 - 183))
    two_sqrt_n = 2 * np.sqrt(n) / (1 + n)
    t = np.sinh(np.arctanh(np.sin(phi)) - two_sqrt_n * np.arctanh(two_sqrt_n * np.sin(phi)))
    xi = np.arctan2(t, np.cos(delta_lambda))
    eta = np.arctanh(np.sin(delta_lambda) / np.sqrt(1 + t**2))
    easting = eta + sum(
        a * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, a in enumerate(alpha, 1)
    )
    northing = xi + sum(
        a * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, a in enumerate(alpha, 1)
    )
    false_northing = 0.0 if northern else 10_000_000.0
    return float(500_000 + k0 * big_a * easting), float(false_northing + k0 * big_a * northing)
