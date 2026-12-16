import numpy as np
import pytest

from realityforge.geometry import Z_UP_TO_Y_UP, LocalPlane, fit_circle, utm_from_latlon


def test_z_up_to_y_up_maps_a_known_point():
    # A point 5 up (Z) and 2 forward (Y) in a Z-up frame is 5 up (Y) and 2 back (-Z) in Y-up.
    point = np.array([1.0, 2.0, 5.0, 1.0])

    rotated = Z_UP_TO_Y_UP @ point

    assert rotated.tolist() == [1.0, 5.0, -2.0, 1.0]


def circle_points(centre, radius, start_deg, end_deg, count):
    angles = np.radians(np.linspace(start_deg, end_deg, count, endpoint=False))
    return np.column_stack(
        [centre[0] + radius * np.cos(angles), centre[1] + radius * np.sin(angles)]
    )


def test_circle_fit_recovers_centre_and_radius_from_points_on_a_circle():
    points = circle_points((12.0, -7.0), 40.0, 0, 360, 36)

    centre, radius = fit_circle(points)

    assert centre == pytest.approx((12.0, -7.0))
    assert radius == pytest.approx(40.0)


def test_circle_fit_tolerates_metre_scale_noise():
    rng = np.random.default_rng(7)
    points = circle_points((12.0, -7.0), 40.0, 0, 360, 100) + rng.normal(0.0, 1.0, (100, 2))

    centre, radius = fit_circle(points)

    assert centre == pytest.approx((12.0, -7.0), abs=0.5)
    assert radius == pytest.approx(40.0, abs=0.5)


def test_circle_fit_recovers_the_circle_from_a_quarter_arc():
    points = circle_points((12.0, -7.0), 40.0, 30, 120, 20)

    centre, radius = fit_circle(points)

    assert centre == pytest.approx((12.0, -7.0))
    assert radius == pytest.approx(40.0)


def test_local_plane_measures_metres_north_and_east_of_its_origin():
    # At 50°N one degree of latitude is 111.23 km and one degree of longitude 71.70 km.
    plane = LocalPlane(latitude=50.0, longitude=8.0)

    east, north = plane.project(latitude=50.001, longitude=8.001)

    assert east == pytest.approx(71.70, abs=0.05)
    assert north == pytest.approx(111.23, abs=0.05)


def test_local_plane_round_trips_back_to_latitude_and_longitude():
    plane = LocalPlane(latitude=50.0, longitude=8.0)

    latitude, longitude = plane.unproject(east=-250.0, north=400.0)

    assert plane.project(latitude, longitude) == pytest.approx((-250.0, 400.0), abs=1e-6)
    assert (latitude, longitude) == pytest.approx((50.0035960, 7.9965131), abs=1e-6)


def test_utm_matches_a_published_reference_in_the_northern_hemisphere():
    # utm.from_latlon(51.2, 7.5) == (395201.31, 5673135.24, 32, 'U')
    easting, northing = utm_from_latlon(51.2, 7.5, zone=32, northern=True)

    assert easting == pytest.approx(395201.31, abs=0.01)
    assert northing == pytest.approx(5673135.24, abs=0.01)


def test_utm_adds_the_false_northing_in_the_southern_hemisphere():
    # utm.from_latlon(-33.8688, 151.2093) == (334368.63, 6250948.35, 56, 'H')
    easting, northing = utm_from_latlon(-33.8688, 151.2093, zone=56, northern=False)

    assert easting == pytest.approx(334368.63, abs=0.01)
    assert northing == pytest.approx(6250948.35, abs=0.01)
