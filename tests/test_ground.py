import pytest

from realityforge.ground import ground_level


def test_ground_level_is_the_band_holding_the_most_footprint():
    # A 400 m² ground at height 0, an 800 m² vertical curtain below it with no footprint, a 4 m² roof at 4.
    heights = [0.0, -5.0, 4.0]
    footprints = [400.0, 0.0, 4.0]

    assert ground_level(heights, footprints) == pytest.approx(0.0)


def test_ground_level_is_the_height_of_the_ground_not_the_edge_of_its_band():
    # A flat ground at 0.3 m must come out at 0.3, not at the 0.0 edge of the band that holds it.
    heights = [0.3, 0.3, 4.0]
    footprints = [100.0, 100.0, 1.0]

    assert ground_level(heights, footprints) == pytest.approx(0.3)


def test_ground_level_weights_the_faces_in_the_band_by_their_footprint():
    # Ground undulating inside one band: the big faces pull the level towards their height.
    heights = [0.1, 0.2, 0.4, 3.0]
    footprints = [1.0, 1.0, 2.0, 0.5]

    assert ground_level(heights, footprints) == pytest.approx(0.275)


def test_ground_level_picks_the_lower_of_two_equal_bands():
    # A closed box: its top and bottom have the same footprint; the bottom is the ground.
    heights = [5.0, 7.0, 9.0]
    footprints = [6.0, 0.0, 6.0]

    assert ground_level(heights, footprints) == pytest.approx(5.0)


def test_ground_level_of_a_surface_with_no_horizontal_face_is_its_lowest_band():
    # Nothing but walls: no band holds any footprint, so the lowest band wins on the tie.
    heights = [1.2, 2.5, 4.0]
    footprints = [0.0, 0.0, 0.0]

    assert ground_level(heights, footprints) == pytest.approx(1.2)
