"""NASA POWER meteorology grid (MERRA-2): 0.5 deg lat x 0.625 deg lon, cell centers on multiples.

Verified against the live API on 2026-11-14: (25.26,-101.55) returns the same series and elevation
as the center (25.5,-101.25); points across lat 25.25 or lon -100.9375 / -101.5625 return another cell.
Note: ALLSKY_SFC_SW_DWN comes from a coarser 1 deg grid (SYN1DEG), served for the same point.
"""
from __future__ import annotations

import math

LAT_STEP = 0.5
LON_STEP = 0.625


def power_cell(lat: float, lon: float) -> tuple[float, float]:
    """(lat, lon) of the center of the POWER/MERRA-2 cell that contains the point."""
    plat = math.floor(lat / LAT_STEP + 0.5) * LAT_STEP
    plon = math.floor(lon / LON_STEP + 0.5) * LON_STEP
    return round(plat, 4), round(plon, 4)


def power_key(plat: float, plon: float) -> str:
    return f"lat{plat:+08.3f}_lon{plon:+09.3f}"
