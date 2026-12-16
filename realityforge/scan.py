"""Read scan settings and photos, fit the orbit, and save the ingest output."""

from __future__ import annotations

import json
import logging
import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError
from PIL.ExifTags import GPS, IFD

from realityforge.errors import PipelineError
from realityforge.geometry import LocalPlane, fit_circle

log = logging.getLogger("realityforge")

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}
MIN_GPS_PHOTOS = 3
BOUNDARY_VERTICES = 64
MANIFEST_FILENAME = "manifest.json"
BOUNDARY_FILENAME = "boundary.geojson"


@dataclass(frozen=True)
class ScanSettings:
    clip_fraction: float = 0.5
    clipping: bool = True
    mesh_size: int = 200_000
    quality: str = "medium"


def load_scan_settings(scan_dir: Path) -> ScanSettings:
    path = scan_dir / "scan.toml"
    if not path.is_file():
        return ScanSettings()
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    known = {field.name for field in fields(ScanSettings)}
    return ScanSettings(**{key: value for key, value in raw.items() if key in known})


@dataclass(frozen=True)
class Orbit:
    """Centre of the fitted circle in WGS84 degrees and its radius in metres."""

    latitude: float
    longitude: float
    radius: float


def fit_orbit(positions: Sequence[tuple[float, float]]) -> Orbit:
    """Fit the orbit to camera positions given as (latitude, longitude) pairs, at least three."""
    if len(positions) < MIN_GPS_PHOTOS:
        raise ValueError(
            f"fit_orbit needs at least {MIN_GPS_PHOTOS} positions, got {len(positions)}"
        )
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
            {
                "type": "Feature",
                "properties": {},
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        ],
    }


@dataclass(frozen=True)
class Manifest:
    scan: str
    photos: tuple[str, ...]
    gps_count: int
    orbit: Orbit | None
    boundary: str | None

    def write(self, ingest_output: Path) -> None:
        record = {
            **asdict(self),
            "photo_count": len(self.photos),
            "gps_found": self.gps_count > 0,
        }
        (ingest_output / MANIFEST_FILENAME).write_text(json.dumps(record, indent=2))

    @classmethod
    def read(cls, ingest_output: Path) -> Manifest:
        record = json.loads((ingest_output / MANIFEST_FILENAME).read_text())
        orbit = record.get("orbit")
        return cls(
            scan=record["scan"],
            photos=tuple(record["photos"]),
            gps_count=record["gps_count"],
            orbit=None if orbit is None else Orbit(**orbit),
            boundary=record.get("boundary"),
        )


@dataclass(frozen=True)
class Photo:
    name: str
    gps: tuple[float, float] | None


def _degrees(dms: tuple, ref: str, negative_ref: str) -> float:
    degrees, minutes, seconds = (float(part) for part in dms)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if ref == negative_ref else value


def _read_gps(image: Image.Image) -> tuple[float, float] | None:
    gps = image.getexif().get_ifd(IFD.GPSInfo)
    try:
        latitude = _degrees(gps[GPS.GPSLatitude], gps[GPS.GPSLatitudeRef], "S")
        longitude = _degrees(gps[GPS.GPSLongitude], gps[GPS.GPSLongitudeRef], "W")
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return latitude, longitude


def _read_photo(path: Path) -> Photo | None:
    if path.suffix.lower() not in PHOTO_SUFFIXES:
        return None
    # PNG EXIF reading loads the image; verify() needs a fresh handle.
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            gps = _read_gps(image)
    except (UnidentifiedImageError, OSError):
        return None
    return Photo(path.name, gps)


def ingest(scan: str, scan_dir: Path, settings: ScanSettings, output_dir: Path) -> None:
    if not scan_dir.is_dir():
        raise PipelineError(f"Scan '{scan}' not found: no folder at {scan_dir}")
    paths = sorted(scan_dir.iterdir(), key=lambda path: path.name)
    photos = [photo for photo in map(_read_photo, paths) if photo is not None]
    if not photos:
        raise PipelineError(
            f"Scan '{scan}' has no readable photos: expected at least one JPEG or PNG in {scan_dir}"
        )
    positions = [photo.gps for photo in photos if photo.gps is not None]
    orbit = fit_orbit(positions) if len(positions) >= MIN_GPS_PHOTOS else None
    output_dir.mkdir(parents=True, exist_ok=True)
    boundary = None
    if not positions:
        log.warning("Scan '%s': no GPS found, clipping skipped", scan)
    elif orbit is None:
        log.warning(
            "Scan '%s': GPS found in only %d of %d photos, at least %d needed, clipping skipped",
            scan,
            len(positions),
            len(photos),
            MIN_GPS_PHOTOS,
        )
    elif not settings.clipping:
        log.warning("Scan '%s': clipping disabled in scan settings, clipping skipped", scan)
    else:
        boundary = BOUNDARY_FILENAME
        (output_dir / boundary).write_text(
            json.dumps(boundary_geojson(orbit, settings.clip_fraction), indent=2)
        )
    manifest = Manifest(
        scan=scan,
        photos=tuple(photo.name for photo in photos),
        gps_count=len(positions),
        orbit=orbit,
        boundary=boundary,
    )
    manifest.write(output_dir)
