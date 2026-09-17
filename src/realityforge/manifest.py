"""The manifest: what ingest found in a scan, written once and read by every stage after it."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from realityforge.orbit import Orbit

MANIFEST_FILENAME = "manifest.json"
BOUNDARY_FILENAME = "boundary.geojson"


@dataclass(frozen=True)
class Manifest:
    """The photos ingest accepted, how many carried GPS, the orbit, and whether a boundary was written."""

    scan: str
    photos: tuple[str, ...]
    """Names of the readable photos in the scan folder, in name order."""
    gps_count: int
    orbit: Orbit | None
    boundary: str | None
    """Name of the boundary file in the ingest output, or None when the scan is not clipped."""

    def photo_paths(self, scan_dir: Path) -> tuple[Path, ...]:
        """The photos as paths inside the scan folder."""
        return tuple(scan_dir / name for name in self.photos)

    def boundary_path(self, ingest_output: Path) -> Path | None:
        """The boundary GeoJSON in the ingest output, or None when the scan is not clipped."""
        return None if self.boundary is None else ingest_output / self.boundary

    def write(self, ingest_output: Path) -> Path:
        """Write ``manifest.json`` into the ingest output and return its path."""
        record = {
            "scan": self.scan,
            "photo_count": len(self.photos),
            "photos": list(self.photos),
            "gps_found": self.gps_count > 0,
            "gps_count": self.gps_count,
            "orbit": None if self.orbit is None else asdict(self.orbit),
            "boundary": self.boundary,
        }
        path = ingest_output / MANIFEST_FILENAME
        path.write_text(json.dumps(record, indent=2))
        return path

    @classmethod
    def read(cls, ingest_output: Path) -> Manifest:
        """Read the manifest ingest left in ``ingest_output``."""
        record = json.loads((ingest_output / MANIFEST_FILENAME).read_text())
        orbit = record.get("orbit")
        return cls(
            scan=record["scan"],
            photos=tuple(record["photos"]),
            gps_count=record["gps_count"],
            orbit=None if orbit is None else Orbit(**orbit),
            boundary=record.get("boundary"),
        )
