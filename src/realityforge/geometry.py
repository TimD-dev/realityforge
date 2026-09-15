"""Pure geometry helpers."""

from __future__ import annotations

import numpy as np

# Rotation about X that maps a Z-up frame to a Y-up frame: (x, y, z) -> (x, z, -y).
Z_UP_TO_Y_UP = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, -1.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
)
