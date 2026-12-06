"""Government (risk-free benchmark) curve: per-date yields on a tenor grid.

Corporate bonds are quoted as a *G-spread*: bond YTM minus the government yield at the
same remaining maturity. Interpolation is linear in tenor with flat extrapolation, which is
monotone, local and cannot overshoot (unlike a cubic spline on sparse tenors).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


class GovtCurve:
    def __init__(self, dates: np.ndarray, tenors: np.ndarray, yields: np.ndarray):
        dates = np.asarray(dates, dtype="datetime64[D]")
        tenors = np.asarray(tenors, dtype=np.float64)
        yields = np.asarray(yields, dtype=np.float64)
        if yields.shape != (dates.size, tenors.size):
            raise ValueError("yields must be (n_dates, n_tenors)")
        if tenors.size < 2 or np.any(np.diff(tenors) <= 0):
            raise ValueError("need >= 2 strictly increasing tenors")
        if np.any(np.diff(dates.astype(np.int64)) <= 0):
            raise ValueError("curve dates must be strictly increasing")
        if not np.isfinite(yields).all():
            raise ValueError("curve contains non-finite yields")
        self.dates, self.tenors, self.yields = dates, tenors, yields

    @classmethod
    def from_frame(cls, df: pd.DataFrame) -> GovtCurve:
        """Build from long format (date, tenor_years, yield_pct).

        Dates may quote different tenor sets: each date's row is interpolated onto the
        union grid using only that date's own points.
        """
        grid = np.sort(df["tenor_years"].unique().astype(np.float64))
        dates, rows = [], []
        for date, g in df.sort_values(["date", "tenor_years"]).groupby("date", sort=True):
            t = g["tenor_years"].to_numpy(np.float64)
            y = g["yield_pct"].to_numpy(np.float64) / 100.0
            dates.append(np.datetime64(date, "D"))
            rows.append(np.interp(grid, t, y))
        return cls(np.array(dates, dtype="datetime64[D]"), grid, np.vstack(rows))

    def date_index(self, dates) -> np.ndarray:
        """Position of each date in the curve calendar, -1 where the date is absent."""
        dates = np.asarray(dates, dtype="datetime64[D]")
        pos = np.searchsorted(self.dates, dates)
        pos_c = np.minimum(pos, self.dates.size - 1)
        return np.where(self.dates[pos_c] == dates, pos_c, -1)

    def yield_at(self, date_idx, tenor) -> np.ndarray:
        """Interpolated government yield (decimal) for (date index, tenor in years) pairs."""
        date_idx = np.asarray(date_idx, dtype=np.int64)
        t = np.clip(np.asarray(tenor, dtype=np.float64), self.tenors[0], self.tenors[-1])
        j = np.clip(np.searchsorted(self.tenors, t, side="right") - 1, 0, self.tenors.size - 2)
        t0, t1 = self.tenors[j], self.tenors[j + 1]
        w = (t - t0) / (t1 - t0)
        y = self.yields[date_idx, j] * (1.0 - w) + self.yields[date_idx, j + 1] * w
        return np.where(np.isnan(np.asarray(tenor, dtype=np.float64)), np.nan, y)


def nelson_siegel(tenor, beta0, beta1, beta2, tau) -> np.ndarray:
    """Nelson-Siegel yield curve; broadcasts parameters against tenors."""
    x = np.maximum(np.asarray(tenor, dtype=np.float64), 1e-6) / tau
    slope = (1.0 - np.exp(-x)) / x
    return beta0 + beta1 * slope + beta2 * (slope - np.exp(-x))
