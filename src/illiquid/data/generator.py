"""Synthetic corporate-bond market with a *known* hidden fair value for every bond-day.

Real illiquid bonds have no observable true price -- that is the whole problem -- so model
accuracy and interval coverage can only be measured exactly in a world where the truth is
known. The generator is deliberately a *different function family* from the model
(explicit parametric spread surface + latent random effects + random walks, versus
gradient-boosted trees over market-derived features), and ships several variants so the
model is never tuned to one data-generating process.

Fair G-spread of bond b (issuer i, rating r, sector s) on day d, in basis points::

    s = base_r + slope_r * shape(T) + sector_s + issuer_i(d) + idio_b
        + liquidity(size_b, age_bd) + secured_b + beta_r * M(d)    [+ variant terms]

where ``issuer_i(d)`` is a persistent effect plus a random walk (so stale information
decays), ``M(d)`` is a market-wide credit factor, and variants add nonlinear interactions,
heavy-tailed / contaminated prints, or a sector credit event (IL&FS-style stress).
Fair YTM = government yield at the bond's remaining tenor + s / 1e4.

Observed trades = fair yield +/- half bid-ask +/- execution noise (noisier for small
"retail" sizes and weaker credits), occasionally corrupted by a fat-finger print.
Trade arrival is Poisson with a heavy-tailed (log-normal) per-bond intensity, so most
bonds trade rarely -- like the Indian corporate bond market.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from illiquid.data.schema import RATING_SCALE
from illiquid.pricing import BondBook, BondSpec, DayCount, GovtCurve, add_months, nelson_siegel

SECTORS = ("PSU", "Banking", "NBFC", "Infrastructure", "Power", "Manufacturing", "Telecom",
           "Real Estate")  # fmt: skip
SECTOR_PROB = np.array([0.14, 0.12, 0.22, 0.12, 0.10, 0.16, 0.05, 0.09])
SECTOR_TILT = np.array([-2.0, -1.0, 0.6, 0.4, 0.0, 0.3, 0.8, 1.5])  # >0: weaker credits
SECTOR_SPREAD = np.array([-15.0, -8.0, 20.0, 12.0, 5.0, 0.0, 15.0, 40.0])
N_RATINGS = 10  # AAA .. BBB-
RATING_PROB = np.array([0.28, 0.14, 0.13, 0.10, 0.09, 0.08, 0.06, 0.05, 0.04, 0.03])
BASE_3Y = np.array([55, 80, 105, 135, 175, 220, 270, 330, 400, 480], dtype=float)
TENOR_GRID = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 14, 20, 30], dtype=float)
TENOR_AT_ISSUE = np.array([1, 2, 3, 5, 7, 10, 15])
TENOR_AT_ISSUE_P = np.array([0.05, 0.12, 0.25, 0.30, 0.12, 0.12, 0.04])
FREQS = np.array([1, 2, 4, 12, 0])
FREQ_P = np.array([0.65, 0.20, 0.07, 0.04, 0.04])
DAYCOUNTS = (DayCount.ACT_365F, DayCount.ACT_ACT_ISDA, DayCount.ACT_ACT_ICMA, DayCount.THIRTY_360)
DAYCOUNT_P = np.array([0.55, 0.20, 0.10, 0.15])


@dataclass(frozen=True)
class MarketConfig:
    seed: int = 42
    n_issuers: int = 300
    extra_bonds_per_issuer: float = 4.5  # Poisson mean of bonds beyond an issuer's first
    n_days: int = 260
    start_date: str = "2025-11-03"
    intensity_median: float = 0.03  # trades per day for the median bond
    intensity_sigma: float = 1.3  # log-normal dispersion of trade intensity
    noise_df: float = 0.0  # 0 -> Gaussian execution noise, >2 -> Student-t(df)
    bad_print_prob: float = 0.005
    nonlinear: bool = False
    stress: bool = False
    stress_sector: str = "NBFC"
    stress_day_frac: float = 0.8


VARIANTS: dict[str, dict] = {
    "baseline": {},
    "nonlinear": {"nonlinear": True},
    "heavy_tail": {"noise_df": 2.5, "bad_print_prob": 0.03},
    "stress": {"stress": True},
}


def make_config(variant: str = "baseline", seed: int = 42, **overrides) -> MarketConfig:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}; choose from {sorted(VARIANTS)}")
    return replace(MarketConfig(seed=seed), **{**VARIANTS[variant], **overrides})


@dataclass
class SyntheticMarket:
    bonds: pd.DataFrame
    trades: pd.DataFrame
    curve: pd.DataFrame
    truth: pd.DataFrame
    config: MarketConfig

    def save(self, directory: str | Path) -> Path:
        out = Path(directory)
        out.mkdir(parents=True, exist_ok=True)
        self.bonds.to_csv(out / "bonds.csv", index=False)
        self.trades.to_csv(out / "trades.csv", index=False)
        self.curve.to_csv(out / "curve.csv", index=False)
        self.truth.to_csv(out / "truth.csv", index=False)
        (out / "generator_config.json").write_text(json.dumps(asdict(self.config), indent=2))
        return out


def _business_days(start: str, n: int) -> np.ndarray:
    first = np.busday_offset(np.datetime64(start, "D"), 0, roll="forward")
    return np.busday_offset(first, np.arange(n), roll="forward").astype("datetime64[D]")


def _curve_paths(rng: np.random.Generator, n_days: int) -> np.ndarray:
    """Daily Nelson-Siegel parameters (beta0, beta1, beta2) as mean-reverting AR(1)s."""
    mean = np.array([0.069, -0.015, 0.005])
    vol = np.array([0.00025, 0.0003, 0.0004])
    phi = 0.995
    out = np.empty((n_days, 3))
    out[0] = mean + rng.normal(0, 0.002, 3)
    for t in range(1, n_days):
        out[t] = mean + phi * (out[t - 1] - mean) + rng.normal(0, vol)
    return out


def generate_market(cfg: MarketConfig) -> SyntheticMarket:
    rng = np.random.default_rng(cfg.seed)
    dates = _business_days(cfg.start_date, cfg.n_days)
    n_d = dates.size
    val = n_d - 1  # valuation day: curve observed, no trades yet
    tau = 1.8

    # ---------------------------------------------------------------- govt curve
    betas = _curve_paths(rng, n_d)
    grid = nelson_siegel(TENOR_GRID[None, :], betas[:, :1], betas[:, 1:2], betas[:, 2:], tau)
    curve = pd.DataFrame(
        {
            "date": np.repeat(dates, TENOR_GRID.size),
            "tenor_years": np.tile(TENOR_GRID, n_d),
            "yield_pct": np.round(grid.ravel() * 100, 4),
        }
    )

    # ---------------------------------------------------------------- issuers
    n_i = cfg.n_issuers
    sector = rng.choice(len(SECTORS), size=n_i, p=SECTOR_PROB)
    r_grid = np.arange(N_RATINGS)
    logits = np.log(RATING_PROB)[None, :] + 0.35 * SECTOR_TILT[sector][:, None] * r_grid[None, :]
    probs = np.exp(logits - logits.max(axis=1, keepdims=True))
    probs /= probs.sum(axis=1, keepdims=True)
    rating = (probs.cumsum(axis=1) > rng.random(n_i)[:, None]).argmax(axis=1)
    iss_sigma = 8.0 + 0.12 * BASE_3Y[rating]
    iss_level = rng.normal(0.0, iss_sigma)
    rw_vol = np.broadcast_to(0.4 + 0.08 * rating, (n_d, n_i)).copy()
    stress_sector = SECTORS.index(cfg.stress_sector)
    t_s = int(cfg.stress_day_frac * n_d)
    if cfg.stress:
        rw_vol[t_s:, sector == stress_sector] *= 2.5
    iss_path = iss_level[None, :] + np.cumsum(rng.normal(0.0, 1.0, (n_d, n_i)) * rw_vol, axis=0)

    # ---------------------------------------------------------------- bonds
    n_per = 1 + rng.poisson(cfg.extra_bonds_per_issuer, n_i)
    issuer_of = np.repeat(np.arange(n_i), n_per)
    n_b = issuer_of.size
    r_b = rating[issuer_of]
    s_b = sector[issuer_of]
    tenor0 = rng.choice(TENOR_AT_ISSUE, size=n_b, p=TENOR_AT_ISSUE_P)
    age_at_val = rng.uniform(0.0, tenor0 + 0.5) * 365.25
    issue = dates[val] - np.round(age_at_val).astype("timedelta64[D]")
    maturity = add_months(issue, 12 * tenor0)
    freq = rng.choice(FREQS, size=n_b, p=FREQ_P)
    dc_idx = rng.choice(len(DAYCOUNTS), size=n_b, p=DAYCOUNT_P)
    size = np.maximum(10.0, np.round(np.exp(rng.normal(np.log(300.0), 1.0, n_b)) / 5) * 5)
    secured = (rng.random(n_b) < np.where(np.isin(s_b, [2, 7]), 0.7, 0.4)).astype(np.int8)
    idio = rng.normal(0.0, 5.0 + 0.02 * BASE_3Y[r_b])

    # ---------------------------------------------------------------- fair spreads (D x B)
    days_to_mat = (maturity[None, :] - dates[:, None]).astype(np.int64)
    tenor = days_to_mat / 365.25
    age = (dates[:, None] - issue[None, :]).astype(np.int64) / 365.25
    alive = (age >= 0) & (days_to_mat > 0)
    t_pos = np.maximum(tenor, 1.0 / 365.25)
    mkt = np.cumsum(rng.normal(0.0, 0.7, n_d))

    def structural(t: np.ndarray, age_y: np.ndarray, issuer_eff: np.ndarray) -> np.ndarray:
        slope = 4.0 + 2.5 * r_b
        sp = (
            BASE_3Y[r_b]
            + slope * 4.0 * np.log((t + 1.0) / 4.0)
            + SECTOR_SPREAD[s_b]
            + issuer_eff
            + idio
            + 10.0 * np.maximum(0.0, np.log(400.0 / size))
            + 3.0 * np.maximum(age_y, 0.0)
            - 10.0 * secured
        )
        if cfg.nonlinear:
            steep = np.isin(s_b, [2, 7])  # NBFC, Real Estate: steeper credit curves
            sp = sp + 35.0 * (r_b >= 6) + 1.5 * r_b**2
            sp = sp + steep * 3.0 * t * (1.0 + r_b / 4.0)
            sp = sp + 20.0 * (r_b / 9.0) * np.maximum(0.0, np.log(300.0 / size))
        return sp

    spread = structural(t_pos, age, iss_path[:, issuer_of]) + (1.0 + r_b / 3.0) * mkt[:, None]
    if cfg.stress:
        decay = np.where(np.arange(n_d) >= t_s, np.exp(-(np.arange(n_d) - t_s) / 120.0), 0.0)
        hit = s_b == stress_sector
        spread = spread + decay[:, None] * (hit * (60.0 + 25.0 * r_b))[None, :]
        spread = spread + 12.0 * (np.arange(n_d) >= t_s)[:, None]
    spread = np.maximum(spread, 5.0)
    # Spreads are defined against the *published* curve (rounded grid, linearly
    # interpolated) -- exactly the market convention the valuation engine uses -- not the
    # latent Nelson-Siegel function, so truth and model measure G-spread identically.
    published = GovtCurve.from_frame(curve)
    govt = published.yield_at(np.arange(n_d)[:, None], t_pos)
    fair_y = govt + spread / 1e4

    # coupon: fair yield at issue under day-0 conditions, plus a random rate-regime drift
    g_issue = nelson_siegel(tenor0.astype(float), *betas[0], tau)
    s_issue = structural(tenor0.astype(float), np.zeros(n_b), iss_level[issuer_of])
    cpn = g_issue + s_issue / 1e4 + rng.normal(0.0, 0.003, n_b)
    cpn = np.where(freq == 0, 0.0, np.clip(np.round(cpn * 1e4) / 1e4, 0.005, 0.30))

    isins = np.array([f"SYN{i:05d}{k:03d}" for i, k in _serials(issuer_of)])
    dcs = [DayCount.ACT_365F if f == 0 else DAYCOUNTS[j] for f, j in zip(freq, dc_idx, strict=True)]
    specs = [
        BondSpec(isins[b], float(cpn[b]), int(freq[b]), issue[b], maturity[b], dcs[b])
        for b in range(n_b)
    ]
    book = BondBook(specs)

    # ---------------------------------------------------------------- trades
    mid_age = np.clip(age[val // 2], 0.0, None)
    lam = (
        cfg.intensity_median
        * np.exp(rng.normal(0.0, cfg.intensity_sigma, n_b))
        * (size / 300.0) ** 0.5
        * np.exp(-0.12 * r_b)
        * np.where(mid_age < 1.0, 1.6, 1.0)
    )
    lam = np.clip(lam, 1e-4, 2.0)
    tradable = alive.copy()
    tradable[val:] = False
    counts = rng.poisson(lam[None, :] * tradable)
    d_idx, b_idx = np.nonzero(counts)
    reps = counts[d_idx, b_idx]
    d_idx, b_idx = np.repeat(d_idx, reps), np.repeat(b_idx, reps)
    y_obs, size_tr = _execution(rng, cfg, fair_y[d_idx, b_idx], r_b[b_idx])
    clean = book.clean_from_yield(b_idx, dates[d_idx], y_obs)
    bad = rng.random(clean.size) < cfg.bad_print_prob
    clean[bad] *= 1.0 + rng.choice([-1.0, 1.0], bad.sum()) * rng.uniform(0.01, 0.04, bad.sum())
    trades = pd.DataFrame(
        {
            "trade_date": dates[d_idx],
            "isin": isins[b_idx],
            "clean_price": np.round(clean, 4),
            "size_cr": size_tr,
        }
    ).sort_values(["trade_date", "isin"], kind="stable", ignore_index=True)

    # ---------------------------------------------------------------- truth at valuation
    live = np.flatnonzero(alive[val] & (days_to_mat[val] >= 7))
    vd = np.full(live.size, dates[val])
    y_cf, size_cf = _execution(rng, cfg, fair_y[val, live], r_b[live])
    truth = pd.DataFrame(
        {
            "isin": isins[live],
            "valuation_date": vd,
            "fair_spread_bps": spread[val, live],
            "fair_yield_pct": fair_y[val, live] * 100,
            "fair_clean_price": book.clean_from_yield(live, vd, fair_y[val, live]),
            "trade_spread_bps": spread[val, live] + (y_cf - fair_y[val, live]) * 1e4,
            "trade_clean_price": book.clean_from_yield(live, vd, y_cf),
            "trade_size_cr": size_cf,
        }
    )

    bonds = pd.DataFrame(
        {
            "isin": isins,
            "issuer": [f"ISSUER-{i:04d}" for i in issuer_of],
            "sector": np.array(SECTORS)[s_b],
            "rating": np.array(RATING_SCALE)[r_b],
            "coupon_pct": np.round(cpn * 100, 4),
            "frequency": freq,
            "day_count": [str(d) for d in dcs],
            "issue_date": issue,
            "maturity_date": maturity,
            "issue_size_cr": size,
            "secured": secured,
        }
    )
    return SyntheticMarket(bonds, trades, curve, truth, cfg)


def _serials(issuer_of: np.ndarray):
    seen: dict[int, int] = {}
    for i in issuer_of:
        seen[i] = seen.get(i, 0) + 1
        yield i, seen[i]


def _execution(rng, cfg: MarketConfig, fair_y, rating):
    """Executed yield = fair +/- half bid-ask + noise; small 'retail' tickets are noisier.

    Fat-finger prints are applied separately, in price space, by the caller.
    """
    n = fair_y.size
    retail = rng.random(n) < 0.35
    size = np.where(
        retail, np.exp(rng.normal(np.log(0.5), 0.7, n)), np.exp(rng.normal(np.log(10.0), 0.9, n))
    )
    side = rng.choice([-1.0, 1.0], n)
    half_spread = 2.0 + 1.2 * rating + 5.0 * retail
    sigma = 3.0 + 0.8 * rating + 3.0 * retail
    if cfg.noise_df > 2.0:
        z = rng.standard_t(cfg.noise_df, n) * np.sqrt((cfg.noise_df - 2.0) / cfg.noise_df)
    else:
        z = rng.normal(0.0, 1.0, n)
    return fair_y + (side * half_spread + sigma * z) / 1e4, np.maximum(np.round(size, 2), 0.01)
