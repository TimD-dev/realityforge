"""The orbit: the circle fitted to a scan's camera positions, and the boundary derived from it."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from realityforge.geometry import LocalPlane, fit_circle, utm_from_latlon

MIN_GPS_PHOTOS = 3
BOUNDARY_VERTICES = 64


@dataclass(frozen=True)
class Orbit:
    """Centre of the fitted circle in WGS84 degrees and its radius in metres."""

    latitude: float
    longitude: float
    radius: float


def fit_orbit(positions: Sequence[tuple[float, float]]) -> Orbit:
    """Fit the orbit to camera positions given as (latitude, longitude) pairs, at least three."""
    if len(positions) < MIN_GPS_PHOTOS:
        raise ValueError(f"fit_orbit needs at least {MIN_GPS_PHOTOS} positions, got {len(positions)}")
    latitudes, longitudes = np.asarray(positions, dtype=float).T
    plane = LocalPlane(latitude=float(latitudes.mean()), longitude=float(longitudes.mean()))
    east, north = plane.project(latitudes, longitudes)
    (centre_east, centre_north), radius = fit_circle(np.column_stack([east, north]))
    latitude, longitude = plane.unproject(centre_east, centre_north)
    return Orbit(latitude=float(latitude), longitude=float(longitude), radius=radius)


def boundary_geojson(orbit: Orbit, clip_fraction: float) -> dict[str, Any]:
    """A GeoJSON polygon in WGS84 approximating the circle of radius ``orbit.radius × clip_fraction``.

    GeoJSON coordinates are longitude first, and the ring is closed by repeating its first vertex.
    """
    plane = LocalPlane(latitude=orbit.latitude, longitude=orbit.longitude)
    angles = np.linspace(0.0, 2 * np.pi, BOUNDARY_VERTICES, endpoint=False)
    radius = orbit.radius * clip_fraction
    latitudes, longitudes = plane.unproject(radius * np.cos(angles), radius * np.sin(angles))
    ring = [[float(lon), float(lat)] for lon, lat in zip(longitudes, latitudes)]
    ring.append(ring[0])
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}
        ],
    }


@dataclass(frozen=True)
class Georeference:
    """The engine's local frame: WGS84 UTM in ``zone`` with this easting and northing subtracted."""

    zone: int
    northern: bool
    east_offset: float
    north_offset: float

    @classmethod
    def parse(cls, text: str) -> Georeference:
        """Read the two-line offset file the engine writes: ``WGS84 UTM 32N`` then ``east north``."""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        header = re.fullmatch(r"WGS84 UTM (\d{1,2})([NS])", lines[0] if lines else "")
        if header is None or len(lines) < 2:
            raise ValueError(f"Unrecognised georeferencing offset file: {text!r}")
        east_offset, north_offset = (float(value) for value in lines[1].split())
        return cls(int(header[1]), header[2] == "N", east_offset, north_offset)

    def local_position(self, latitude: float, longitude: float) -> tuple[float, float]:
        """East and north of a WGS84 point in the engine's local frame, in metres."""
        easting, northing = utm_from_latlon(latitude, longitude, self.zone, self.northern)
        return easting - self.east_offset, northing - self.north_offset
