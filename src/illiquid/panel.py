"""Bond x business-day panel of observed G-spreads, built once per valuation run.

Every trade is converted to a yield-to-maturity with the deterministic pricer and then to
a G-spread (YTM minus the government yield at the bond's remaining tenor that day).
Working in spread space removes the rates component, so a curve rally does not look
like a credit move, and every bond -- whatever its coupon or maturity -- lives on one
comparable scale (basis points).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from illiquid.data.schema import RATING_SCALE, MarketData
from illiquid.pricing import BondBook, BondSpec, DayCount, GovtCurve

DAYS_PER_YEAR = 365.25
MAX_ABS_SPREAD_BPS = 3000.0
# Below ~3 months a price tick of 0.0001 is worth tens of bps of yield, so observed
# spreads there are dominated by rounding/noise; such prints are kept but not used as
# spread observations, and such bonds are flagged out of scope for interval claims.
MIN_OBS_TENOR = 0.25


class MarketPanel:
    def __init__(self, data: MarketData, valuation_date=None):
        self.curve = GovtCurve.from_frame(data.curve)
        self.dates = self.curve.dates
        if valuation_date is None:
            self.val_idx = self.dates.size - 1
        else:
            vi = int(self.curve.date_index(np.datetime64(valuation_date, "D")))
            if vi < 0:
                raise ValueError(f"valuation date {valuation_date} is not a curve date")
            self.val_idx = vi
        self.valuation_date = self.dates[self.val_idx]

        self.bonds = data.bonds.reset_index(drop=True)
        b = self.bonds
        self.book = BondBook(
            BondSpec(
                isin=row.isin,
                coupon=float(row.coupon_pct) / 100.0,
                frequency=int(row.frequency),
                issue_date=np.datetime64(row.issue_date, "D"),
                maturity_date=np.datetime64(row.maturity_date, "D"),
                day_count=DayCount(row.day_count),
            )
            for row in b.itertuples(index=False)
        )
        self.n_bonds = len(b)
        self.issue = b["issue_date"].to_numpy("datetime64[D]")
        self.maturity = b["maturity_date"].to_numpy("datetime64[D]")
        self.rating_ord = b["rating_ord"].to_numpy(np.int64)
        self.n_ratings = len(RATING_SCALE)
        self.sector_names = np.array(sorted(b["sector"].unique()))
        self.sector_code = np.searchsorted(self.sector_names, b["sector"].to_numpy())
        self.issuer_names, self.issuer_code = np.unique(b["issuer"].to_numpy(), return_inverse=True)
        self.coupon_pct = b["coupon_pct"].to_numpy(np.float64)
        self.frequency = b["frequency"].to_numpy(np.int64)
        self.log_size = np.log(b["issue_size_cr"].to_numpy(np.float64))
        self.secured = b["secured"].to_numpy(np.int64)

        # remaining tenor per (day, bond); NaN outside the bond's life
        days_to_mat = (self.maturity[None, :] - self.dates[:, None]).astype(np.int64)
        alive = (self.dates[:, None] >= self.issue[None, :]) & (days_to_mat > 0)
        self.tenor = np.where(alive, days_to_mat / DAYS_PER_YEAR, np.nan)
        self.age = (self.dates[:, None] - self.issue[None, :]).astype(np.int64) / DAYS_PER_YEAR

        self.trades, rejects = self._price_trades(data.trades)
        self.rejects = pd.concat([data.rejects, rejects], ignore_index=True)
        self.spread, self.single, self.n_trades = self._aggregate(self.trades)

    # ------------------------------------------------------------------
    def _price_trades(self, trades: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        t = trades.copy()
        t["date_idx"] = self.curve.date_index(t["trade_date"].to_numpy("datetime64[D]"))
        t["bond_idx"] = t["isin"].map(self.book.index).astype(np.int64)
        t["ytm"] = self.book.ytm_from_clean(
            t["bond_idx"].to_numpy(),
            t["trade_date"].to_numpy("datetime64[D]"),
            t["clean_price"].to_numpy(),
        )
        t["tenor"] = self.tenor[t["date_idx"].to_numpy(), t["bond_idx"].to_numpy()]
        t["govt_yield"] = self.curve.yield_at(t["date_idx"].to_numpy(), t["tenor"].to_numpy())
        t["spread_bps"] = (t["ytm"] - t["govt_yield"]) * 1e4
        bad = ~np.isfinite(t["spread_bps"]) | (t["spread_bps"].abs() > MAX_ABS_SPREAD_BPS)
        rejects = pd.DataFrame(
            {
                "source": "trades",
                "row": t.index[bad].astype(int),
                "isin": t.loc[bad, "isin"],
                "reason": "implausible yield / no solution (bad print?)",
            }
        )
        return t.loc[~bad].reset_index(drop=True), rejects

    def _aggregate(self, t: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Per bond-day: the *median* G-spread (features and training targets -- robust to
        an off-market print, and stops heavily traded bonds dominating peer averages) and
        one *single* print (the first of the day). Calibration must score the same
        quantity the interval claims to cover -- a single executable print -- and a
        median of several prints is less noisy, which would under-size the intervals."""
        n_d = self.dates.size
        spread = np.full((n_d, self.n_bonds), np.nan)
        single = np.full((n_d, self.n_bonds), np.nan)
        counts = np.zeros((n_d, self.n_bonds), dtype=np.int64)
        t = t.loc[t["tenor"] >= MIN_OBS_TENOR]
        if len(t):
            g = t.groupby(["date_idx", "bond_idx"], sort=True)["spread_bps"]
            med = g.median()
            d_i = med.index.get_level_values(0).to_numpy()
            b_i = med.index.get_level_values(1).to_numpy()
            spread[d_i, b_i] = med.to_numpy()
            single[d_i, b_i] = g.first().to_numpy()
            counts[d_i, b_i] = g.size().to_numpy()
        return spread, single, counts
