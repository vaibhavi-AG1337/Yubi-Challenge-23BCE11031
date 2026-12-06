"""Point-in-time, leave-one-out comparable features.

For a query ``(bond b, day d)`` every feature is computed from panel rows strictly before
``d`` (no look-ahead), and every peer statistic excludes bond ``b`` itself (leave-one-out),
so the training target can never leak into its own inputs. An optional *embargo* hides
the bond's own trades from the last ``e`` days: training/calibration on liquid bonds with
the embargo reproduces the information set of a genuinely illiquid bond.

Feature families
----------------
* **anchor** -- "matrix price": mean G-spread of the bond's rating x tenor bucket over the
  last ``level_window`` days, falling back to rating-level then market-level when the
  bucket is thin. The model learns the *residual* over this anchor, so market-wide level
  shifts (which trees cannot extrapolate) are carried by the anchor, not the trees.
* **premia** -- mean residual-over-anchor of the bond's issuer, sector x rating and sector
  peers (``premium_window`` days). Issuer premium = what the market currently charges this
  name, learned from its *other* bonds.
* **own history** -- the bond's own last observed residual (stale but level-adjusted), its
  age in days, and how many trades it has ever had.
* **static** -- rating, tenor, coupon, size, age, security, frequency, sector, curve level.

All aggregations are prefix sums over (day x group) arrays, so building features for N
queries costs O(N x window) after an O(days x bonds) precompute.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from illiquid.panel import MarketPanel

FEATURES = [
    "rating_ord", "tenor", "coupon_pct", "log_size", "age", "secured", "frequency",
    "sector_code", "govt_yield_pct",
    "anchor", "anchor_source", "bucket_n", "rating_level", "rating_n", "mkt_move",
    "issuer_prem", "issuer_n", "secrat_prem", "secrat_n", "sector_prem", "sector_n",
    "own_resid", "own_gap", "own_days", "own_n", "own_mean_resid", "own_mean_n",
]  # fmt: skip
CATEGORICAL = ["sector_code"]
ANCHOR_BUCKET, ANCHOR_RATING, ANCHOR_MARKET, ANCHOR_NONE = 0, 1, 2, 3


@dataclass(frozen=True)
class FeatureConfig:
    level_window: int = 20
    premium_window: int = 60
    own_window: int = 120
    min_support: int = 3
    tenor_edges: tuple[float, ...] = (1.0, 3.0, 5.0, 10.0)


def _prefix(daily: np.ndarray) -> np.ndarray:
    """Prefix sums with a leading zero row: window [a, b) sum = P[b] - P[a]."""
    out = np.zeros((daily.shape[0] + 1, *daily.shape[1:]))
    np.cumsum(daily, axis=0, out=out[1:])
    return out


def _group_daily(values: np.ndarray, mask: np.ndarray, keys: np.ndarray, n_keys: int):
    """Per-day sum and count of ``values`` grouped by integer ``keys`` (both D x B)."""
    n_d = values.shape[0]
    d, b = np.nonzero(mask)
    flat = d * n_keys + keys[d, b]
    s = np.bincount(flat, weights=values[d, b], minlength=n_d * n_keys).reshape(n_d, n_keys)
    c = np.bincount(flat, minlength=n_d * n_keys).reshape(n_d, n_keys).astype(np.float64)
    return s, c


def _safe_mean(s: np.ndarray, c: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0, s / np.maximum(c, 1), np.nan)


class FeatureBuilder:
    def __init__(self, panel: MarketPanel, cfg: FeatureConfig | None = None):
        self.p = panel
        self.cfg = cfg or FeatureConfig()
        p, c = panel, self.cfg
        n_d, n_b = p.spread.shape
        self.n_tb = len(c.tenor_edges) + 1
        V = p.spread
        T = np.isfinite(V)
        self.V, self.T = V, T
        tb = np.searchsorted(np.asarray(c.tenor_edges), np.nan_to_num(p.tenor, nan=0.0), "right")
        self.G = np.where(np.isfinite(p.tenor), p.rating_ord[None, :] * self.n_tb + tb, -1)
        self.n_g = p.n_ratings * self.n_tb
        rating_key = np.broadcast_to(p.rating_ord, (n_d, n_b))
        zero_key = np.zeros((n_d, n_b), dtype=np.int64)

        # level (spread) aggregates
        self.Pb_s, self.Pb_c = map(_prefix, _group_daily(V, T, np.maximum(self.G, 0), self.n_g))
        self.Pr_s, self.Pr_c = map(_prefix, _group_daily(V, T, rating_key, p.n_ratings))
        self.P0_s, self.P0_c = map(_prefix, _group_daily(V, T, zero_key, 1))
        self.Pv = _prefix(np.where(T, V, 0.0))
        self.Pvc = _prefix(T.astype(np.float64))

        # residual-over-anchor panel, then premia aggregates on it
        self.R = self._residual_panel()
        RT = np.isfinite(self.R)
        R0 = np.where(RT, self.R, 0.0)
        issuer_key = np.broadcast_to(p.issuer_code, (n_d, n_b))
        self.n_sec = p.sector_names.size
        secrat_key = np.broadcast_to(p.sector_code * p.n_ratings + p.rating_ord, (n_d, n_b))
        sector_key = np.broadcast_to(p.sector_code, (n_d, n_b))
        self.Pi_s, self.Pi_c = map(_prefix, _group_daily(R0, RT, issuer_key, p.issuer_names.size))
        self.Psr_s, self.Psr_c = map(
            _prefix, _group_daily(R0, RT, secrat_key, self.n_sec * p.n_ratings)
        )
        self.Ps_s, self.Ps_c = map(_prefix, _group_daily(R0, RT, sector_key, self.n_sec))
        self.Pr_own = _prefix(R0)
        self.Prc_own = _prefix(RT.astype(np.float64))

        rows = np.arange(n_d)[:, None]
        self.last_idx = np.maximum.accumulate(np.where(T, rows, -1), axis=0)
        self.cum_n = np.cumsum(T, axis=0)

    # ------------------------------------------------------------------ internals
    def _own_bucket_window(self, b, d_hi, g, window):
        """Own sum/count in rows [d_hi - window, d_hi) restricted to bucket ``g``."""
        rows = d_hi[:, None] - 1 - np.arange(window)[None, :]
        ok = rows >= 0
        rows_c = np.maximum(rows, 0)
        bb = b[:, None]
        m = ok & self.T[rows_c, bb] & (self.G[rows_c, bb] == g[:, None])
        return np.where(m, self.V[rows_c, bb], 0.0).sum(axis=1), m.sum(axis=1).astype(float)

    def _levels(self, b, d_hi, window, g):
        """LOO bucket ``g`` / rating / market mean over rows [d_hi - window, d_hi)."""
        p = self.p
        lo = np.maximum(d_hi - window, 0)
        g_c = np.maximum(g, 0)
        own_bs, own_bc = self._own_bucket_window(b, d_hi, g, window)
        bs = self.Pb_s[d_hi, g_c] - self.Pb_s[lo, g_c] - own_bs
        bc = self.Pb_c[d_hi, g_c] - self.Pb_c[lo, g_c] - own_bc
        own_s = self.Pv[d_hi, b] - self.Pv[lo, b]
        own_c = self.Pvc[d_hi, b] - self.Pvc[lo, b]
        r = p.rating_ord[b]
        rs = self.Pr_s[d_hi, r] - self.Pr_s[lo, r] - own_s
        rc = self.Pr_c[d_hi, r] - self.Pr_c[lo, r] - own_c
        ms = self.P0_s[d_hi, 0] - self.P0_s[lo, 0] - own_s
        mc = self.P0_c[d_hi, 0] - self.P0_c[lo, 0] - own_c
        return _safe_mean(bs, bc), bc, _safe_mean(rs, rc), rc, _safe_mean(ms, mc), mc

    def _anchor(self, bucket, bucket_n, rating, rating_n, market, market_n):
        k = self.cfg.min_support
        src = np.select(
            [bucket_n >= k, rating_n >= k, market_n >= 1],
            [ANCHOR_BUCKET, ANCHOR_RATING, ANCHOR_MARKET],
            ANCHOR_NONE,
        )
        anchor = np.select([src == 0, src == 1, src == 2], [bucket, rating, market], np.nan)
        return anchor, src

    def _residual_panel(self) -> np.ndarray:
        """R[d,b] = observed spread minus the LOO anchor over the window *ending at d*."""
        d, b = np.nonzero(self.T)
        R = np.full(self.V.shape, np.nan)
        if d.size:
            levels = self._levels(b, d + 1, self.cfg.level_window, self.G[d, b])
            anchor, _ = self._anchor(*levels)
            R[d, b] = self.V[d, b] - anchor
        return R

    @staticmethod
    def _loo_premium(P_s, P_c, key, own_s, own_c, lo, hi):
        s = P_s[hi, key] - P_s[lo, key] - own_s
        c = P_c[hi, key] - P_c[lo, key] - own_c
        return _safe_mean(s, c), c

    # ------------------------------------------------------------------ public
    def build(self, bond_idx, day_idx, embargo=0) -> pd.DataFrame:
        """Feature rows for queries (bond, day) using only data from days < ``day``."""
        p, c = self.p, self.cfg
        b = np.asarray(bond_idx, dtype=np.int64)
        d = np.asarray(day_idx, dtype=np.int64)
        e = np.broadcast_to(np.asarray(embargo, dtype=np.int64), b.shape)
        if np.any(self.G[d, b] < 0):
            raise ValueError("query on a day the bond is not alive")

        g = self.G[d, b]
        levels = self._levels(b, d, c.level_window, g)
        _, bucket_n, rating, rating_n, _, _ = levels
        anchor, src = self._anchor(*levels)
        prev_rating = self._levels(b, np.maximum(d - c.level_window, 0), c.level_window, g)[2]

        lo = np.maximum(d - c.premium_window, 0)
        own_rs = self.Pr_own[d, b] - self.Pr_own[lo, b]
        own_rc = self.Prc_own[d, b] - self.Prc_own[lo, b]
        iss = p.issuer_code[b]
        sr = p.sector_code[b] * p.n_ratings + p.rating_ord[b]
        sec = p.sector_code[b]
        issuer_prem, issuer_n = self._loo_premium(self.Pi_s, self.Pi_c, iss, own_rs, own_rc, lo, d)
        secrat_prem, secrat_n = self._loo_premium(self.Psr_s, self.Psr_c, sr, own_rs, own_rc, lo, d)
        sector_prem, sector_n = self._loo_premium(self.Ps_s, self.Ps_c, sec, own_rs, own_rc, lo, d)

        ref = d - 1 - e
        has_ref = ref >= 0
        li = np.where(has_ref, self.last_idx[np.maximum(ref, 0), b], -1)
        has_own = li >= 0
        li_c = np.maximum(li, 0)
        own_resid = np.where(has_own, self.R[li_c, b], np.nan)
        own_gap = np.where(has_own, self.V[li_c, b] - anchor, np.nan)
        own_days = np.where(has_own, d - li, np.nan)
        own_n = np.where(has_ref, self.cum_n[np.maximum(ref, 0), b], 0)
        # mean own residual over the window ending at ref (inclusive): de-noised premium
        hi_o = np.maximum(ref + 1, 0)
        lo_o = np.maximum(hi_o - c.own_window, 0)
        own_ms = self.Pr_own[hi_o, b] - self.Pr_own[lo_o, b]
        own_mc = self.Prc_own[hi_o, b] - self.Prc_own[lo_o, b]

        tenor = p.tenor[d, b]
        return pd.DataFrame(
            {
                "bond_idx": b,
                "day_idx": d,
                "rating_ord": p.rating_ord[b],
                "tenor": tenor,
                "coupon_pct": p.coupon_pct[b],
                "log_size": p.log_size[b],
                "age": p.age[d, b],
                "secured": p.secured[b],
                "frequency": p.frequency[b],
                "sector_code": p.sector_code[b],
                "govt_yield_pct": p.curve.yield_at(d, tenor) * 100,
                "anchor": anchor,
                "anchor_source": src,
                "bucket_n": bucket_n,
                "rating_level": rating,
                "rating_n": rating_n,
                "mkt_move": rating - prev_rating,
                "issuer_prem": issuer_prem,
                "issuer_n": issuer_n,
                "secrat_prem": secrat_prem,
                "secrat_n": secrat_n,
                "sector_prem": sector_prem,
                "sector_n": sector_n,
                "own_resid": own_resid,
                "own_gap": own_gap,
                "own_days": own_days,
                "own_n": own_n,
                "own_mean_resid": _safe_mean(own_ms, own_mc),
                "own_mean_n": own_mc,
            }
        )

    def observed(self, bond_idx, day_idx) -> np.ndarray:
        """Observed (median) G-spread for traded (bond, day) pairs."""
        return self.V[np.asarray(day_idx), np.asarray(bond_idx)]

    def observed_single(self, bond_idx, day_idx) -> np.ndarray:
        """One single executable print's G-spread for traded (bond, day) pairs."""
        return self.p.single[np.asarray(day_idx), np.asarray(bond_idx)]
