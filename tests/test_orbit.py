import numpy as np
import pytest

from conftest import boundary_radii
from realityforge.geometry import LocalPlane
from realityforge.orbit import Orbit, boundary_geojson, fit_orbit

TOWER_PLANE = LocalPlane(latitude=50.5, longitude=8.6)


def camera_positions(radius: float, start_deg: float, end_deg: float, count: int) -> list[tuple[float, float]]:
    """Latitude/longitude pairs on a circle of ``radius`` metres around the tower."""
    angles = np.radians(np.linspace(start_deg, end_deg, count, endpoint=False))
    latitude, longitude = TOWER_PLANE.unproject(radius * np.cos(angles), radius * np.sin(angles))
    return list(zip(latitude.tolist(), longitude.tolist()))


def test_orbit_fit_finds_the_centre_and_radius_in_metres_from_camera_positions():
    orbit = fit_orbit(camera_positions(40.0, 0, 360, 36))

    assert (orbit.latitude, orbit.longitude) == pytest.approx((50.5, 8.6), abs=1e-7)
    assert orbit.radius == pytest.approx(40.0, abs=0.01)


def test_boundary_is_a_wgs84_polygon_around_the_centre_with_the_clipped_radius():
    orbit = Orbit(latitude=50.5, longitude=8.6, radius=40.0)

    boundary = boundary_geojson(orbit, clip_fraction=0.5)

    assert boundary["type"] == "FeatureCollection"
    (feature,) = boundary["features"]
    assert feature["geometry"]["type"] == "Polygon"
    (ring,) = feature["geometry"]["coordinates"]
    assert ring[0] == ring[-1]
    assert len(ring) >= 33
    assert boundary_radii(boundary, 50.5, 8.6) == pytest.approx(20.0, abs=0.01)
    longitudes, latitudes = zip(*ring)
    assert (min(longitudes), max(longitudes)) == pytest.approx((8.5997, 8.6003), abs=1e-4)
    assert (min(latitudes), max(latitudes)) == pytest.approx((50.4998, 50.5002), abs=1e-4)
