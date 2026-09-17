"""Reading a scan's photos: is the file a usable image, and where was the camera?"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from PIL.ExifTags import IFD

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}

# Tags of the EXIF GPS IFD.
GPS_LATITUDE_REF = 1
GPS_LATITUDE = 2
GPS_LONGITUDE_REF = 3
GPS_LONGITUDE = 4


@dataclass(frozen=True)
class Photo:
    """A readable photo of the scan and, when its EXIF carries one, the camera position."""

    name: str
    gps: tuple[float, float] | None
    """Camera latitude and longitude in degrees."""


def _degrees(dms: tuple, ref: str, negative_ref: str) -> float:
    degrees, minutes, seconds = (float(part) for part in dms)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if ref == negative_ref else value


def _read_gps(image: Image.Image) -> tuple[float, float] | None:
    gps = image.getexif().get_ifd(IFD.GPSInfo)
    try:
        latitude = _degrees(gps[GPS_LATITUDE], gps[GPS_LATITUDE_REF], "S")
        longitude = _degrees(gps[GPS_LONGITUDE], gps[GPS_LONGITUDE_REF], "W")
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return latitude, longitude


def read_photo(path: Path) -> Photo | None:
    """The photo at ``path`` with its GPS position, or None when it is not a readable JPEG or PNG."""
    if path.suffix.lower() not in PHOTO_SUFFIXES:
        return None
    # Two opens: verify() must be the first call on a freshly opened image, and for PNGs
    # reading the EXIF loads the image, so neither can follow the other on one handle.
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            gps = _read_gps(image)
    except (UnidentifiedImageError, OSError):
        return None
    return Photo(path.name, gps)
