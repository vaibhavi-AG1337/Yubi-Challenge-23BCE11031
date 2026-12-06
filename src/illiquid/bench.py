"""Statistical benchmark: seeds x generator variants x conformal methods, plus a scaling
run and pricing / quote-latency micro-benchmarks.

Every (variant, seed) world is generated, valued once, and the *same fitted model* is
scored under each conformal method, so method comparisons are paired (no model noise).
"""

from __future__ import annotations

import json
import os
import platform
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from illiquid.data.generator import generate_market, make_config
from illiquid.data.schema import validate
from illiquid.evaluation import evaluate_against_truth
from illiquid.pipeline import METHODS, ValuationConfig, attach_prices, value_book
from illiquid.report import benchmark_charts


def _world(task: tuple[str, int]) -> list[dict]:
    variant, seed = task
    market = generate_market(make_config(variant, seed))
    data = validate(market.bonds, market.trades, market.curve, market.truth)
    cfg = ValuationConfig(seed=seed)
    t0 = time.perf_counter()
    res = value_book(data, cfg)
    runtime = time.perf_counter() - t0
    base = res.predictions
    rows: list[dict] = []
    for method in METHODS:
        if method == "mondrian":
            pred = base
        else:
            v = res.valuer.with_method(method)
            pred = attach_prices(
                v.panel, v.predict(base["bond_idx"], base["day_idx"]), cfg.coverage
            )
        m = evaluate_against_truth(pred, market.truth, cfg.coverage)
        for regime in ("illiquid", "liquid"):
            if regime not in m:
                continue
            kinds = [("conformal", m[regime]["coverage"])]
            if method == "mondrian":
                kinds.append(("gaussian", m[regime]["coverage_gaussian"]))
            for kind, cov in kinds:
                for c in cov:
                    rows.append({"kind": "coverage", "variant": variant, "seed": seed,
                                 "method": method if kind == "conformal" else "gaussian",
                                 "regime": regime, **c})  # fmt: skip
            if method == "mondrian":
                for p in m[regime]["point"]:
                    rows.append({"kind": "point", "variant": variant, "seed": seed,
                                 "regime": regime, "runtime_s": runtime, **p})  # fmt: skip
                for t in m[regime]["coverage_by_tier_90"]:
                    rows.append({"kind": "tier", "variant": variant, "seed": seed,
                                 "regime": regime, **t})  # fmt: skip
    return rows


def _mean_ci(x: pd.Series) -> pd.Series:
    x = x.dropna()
    se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
    return pd.Series({"mean": x.mean(), "ci95": 1.96 * se, "min": x.min(), "max": x.max(),
                      "runs": len(x)})  # fmt: skip


