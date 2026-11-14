# SPDX-License-Identifier: Apache-2.0
"""Raten mit Intervall. Nur Standardbibliothek."""

from __future__ import annotations

import math
from statistics import NormalDist

Z95 = NormalDist().inv_cdf(0.975)


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson-Intervall für einen Anteil k/n (0 ≤ k ≤ n, n > 0)."""
    if n <= 0 or k < 0 or k > n:
        raise ValueError(f"ungültig: k={k}, n={n}")
    p = k / n
    z2 = z * z
    nenner = 1 + z2 / n
    mitte = (p + z2 / (2 * n)) / nenner
    halb = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / nenner
    return max(0.0, mitte - halb), min(1.0, mitte + halb)
