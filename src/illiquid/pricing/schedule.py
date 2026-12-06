"""Coupon schedule generation (unadjusted dates, backward from maturity)."""

from __future__ import annotations

import numpy as np

from illiquid.pricing.daycount import to_dates, ymd

VALID_FREQUENCIES = (0, 1, 2, 4, 12)


def is_month_end(d) -> np.ndarray:
    d = to_dates(d)
    return (d + np.timedelta64(1, "D")).astype("datetime64[M]") != d.astype("datetime64[M]")


def add_months(d, months, *, end_of_month: bool = False) -> np.ndarray:
    """Add calendar months, clamping to month end (31 Jan + 1M = 28/29 Feb).

    With ``end_of_month`` the result is always the last day of the target month, which is
    the standard EOM roll rule for bonds whose maturity falls on a month end.
    """
    d = to_dates(d)
    _, _, day = ymd(d)
    target = d.astype("datetime64[M]") + np.asarray(months).astype("timedelta64[M]")
    first = target.astype("datetime64[D]")
    next_first = (target + np.timedelta64(1, "M")).astype("datetime64[D]")
    days_in_month = (next_first - first).astype(np.int64)
    dom = days_in_month if end_of_month else np.minimum(day, days_in_month)
    return first + (dom - 1).astype("timedelta64[D]")


def coupon_schedule(issue, maturity, frequency: int) -> np.ndarray:
    """Period boundaries ``[d0, d1, ..., dn]`` with ``d0 <= issue < d1`` and ``dn = maturity``.

    Dates are rolled backward from maturity, so any irregularity is a *short first
    period* (the industry default). ``d0`` is the notional start of the first period; when
    ``d0 < issue`` the first coupon is a short stub accruing from ``issue``. A zero-coupon
    bond (``frequency == 0``) returns ``[issue, maturity]``.
    """
    issue = to_dates(issue)
    maturity = to_dates(maturity)
    if frequency not in VALID_FREQUENCIES:
        raise ValueError(f"frequency must be one of {VALID_FREQUENCIES}, got {frequency}")
    if not maturity > issue:
        raise ValueError("maturity must be after issue")
    if frequency == 0:
        return np.array([issue, maturity], dtype="datetime64[D]")
    step = 12 // frequency
    span_months = (maturity.astype("datetime64[M]") - issue.astype("datetime64[M]")).astype(
        np.int64
    )
    n_max = span_months // step + 2
    offsets = -step * np.arange(n_max)
    dates = add_months(maturity, offsets, end_of_month=bool(is_month_end(maturity)))
    # dates are descending: keep everything after issue, plus the first date on/before issue
    after = dates[dates > issue]
    first = dates[dates <= issue][:1]
    if first.size == 0:  # pragma: no cover - n_max always reaches past issue
        raise RuntimeError("schedule generation did not reach the issue date")
    return np.concatenate([first, after[::-1]])