def summarise(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    cov = df.loc[df["kind"] == "coverage"]
    cov_s = (
        cov.groupby(["variant", "method", "regime", "nominal"])["empirical"]
        .apply(_mean_ci).unstack().reset_index()
    )  # fmt: skip
    width = (
        cov.groupby(["variant", "method", "regime", "nominal"])[["median_width_bps",
                                                                  "mean_interval_score"]]
        .mean().reset_index()
    )  # fmt: skip
    cov_s = cov_s.merge(width, on=["variant", "method", "regime", "nominal"])
    pt = df.loc[df["kind"] == "point"]
    pt_s = (
        pt.groupby(["variant", "regime", "method"])["mae_bps"].apply(_mean_ci).unstack()
        .reset_index()
    )  # fmt: skip
    tier = df.loc[df["kind"] == "tier"]
    tier_s = (
        tier.groupby(["variant", "regime", "tier", "method"])["empirical"].apply(_mean_ci)
        .unstack().reset_index()
    )  # fmt: skip
    return {"coverage": cov_s, "point": pt_s, "tier": tier_s}


def micro_benchmarks(valuer=None) -> dict:
    from illiquid.pricing import BondPricer, BondSpec, DayCount

    out = {}
    spec = BondSpec("BENCH", 0.0825, 2, np.datetime64("2024-01-15"), np.datetime64("2034-01-15"),
                    DayCount.ACT_ACT_ICMA)  # fmt: skip
    p = BondPricer(spec)
    n = 1_000_000
    y = np.random.default_rng(0).uniform(0.05, 0.12, n)
    settle = np.datetime64("2026-06-30")
    t0 = time.perf_counter()
    prices = p.clean_price(settle, y)
    out["price_from_yield_per_s"] = n / (time.perf_counter() - t0)
    m = 200_000
    t0 = time.perf_counter()
    back = p.ytm_from_clean(settle, prices[:m])
    out["ytm_solves_per_s"] = m / (time.perf_counter() - t0)
    out["ytm_roundtrip_max_abs_err"] = float(np.max(np.abs(back - y[:m])))
    if valuer is not None:
        v = valuer.panel.val_idx
        live = np.flatnonzero(np.isfinite(valuer.panel.tenor[v]))
        lat = []
        for b in live[:300]:
            t0 = time.perf_counter()
            valuer.predict([b], [v])
            lat.append((time.perf_counter() - t0) * 1e3)
        lat = np.array(lat)
        out["single_quote_latency_ms"] = {q: float(np.percentile(lat, q)) for q in (50, 95, 99)}
        t0 = time.perf_counter()
        valuer.predict(live, np.full(live.size, v))
        out["batch_quote_per_s"] = live.size / (time.perf_counter() - t0)
    return out


def scaling_run(scale: int) -> dict:
    out = {}
    for factor in (1, scale):
        t0 = time.perf_counter()
        market = generate_market(make_config("baseline", 7, n_issuers=300 * factor))
        t_gen = time.perf_counter() - t0
        data = validate(market.bonds, market.trades, market.curve, market.truth)
        t0 = time.perf_counter()
        res = value_book(data, ValuationConfig(seed=7))
        out[f"x{factor}"] = {
            "bonds": len(market.bonds),
            "trades": len(market.trades),
            "train_rows": len(res.valuer.train_y),
            "generate_s": t_gen,
            "total_valuation_s": time.perf_counter() - t0,
            **res.timings,
        }
        if factor == 1:
            out["micro"] = micro_benchmarks(res.valuer)
    return out


def environment() -> dict:
    import sklearn

    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "cpu_count": os.cpu_count(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
    }


def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v)
                                       for v in r) + " |")  # fmt: skip
    return "\n".join(lines)


def run_bench(out: Path, seeds, variants, workers: int = 8, scale: int = 10) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    tasks = [(v, s) for v in variants for s in seeds]
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = [r for chunk in ex.map(_world, tasks) for r in chunk]
    wall = time.perf_counter() - t0
    df = pd.DataFrame(rows)
    df.to_csv(out / "results.csv", index=False)
    summ = summarise(df)
    for k, v in summ.items():
        v.to_csv(out / f"summary_{k}.csv", index=False)
    scaling = scaling_run(scale) if scale > 1 else {}
    meta = {"worlds": len(tasks), "wall_s": wall, "env": environment(), "scaling": scaling}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, default=float))
    c = summ["coverage"]
    md = ["# Benchmark summary", "",
          f"{len(tasks)} synthetic worlds ({len(list(seeds))} seeds x {len(variants)} variants); "
          "coverage = mean over seeds of empirical coverage of the hidden next print; ci95 = "
          "1.96 x standard error across seeds.", "",
          "## Coverage (illiquid regime)", "",
          _md(c.loc[c["regime"] == "illiquid"].round(4)), "",
          "## Coverage (liquid regime)", "", _md(c.loc[c["regime"] == "liquid"].round(4)), "",
          "## Point accuracy (MAE vs hidden fair spread, bps)", "", _md(summ["point"].round(3)),
          "", "## Conditional coverage by rating tier (90 %)", "", _md(summ["tier"].round(4)),
          "", "## Scaling & latency", "", "```json", json.dumps(scaling, indent=2, default=float),
          "```", "", "## Environment", "", "```json", json.dumps(meta["env"], indent=2),
          "```"]  # fmt: skip
    (out / "SUMMARY.md").write_text("\n".join(md))
    benchmark_charts(df, out)
    print(f"benchmark: {len(tasks)} worlds in {wall:.0f}s -> {out}/SUMMARY.md")
    return meta
