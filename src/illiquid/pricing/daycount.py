"""Day-count conventions, vectorised over ``numpy.datetime64[D]`` arrays.

All functions take ``start``/``end`` arrays (broadcastable) and return year fractions
as ``float64``. ACT/ACT-ICMA additionally needs the reference coupon period and the
coupon frequency, because its denominator is ``frequency x days-in-reference-period``.
"""

from __future__ import annotations

import re
from enum import StrEnum

import numpy as np

_DAY = np.timedelta64(1, "D")


class DayCount(StrEnum):
    ACT_365F = "ACT/365F"
    ACT_360 = "ACT/360"
    ACT_ACT_ISDA = "ACT/ACT-ISDA"
    ACT_ACT_ICMA = "ACT/ACT-ICMA"
    THIRTY_360 = "30/360"
    THIRTY_E_360 = "30E/360"

    @classmethod
    def parse(cls, raw: str) -> DayCount:
        """Parse common market spellings; raises ``ValueError`` on anything unknown."""
        key = re.sub(r"[\s_]+", "", str(raw).upper()).replace("ACTUAL", "ACT")
        aliases = {
            "ACT/365F": cls.ACT_365F,
            "ACT/365": cls.ACT_365F,
            "ACT/365FIXED": cls.ACT_365F,
            "A/365F": cls.ACT_365F,
            "ACT/360": cls.ACT_360,
            "A/360": cls.ACT_360,
            "ACT/ACT-ISDA": cls.ACT_ACT_ISDA,
            "ACT/ACTISDA": cls.ACT_ACT_ISDA,
            "ACT/ACT": cls.ACT_ACT_ICMA,  # bond-market default meaning of ACT/ACT
            "ACT/ACT-ICMA": cls.ACT_ACT_ICMA,
            "ACT/ACTICMA": cls.ACT_ACT_ICMA,
            "30/360": cls.THIRTY_360,
            "30/360BONDBASIS": cls.THIRTY_360,
            "30U/360": cls.THIRTY_360,
            "30E/360": cls.THIRTY_E_360,
            "30/360EUROBOND": cls.THIRTY_E_360,
        }
        if key not in aliases:
            raise ValueError(f"unknown day-count convention: {raw!r}")
        return aliases[key]


def to_dates(x) -> np.ndarray:
    """Coerce scalars / sequences / pandas objects to ``datetime64[D]``."""
    return np.asarray(x, dtype="datetime64[D]")


def is_leap(year: np.ndarray) -> np.ndarray:
    year = np.asarray(year)
    return ((year % 4 == 0) & (year % 100 != 0)) | (year % 400 == 0)


def ymd(d: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split ``datetime64[D]`` into integer (year, month, day) arrays."""
    d = to_dates(d)
    months = d.astype("datetime64[M]")
    year = months.astype("datetime64[Y]").astype(np.int64) + 1970
    month = months.astype(np.int64) % 12 + 1
    day = (d - months.astype("datetime64[D]")).astype(np.int64) + 1
    return year, month, day


def days_between(start, end) -> np.ndarray:
    return ((to_dates(end) - to_dates(start)) / _DAY).astype(np.float64)


def _thirty_360(start, end, *, european: bool) -> np.ndarray:
    y1, m1, d1 = ymd(start)
    y2, m2, d2 = ymd(end)
    d1 = np.minimum(d1, 30)
    # Bond basis (ISDA 4.16(f)): D2=31 becomes 30 only if D1 is (after adjustment) 30.
    d2 = np.minimum(d2, 30) if european else np.where((d2 == 31) & (d1 == 30), 30, d2)
    return (360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)) / 360.0


def _act_act_isda(start, end) -> np.ndarray:
    start, end = np.broadcast_arrays(to_dates(start), to_dates(end))
    y1, _, _ = ymd(start)
    y2, _, _ = ymd(end)
    jan1_next = (y1 + 1 - 1970).astype("datetime64[Y]").astype("datetime64[D]")
    jan1_end = (y2 - 1970).astype("datetime64[Y]").astype("datetime64[D]")
    diy1 = np.where(is_leap(y1), 366.0, 365.0)
    diy2 = np.where(is_leap(y2), 366.0, 365.0)
    return (
        days_between(start, jan1_next) / diy1 + (y2 - y1 - 1) + days_between(jan1_end, end) / diy2
    )


def year_fraction(
    start,
    end,
    convention: DayCount,
    *,
    ref_start=None,
    ref_end=None,
    frequency: int | None = None,
) -> np.ndarray:
    """Year fraction between ``start`` and ``end`` under ``convention``.

    ``ref_start``/``ref_end``/``frequency`` describe the regular coupon period and are
    required (only) for ACT/ACT-ICMA.
    """
    match convention:
        case DayCount.ACT_365F:
            return days_between(start, end) / 365.0
        case DayCount.ACT_360:
            return days_between(start, end) / 360.0
        case DayCount.THIRTY_360:
            return _thirty_360(start, end, european=False)
        case DayCount.THIRTY_E_360:
            return _thirty_360(start, end, european=True)
        case DayCount.ACT_ACT_ISDA:
            return _act_act_isda(start, end)
        case DayCount.ACT_ACT_ICMA:
            if ref_start is None or ref_end is None or not frequency:
                raise ValueError("ACT/ACT-ICMA needs the reference period and frequency")
            return days_between(start, end) / (frequency * days_between(ref_start, ref_end))
    raise ValueError(f"unsupported convention {convention!r}")  # pragma: no cover
