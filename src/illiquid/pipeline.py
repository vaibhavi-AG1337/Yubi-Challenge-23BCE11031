"""End-to-end valuation: fit as of a cutoff day, calibrate, value a book of bonds.

Data discipline (the invariants the tests pin down):

1. **No look-ahead.** A valuer fitted with ``fit_end = t`` only reads panel rows < t, and
   every query's features only read rows < its own day.
2. **Issuer-disjoint calibration.** Issuers are split into a training set and a
   calibration set *before* anything is fitted. Splitting by bond (or by trade) would leak
   the shared issuer effect into calibration and make intervals look better than they are.
3. **Information-matched calibration.** Calibration samples are drawn from the recent
   window with the bond's own last ``illiquid_days`` hidden (embargo), so they carry exactly
   the information a genuinely illiquid bond has at valuation time.
4. **One calibration draw per bond**, so calibration scores are not dominated by a few
   heavily traded bonds and are closer to exchangeable with the one-per-bond test set.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from scipy.stats import norm

from illiquid.conformal import MondrianCalibrator, density_ratio_weights
from illiquid.data.schema import MarketData
from illiquid.features import ANCHOR_NONE, FeatureBuilder, FeatureConfig
from illiquid.model import ModelConfig, SpreadModel
from illiquid.panel import MIN_OBS_TENOR, MarketPanel

LIQUID, ILLIQUID = "liquid", "illiquid"
TIER_NAMES = ("T1 AAA..AA+", "T2 AA..AA-", "T3 A+ & below")
METHODS = ("split", "mondrian", "weighted")
SPREAD_CLIP_BPS = (-1000.0, 5000.0)
# Covariate-shift model for weighted conformal: *bond characteristics and liquidity* only.
# Date-level market state (curve level, rating-level spreads, momentum) is identical for
# every bond on the valuation date and would let the classifier separate calibration from
# test rows by date alone, producing degenerate weights.
SHIFT_FEATURES = ["rating_ord", "tenor", "coupon_pct", "log_size", "age", "secured",
                  "frequency", "sector_code", "bucket_n", "issuer_n", "own_days", "own_n",
                  "own_mean_n"]  # fmt: skip


def rating_tier(rating_ord: np.ndarray) -> np.ndarray:
    r = np.asarray(rating_ord)
    return np.select([r <= 1, r <= 3], [TIER_NAMES[0], TIER_NAMES[1]], TIER_NAMES[2])


def level_tag(coverage: float) -> str:
    return f"{round(coverage * 100):02d}"


@dataclass(frozen=True)
class ValuationConfig:
    coverage: tuple[float, ...] = (0.5, 0.8, 0.9, 0.95)
    illiquid_days: int = 30  # no own trade within this many business days => illiquid
    calib_fraction: float = 0.4  # share of issuers held out for calibration
    calib_window: int = 60  # recent business days that calibration samples come from
    train_embargoes: tuple[int, ...] = (0, 5, 15, 30, 60, 120)
    method: str = "mondrian"
    min_group: int = 40
    seed: int = 0
    features: FeatureConfig = field(default_factory=FeatureConfig)
    model: ModelConfig = field(default_factory=ModelConfig)

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError(f"method must be one of {METHODS}")
        if not all(0.0 < c < 1.0 for c in self.coverage):
            raise ValueError("coverage levels must be in (0, 1)")
        if not 0.05 <= self.calib_fraction <= 0.8:
            raise ValueError("calib_fraction must be in [0.05, 0.8]")


class Valuer:
    def __init__(self, panel: MarketPanel, cfg: ValuationConfig | None = None):
        self.panel = panel
        self.cfg = cfg or ValuationConfig()
        self.fb = FeatureBuilder(panel, self.cfg.features)
        self.model = SpreadModel(self.cfg.model)
        self.calibrator = MondrianCalibrator(self.cfg.min_group)
        self.timings: dict[str, float] = {}
        self.fit_end: int | None = None

    # ------------------------------------------------------------------ fitting
    def _keys(self, regime: np.ndarray, tier: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if self.cfg.method == "split":
            pooled = np.full(regime.shape, "all", dtype=object)
            return pooled, pooled
        if self.cfg.method == "weighted":
            return regime.astype(object), regime.astype(object)
        fine = np.char.add(np.char.add(regime.astype(str), " | "), tier.astype(str))
        return fine.astype(object), regime.astype(object)

    def _regime(self, X: pd.DataFrame) -> np.ndarray:
        fresh = X["own_days"].to_numpy() <= self.cfg.illiquid_days
        return np.where(fresh, LIQUID, ILLIQUID)

    def fit(self, fit_end: int) -> Valuer:
        cfg, p, fb = self.cfg, self.panel, self.fb
        rng = np.random.default_rng(cfg.seed)
        warmup = cfg.features.level_window
        if fit_end - warmup < cfg.calib_window:
            raise ValueError("not enough history before fit_end for warm-up + calibration")
        self.fit_end = fit_end

        n_iss = p.issuer_names.size
        cal_issuers = rng.permutation(n_iss)[: max(1, round(cfg.calib_fraction * n_iss))]
        self.cal_bond = np.isin(p.issuer_code, cal_issuers)

        t0 = time.perf_counter()
        d, b = np.nonzero(fb.T)
        ok_tenor = p.tenor[d, b] >= MIN_OBS_TENOR
        train = (d >= warmup) & (d < fit_end) & ~self.cal_bond[b] & ok_tenor
        d, b = d[train], b[train]
        emb = rng.choice(np.asarray(cfg.train_embargoes), size=d.size)
        X = fb.build(b, d, emb)
        y = fb.observed(b, d) - X["anchor"].to_numpy()
        ok = np.isfinite(y)
        self.train_X, self.train_y = X.loc[ok].reset_index(drop=True), y[ok]
        self.timings["features_train_s"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        self.model.fit(self.train_X, self.train_y, groups=p.issuer_code[b[ok]])
        self.timings["model_fit_s"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        self._calibrate(rng, warmup)
        self.timings["calibrate_s"] = time.perf_counter() - t0
        return self

    def _calibrate(self, rng: np.random.Generator, warmup: int) -> None:
        cfg, p, fb = self.cfg, self.panel, self.fb
        d, b = np.nonzero(fb.T)
        lo = max(warmup, self.fit_end - cfg.calib_window)
        sel = (d >= lo) & (d < self.fit_end) & self.cal_bond[b] & (p.tenor[d, b] >= MIN_OBS_TENOR)
        d, b = d[sel], b[sel]
        perm = rng.permutation(d.size)
        _, first = np.unique(b[perm], return_index=True)  # one random day per bond
        pick = np.sort(perm[first])
        d, b = d[pick], b[pick]

        x_ill = fb.build(b, d, cfg.illiquid_days)
        x_liq = fb.build(b, d, 0)
        x_liq = x_liq.loc[self._regime(x_liq) == LIQUID]  # else duplicates an illiquid row
        X = pd.concat([x_ill, x_liq], ignore_index=True)
        y = fb.observed_single(X["bond_idx"], X["day_idx"]) - X["anchor"].to_numpy()
        X = X.loc[np.isfinite(y)].reset_index(drop=True)
        y = y[np.isfinite(y)]
        mu, sigma = self.model.predict(X)
        scores = np.abs(y - mu) / sigma
        regime = self._regime(X)
        tier = rating_tier(X["rating_ord"].to_numpy())
        fine, coarse = self._keys(regime, tier)
        self.calibrator.fit(scores, fine, coarse)
        self.cal_X = X
        self.cal_frame = pd.DataFrame(
            {"bond_idx": X["bond_idx"], "day_idx": X["day_idx"], "regime": regime,
             "tier": tier, "score": scores, "resid": y - mu, "sigma": sigma}
        )  # fmt: skip

    def with_method(self, method: str) -> Valuer:
        """Same fitted model and calibration scores, different conformal method -- lets the
        benchmark compare split / Mondrian / weighted on identical models."""
        clone = copy.copy(self)
        clone.cfg = replace(self.cfg, method=method)
        clone.calibrator = MondrianCalibrator(self.cfg.min_group)
        fine, coarse = clone._keys(
            self.cal_frame["regime"].to_numpy(), self.cal_frame["tier"].to_numpy()
        )
        clone.calibrator.fit(self.cal_frame["score"].to_numpy(), fine, coarse)
        return clone

    # ------------------------------------------------------------------ prediction
    def predict(self, bond_idx, day_idx, embargo=0) -> pd.DataFrame:
        if self.fit_end is None:
            raise RuntimeError("call fit() first")
        cfg, fb = self.cfg, self.fb
        X = fb.build(bond_idx, day_idx, embargo)
        anchor = X["anchor"].to_numpy()
        priced = np.isfinite(anchor)
        mu = np.full(len(X), np.nan)
        sigma = np.full(len(X), np.nan)
        if priced.any():
            mu[priced], sigma[priced] = self.model.predict(X.loc[priced])
        regime = self._regime(X)
        tier = rating_tier(X["rating_ord"].to_numpy())
        fine, coarse = self._keys(regime, tier)
        calibrator, test_w = self.calibrator, None
        if cfg.method == "weighted":
            calibrator, test_w = self._weighted_calibrator(X, regime)
        keys = calibrator.resolve(fine, coarse)

        out = X[["bond_idx", "day_idx", "anchor", "anchor_source", "bucket_n", "issuer_n",
                 "own_days", "own_n"]].copy()  # fmt: skip
        out["regime"] = regime
        out["tier"] = tier
        out["calib_group"] = [f"{a}:{g}" for a, g in keys]
        out["resid_hat"] = mu
        out["scale_bps"] = sigma
        out["spread_bps"] = anchor + mu
        z_in = self.model.in_sample_resid_std
        for c in cfg.coverage:
            tag = level_tag(c)
            q = calibrator.quantiles(1.0 - c, keys, test_w)
            out[f"q_{tag}"] = q
            out[f"spread_lo_{tag}"] = out["spread_bps"] - q * sigma
            out[f"spread_hi_{tag}"] = out["spread_bps"] + q * sigma
            half = norm.ppf(0.5 + c / 2.0) * z_in  # naive homoscedastic Gaussian baseline
            out[f"gauss_lo_{tag}"] = out["spread_bps"] - half
            out[f"gauss_hi_{tag}"] = out["spread_bps"] + half
        # point baselines (industry heuristics) for the benchmark
        stale = anchor + X["own_gap"].to_numpy()
        out["base_matrix_bps"] = anchor
        out["base_stale_bps"] = np.where(np.isfinite(stale), stale, anchor)
        iss = anchor + X["issuer_prem"].to_numpy()
        out["base_issuer_bps"] = np.where(np.isfinite(iss), iss, anchor)
        out["no_market_data"] = X["anchor_source"].to_numpy() == ANCHOR_NONE
        return out

    def _weighted_calibrator(
        self, X: pd.DataFrame, regime: np.ndarray
    ) -> tuple[MondrianCalibrator, np.ndarray]:
        """Calibrator re-weighted by density ratios between calibration and query features
        (per regime), plus the matching per-query test weights. Weighted conformal is
        transductive: the weights depend on the batch being valued."""
        tw = np.ones(len(X))
        cal_regime = self._regime(self.cal_X)
        cal_w = np.ones(len(self.cal_X))
        for r in (LIQUID, ILLIQUID):
            mq, mc = regime == r, cal_regime == r
            if mq.sum() >= 20 and mc.sum() >= 20:
                wc, wt = density_ratio_weights(
                    self.cal_X.loc[mc, SHIFT_FEATURES].to_numpy(float),
                    X.loc[mq, SHIFT_FEATURES].to_numpy(float),
                    seed=self.cfg.seed,
                )
                cal_w[mc], tw[mq] = wc, wt
        fine, coarse = self._keys(cal_regime, rating_tier(self.cal_X["rating_ord"].to_numpy()))
        weighted = MondrianCalibrator(self.cfg.min_group)
        weighted.fit(self.cal_frame["score"].to_numpy(), fine, coarse, weights=cal_w)
        return weighted, tw


# ---------------------------------------------------------------------------- helpers
def attach_prices(panel: MarketPanel, pred: pd.DataFrame, coverage) -> pd.DataFrame:
    """Map spreads to yields and clean prices. Price is strictly decreasing in yield, so
    the *upper* spread bound gives the *lower* price bound and coverage carries over
    exactly from spread space to price space."""
    out = pred.copy()
    b = out["bond_idx"].to_numpy()
    d = out["day_idx"].to_numpy()
    settle = panel.dates[d]
    tenor = panel.tenor[d, b]
    govt = panel.curve.yield_at(d, tenor)
    ok = np.isfinite(out["spread_bps"].to_numpy())

    def price(spread_col: str) -> np.ndarray:
        s = np.clip(out[spread_col].to_numpy(), *SPREAD_CLIP_BPS)
        res = np.full(len(out), np.nan)
        if ok.any():
            res[ok] = panel.book.clean_from_yield(b[ok], settle[ok], govt[ok] + s[ok] / 1e4)
        return res

    out["isin"] = panel.bonds["isin"].to_numpy()[b]
    out["date"] = settle
    out["tenor_years"] = tenor
    out["in_scope"] = tenor >= MIN_OBS_TENOR
    out["govt_yield_pct"] = govt * 100
    out["yield_pct"] = govt * 100 + out["spread_bps"] / 100
    out["clean_price"] = price("spread_bps")
    acc = np.full(len(out), np.nan)
    dur = np.full(len(out), np.nan)
    if ok.any():
        acc[ok] = panel.book.accrued(b[ok], settle[ok])
        y = govt[ok] + out.loc[ok, "spread_bps"].to_numpy() / 1e4
        dur[ok] = panel.book.modified_duration(b[ok], settle[ok], y)
    out["accrued"] = acc
    out["dirty_price"] = out["clean_price"] + acc
    out["mod_duration"] = dur
    for c in coverage:
        tag = level_tag(c)
        out[f"price_lo_{tag}"] = price(f"spread_hi_{tag}")
        out[f"price_hi_{tag}"] = price(f"spread_lo_{tag}")
    return out


@dataclass
class ValuationResult:
    predictions: pd.DataFrame
    valuer: Valuer
    timings: dict[str, float]


def value_book(
    data: MarketData, cfg: ValuationConfig | None = None, valuation_date=None
) -> ValuationResult:
    """Fit on everything before the valuation date and value every live bond on it."""
    cfg = cfg or ValuationConfig()
    t0 = time.perf_counter()
    panel = MarketPanel(data, valuation_date)
    t_panel = time.perf_counter() - t0
    valuer = Valuer(panel, cfg).fit(panel.val_idx)
    t0 = time.perf_counter()
    v = panel.val_idx
    live = np.flatnonzero(np.isfinite(panel.tenor[v]) & (panel.tenor[v] * 365.25 >= 7))
    pred = valuer.predict(live, np.full(live.size, v), embargo=0)
    pred = attach_prices(panel, pred, cfg.coverage)
    timings = {"panel_s": t_panel, **valuer.timings, "predict_s": time.perf_counter() - t0}
    return ValuationResult(pred, valuer, timings)


def next_trade_backtest(
    data: MarketData, cfg: ValuationConfig | None = None, holdout_days: int = 20
) -> pd.DataFrame:
    """Out-of-time test that needs no hidden truth (so it also runs on real data).

    Fit with everything before ``T - holdout_days``; then, for every bond-day traded in
    the holdout, predict from information strictly before that day -- once with the bond's
    own last ``illiquid_days`` hidden (simulated illiquid) and once without -- and score
    the interval against the price that actually printed.
    """
    cfg = cfg or ValuationConfig()
    panel = MarketPanel(data)
    fit_end = panel.val_idx - holdout_days
    valuer = Valuer(panel, cfg).fit(fit_end)
    fb = valuer.fb
    d, b = np.nonzero(fb.T)
    sel = (d >= fit_end) & (d < panel.val_idx) & (panel.tenor[d, b] >= MIN_OBS_TENOR)
    d, b = d[sel], b[sel]
    frames = []
    for name, emb in (("masked", cfg.illiquid_days), ("natural", 0)):
        pred = valuer.predict(b, d, embargo=emb)
        pred["scenario"] = name
        pred["observed_bps"] = fb.observed_single(b, d)
        frames.append(pred)
    return pd.concat(frames, ignore_index=True)
