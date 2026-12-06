"""Metrics with uncertainty attached: every rate gets a Wilson interval, every accuracy
improvement a paired-bootstrap confidence interval."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

from illiquid.pipeline import level_tag

POINT_COLUMNS = {
    "model": "spread_bps",
    "matrix pricing": "base_matrix_bps",
    "last trade (stale)": "base_stale_bps",
    "issuer curve": "base_issuer_bps",
}


def wilson(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    if n == 0:
        return (np.nan, np.nan)
    z = norm.ppf(0.5 + conf / 2)
    p = k / n
    den = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / den
    return (centre - half, centre + half)


def interval_score(lo, hi, y, alpha: float) -> np.ndarray:
    """Winkler / interval score (Gneiting & Raftery 2007): width + 2/alpha x miss distance.
    Proper: minimised in expectation by the true alpha/2 and 1-alpha/2 quantiles."""
    lo, hi, y = (np.asarray(v, dtype=np.float64) for v in (lo, hi, y))
    below = np.where(y < lo, lo - y, 0.0)
    above = np.where(y > hi, y - hi, 0.0)
    return (hi - lo) + (2 / alpha) * (below + above)


def coverage_table(df: pd.DataFrame, truth: str, coverage, prefix: str = "spread") -> pd.DataFrame:
    rows = []
    y = df[truth].to_numpy()
    for c in coverage:
        tag = level_tag(c)
        lo = df[f"{prefix}_lo_{tag}"].to_numpy()
        hi = df[f"{prefix}_hi_{tag}"].to_numpy()
        hit = (y >= lo) & (y <= hi)
        k, n = int(hit.sum()), int(hit.size)
        ci = wilson(k, n)
        rows.append(
            {
                "nominal": c,
                "n": n,
                "empirical": k / n if n else np.nan,
                "ci_lo": ci[0],
                "ci_hi": ci[1],
                "median_width_bps": float(np.median(hi - lo)) if n else np.nan,
                "mean_interval_score": float(np.mean(interval_score(lo, hi, y, 1 - c)))
                if n
                else np.nan,
            }
        )
    return pd.DataFrame(rows)


def paired_bootstrap(err_a: np.ndarray, err_b: np.ndarray, n_boot: int = 2000, seed: int = 0):
    """95 % CI for mean(err_b) - mean(err_a) (positive => a is better)."""
    rng = np.random.default_rng(seed)
    diff = np.asarray(err_b) - np.asarray(err_a)
    idx = rng.integers(0, diff.size, (n_boot, diff.size))
    boots = diff[idx].mean(axis=1)
    return float(diff.mean()), float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))


def point_table(df: pd.DataFrame, truth: str) -> pd.DataFrame:
    y = df[truth].to_numpy()
    model_err = np.abs(df["spread_bps"].to_numpy() - y)
    rows = []
    for name, col in POINT_COLUMNS.items():
        err = np.abs(df[col].to_numpy() - y)
        row = {
            "method": name,
            "mae_bps": float(err.mean()),
            "median_ae_bps": float(np.median(err)),
            "rmse_bps": float(np.sqrt(np.mean(err**2))),
        }
        if name != "model":
            gain, lo, hi = paired_bootstrap(model_err, err)
            row.update({"model_gain_bps": gain, "gain_ci_lo": lo, "gain_ci_hi": hi})
        rows.append(row)
    return pd.DataFrame(rows)


def evaluate_against_truth(pred: pd.DataFrame, truth: pd.DataFrame, coverage) -> dict:
    """Score a valuation run against synthetic ground truth.

    * point accuracy vs the hidden *fair* spread/price (noise-free);
    * interval coverage vs a hidden *counterfactual trade print* on the valuation date --
      the intervals are prediction intervals for an executable price, so they are scored
      against exactly that.
    """
    df = pred.merge(truth, on="isin", how="inner")
    df = df.loc[df["in_scope"] & ~df["no_market_data"]].copy()
    out: dict = {"n_scored": len(df), "n_out_of_scope": int((~pred["in_scope"]).sum())}
    for regime, g in [("all", df), *df.groupby("regime")]:
        res = {
            "n": len(g),
            "point": point_table(g, "fair_spread_bps").to_dict("records"),
            "price_mae": float(np.mean(np.abs(g["clean_price"] - g["fair_clean_price"]))),
            "coverage": coverage_table(g, "trade_spread_bps", coverage).to_dict("records"),
            "coverage_gaussian": coverage_table(
                g, "trade_spread_bps", coverage, prefix="gauss"
            ).to_dict("records"),
        }
        price_hit = {}
        for c in coverage:
            tag = level_tag(c)
            hit = (g["trade_clean_price"] >= g[f"price_lo_{tag}"] - 1e-9) & (
                g["trade_clean_price"] <= g[f"price_hi_{tag}"] + 1e-9
            )
            price_hit[tag] = float(hit.mean())
        res["coverage_price_space"] = price_hit
        by_tier = []
        for tier, h in g.groupby("tier"):
            for kind, prefix in (("conformal", "spread"), ("gaussian", "gauss")):
                t = coverage_table(h, "trade_spread_bps", [0.9], prefix=prefix).iloc[0]
                by_tier.append({"tier": tier, "method": kind, **t.to_dict()})
        res["coverage_by_tier_90"] = by_tier
        width = g["spread_hi_90"] - g["spread_lo_90"]
        abs_err = np.abs(g["trade_spread_bps"] - g["spread_bps"])
        res["adaptivity_spearman"] = float(spearmanr(width, abs_err).statistic)
        out[str(regime)] = res
    return out


def evaluate_backtest(bt: pd.DataFrame, coverage) -> dict:
    out = {}
    for scenario, g in bt.groupby("scenario"):
        g = g.loc[np.isfinite(g["spread_bps"])]
        out[str(scenario)] = {
            "n": len(g),
            "point_vs_print": point_table(g, "observed_bps").to_dict("records"),
            "coverage": coverage_table(g, "observed_bps", coverage).to_dict("records"),
            "coverage_gaussian": coverage_table(
                g, "observed_bps", coverage, prefix="gauss"
            ).to_dict("records"),
        }
    return out
