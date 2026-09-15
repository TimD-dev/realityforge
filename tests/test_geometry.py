import numpy as np

from realityforge.geometry import Z_UP_TO_Y_UP


def test_z_up_to_y_up_maps_a_known_point():
    # A point 5 up (Z) and 2 forward (Y) in a Z-up frame is 5 up (Y) and 2 back (-Z) in Y-up.
    point = np.array([1.0, 2.0, 5.0, 1.0])

    rotated = Z_UP_TO_Y_UP @ point

    assert rotated.tolist() == [1.0, 5.0, -2.0, 1.0]
