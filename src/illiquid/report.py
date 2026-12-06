"""Self-contained HTML report (charts embedded as PNG, every chart backed by a table)."""

from __future__ import annotations

import base64
import html
import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from illiquid.pipeline import level_tag

# Validated categorical palette (dataviz reference instance, light mode)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, NEUTRAL = "#191919", "#666666", "#e6e6e6", "#b3b3b3"

plt.rcParams.update(
    {
        "figure.dpi": 110,
        "font.size": 10,
        "axes.edgecolor": NEUTRAL,
        "axes.labelcolor": INK2,
        "axes.titlecolor": INK,
        "axes.titleweight": "bold",
        "axes.titlesize": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "legend.frameon": False,
    }
)


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def calibration_chart(cov: pd.DataFrame, gauss: pd.DataFrame, title: str) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    ax.plot([0.4, 1.0], [0.4, 1.0], color=NEUTRAL, lw=1.2, ls="--", zorder=1)
    for df, color, name in ((cov, BLUE, "Conformal"), (gauss, ORANGE, "Gaussian (naive)")):
        x, y = df["nominal"], df["empirical"]
        err = np.vstack([y - df["ci_lo"], df["ci_hi"] - y])
        ax.errorbar(x, y, yerr=err, color=color, lw=2, marker="o", ms=7, capsize=3,
                    mec="white", mew=1.5, label=name, zorder=3)  # fmt: skip
    ax.set_xlim(0.42, 0.98)
    ax.set_ylim(0.38, 1.02)
    ax.set_xlabel("Nominal coverage")
    ax.set_ylabel("Empirical coverage (95 % Wilson CI)")
    ax.set_title(title, loc="left")
    ax.legend(loc="lower right")
    return _png(fig)


def tier_chart(rows: pd.DataFrame, title: str) -> str:
    tiers = list(dict.fromkeys(rows["tier"]))
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    ax.axvline(0.9, color=NEUTRAL, ls="--", lw=1.2)
    for off, (method, color, name) in zip(
        (-0.12, 0.12),
        (("conformal", BLUE, "Conformal"), ("gaussian", ORANGE, "Gaussian")),
        strict=True,
    ):
        r = rows.loc[rows["method"] == method].set_index("tier").loc[tiers]
        yy = np.arange(len(tiers)) + off
        ax.errorbar(r["empirical"], yy, xerr=np.vstack([r["empirical"] - r["ci_lo"],
                    r["ci_hi"] - r["empirical"]]), fmt="o", color=color, ms=8, mec="white",
                    mew=1.5, capsize=3, label=name)  # fmt: skip
    ax.set_yticks(range(len(tiers)), tiers)
    ax.invert_yaxis()
    ax.set_xlabel("Empirical coverage of the 90 % interval")
    ax.set_title(title, loc="left")
    ax.legend(loc="lower left", ncols=2, bbox_to_anchor=(0, -0.55))
    return _png(fig)


def accuracy_chart(point: pd.DataFrame, title: str) -> str:
    p = point.sort_values("mae_bps")
    fig, ax = plt.subplots(figsize=(5.6, 2.4))
    colors = [BLUE if m == "model" else NEUTRAL for m in p["method"]]
    ax.barh(p["method"], p["mae_bps"], color=colors, height=0.55)
    for i, v in enumerate(p["mae_bps"]):
        ax.text(v + 0.4, i, f"{v:.1f}", va="center", color=INK, fontsize=9)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Mean absolute error vs hidden fair spread (bps)")
    ax.set_title(title, loc="left")
    return _png(fig)


def adaptivity_chart(df: pd.DataFrame, title: str) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    w = df["spread_hi_90"] - df["spread_lo_90"]
    e = np.abs(df["trade_spread_bps"] - df["spread_bps"])
    ax.scatter(w, e, s=14, color=BLUE, alpha=0.45, lw=0)
    xlim = float(np.nanquantile(w, 0.995)) * 1.05
    ylim = max(float(np.nanquantile(e, 0.995)) * 1.1, xlim / 2 * 1.1)
    ax.plot([0, xlim], [0, xlim / 2], color=NEUTRAL, ls="--", lw=1.2)
    ax.text(xlim * 0.97, xlim / 2 * 0.97, "error = half-width", color=INK2, ha="right",
            va="bottom", fontsize=9)  # fmt: skip
    ax.set_xlim(0, xlim)
    ax.set_ylim(0, ylim)
    ax.set_xlabel("90 % interval width (bps)")
    ax.set_ylabel("|print - estimate| (bps)")
    ax.set_title(title, loc="left")
    return _png(fig)


def examples_chart(df: pd.DataFrame, title: str, n: int = 12, seed: int = 0) -> str:
    ex = df.sample(min(n, len(df)), random_state=seed).sort_values("clean_price")
    fig, ax = plt.subplots(figsize=(6.4, 0.38 * len(ex) + 1.2))
    y = np.arange(len(ex))
    ax.hlines(y, ex["price_lo_90"], ex["price_hi_90"], color=BLUE, lw=5, alpha=0.35,
              label="90 % interval")  # fmt: skip
    ax.scatter(ex["clean_price"], y, color=BLUE, s=40, zorder=3, label="Estimate")
    ax.scatter(ex["fair_clean_price"], y, marker="|", s=160, color=INK, zorder=4,
               label="Hidden fair price")  # fmt: skip
    ax.scatter(ex["trade_clean_price"], y, marker="x", s=40, color=ORANGE, zorder=4,
               label="Hidden next print")  # fmt: skip
    ax.set_yticks(y, [f"{i}  ({r})" for i, r in zip(ex["isin"], ex["rating"], strict=True)])
    ax.set_xlabel("Clean price (per 100)")
    ax.grid(axis="y", visible=False)
    ax.set_title(title, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12 - 0.6 / len(ex)), ncols=4)
    return _png(fig)


def _table(df: pd.DataFrame, floatfmt: str = "{:.3f}") -> str:
    fmt = {c: (lambda v, f=floatfmt: f.format(v) if isinstance(v, float) else str(v)) for c in df}
    return df.to_html(index=False, formatters=fmt, border=0, classes="t", na_rep="")


CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#191919;
max-width:1080px;margin:32px auto;padding:0 20px;line-height:1.45}
h1{font-size:22px;margin-bottom:4px}
h2{font-size:17px;margin-top:34px;border-bottom:1px solid #e6e6e6;padding-bottom:4px}
.sub{color:#666} .grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.card{border:1px solid #e6e6e6;border-radius:8px;padding:12px} img{max-width:100%}
.kpis{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}
.kpi{border:1px solid #e6e6e6;border-radius:8px;padding:10px 14px;min-width:150px}
.kpi b{display:block;font-size:22px} .kpi span{color:#666;font-size:12px}
table.t{border-collapse:collapse;font-size:12px;margin:8px 0} table.t th,table.t td{padding:4px 8px;
border-bottom:1px solid #eee;text-align:right} table.t th{color:#666;font-weight:600}
table.t td:first-child,table.t th:first-child{text-align:left} details{margin:6px 0}
code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
"""


def write_report(
    path: Path,
    pred: pd.DataFrame,
    truth: pd.DataFrame | None,
    metrics: dict,
    backtest: dict | None,
    meta: dict,
    figure_dir: Path | None = None,
) -> Path:
    """Write the self-contained HTML report; with ``figure_dir`` also save each chart as PNG."""
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Illiquid bond valuation"
             f" report</title><style>{CSS}</style></head><body>",
             "<h1>Illiquid bond valuation report</h1>",
             f"<div class='sub'>Valuation date {html.escape(str(meta.get('valuation_date')))} · "
             f"method <code>{html.escape(meta.get('method', ''))}</code> · "
             f"{len(pred)} bonds valued · runtime "
             f"{meta.get('runtime_s', 0):.1f}s</div>"]  # fmt: skip
    if truth is not None and "illiquid" in metrics:
        ill = metrics["illiquid"]
        cov = pd.DataFrame(ill["coverage"])
        gau = pd.DataFrame(ill["coverage_gaussian"])
        pt = pd.DataFrame(ill["point"])
        c90 = cov.loc[np.isclose(cov["nominal"], 0.9)].iloc[0]
        mae = pt.set_index("method")["mae_bps"]
        parts.append("<div class='kpis'>")
        for big, small in (
            (f"{c90['empirical']:.1%}", "illiquid 90 % interval coverage"),
            (f"{mae['model']:.1f} bps", "illiquid MAE vs fair spread"),
            (f"{mae['matrix pricing'] / mae['model']:.1f}×", "lower error than matrix pricing"),
            (f"{c90['median_width_bps']:.0f} bps", "median 90 % interval width"),
            (f"{ill['price_mae']:.3f}", "illiquid MAE in price (per 100)"),
        ):
            parts.append(f"<div class='kpi'><b>{big}</b><span>{small}</span></div>")
        parts.append("</div>")
        df = pred.merge(truth, on="isin")
        df = df.loc[df["in_scope"] & ~df["no_market_data"]]
        il = df.loc[df["regime"] == "illiquid"]
        tiers = pd.DataFrame(ill["coverage_by_tier_90"])
        figs = {
            "calibration": calibration_chart(
                cov, gau, f"Calibration, illiquid bonds (n={ill['n']})"
            ),
            "tier_coverage": tier_chart(tiers, "Conditional coverage by rating tier (90 %)"),
            "accuracy": accuracy_chart(pt, "Point accuracy, illiquid bonds"),
            "adaptivity": adaptivity_chart(il, "Intervals widen where errors are larger"),
            "examples": examples_chart(il, "Sample of illiquid bonds: estimate vs hidden truth"),
        }
        if figure_dir is not None:
            figure_dir.mkdir(parents=True, exist_ok=True)
            for name, b64 in figs.items():
                (figure_dir / f"{name}.png").write_bytes(base64.b64decode(b64))
        grid = [figs[k] for k in ("calibration", "tier_coverage", "accuracy", "adaptivity")]
        parts.append("<h2>Ground-truth evaluation (synthetic market)</h2><div class='grid'>")
        parts += [f"<div class='card'><img src='data:image/png;base64,{i}'></div>" for i in grid]
        parts.append("</div>")
        parts.append("<div class='card' style='margin-top:18px'><img src='data:image/png;base64,"
                     f"{figs['examples']}'></div>")  # fmt: skip
        for regime in ("illiquid", "liquid", "all"):
            if regime not in metrics:
                continue
            m = metrics[regime]
            parts.append(f"<details {'open' if regime == 'illiquid' else ''}><summary><b>"
                         f"Tables: {regime} (n={m['n']})</b></summary>")  # fmt: skip
            parts.append("<p>Interval coverage vs hidden next print (conformal)</p>")
            parts.append(_table(pd.DataFrame(m["coverage"])))
            parts.append("<p>Naive Gaussian intervals (same point model)</p>")
            parts.append(_table(pd.DataFrame(m["coverage_gaussian"])))
            parts.append("<p>Point accuracy vs hidden fair spread; gain = baseline MAE − model "
                         "MAE with 95 % paired-bootstrap CI</p>")  # fmt: skip
            parts.append(_table(pd.DataFrame(m["point"]), "{:.2f}"))
            parts.append("<p>Coverage by rating tier at 90 %</p>")
            parts.append(_table(pd.DataFrame(m["coverage_by_tier_90"])))
            parts.append("</details>")
    if backtest:
        parts.append("<h2>Next-trade backtest (no hidden truth needed)</h2>"
                     "<p class='sub'>Fit before the hold-out window; each hold-out print is "
                     "predicted from strictly earlier data. <i>masked</i>: the bond's own "
                     "recent trades hidden (simulated illiquid).</p>")  # fmt: skip
        for scen, m in backtest.items():
            parts.append(f"<p><b>{scen}</b> (n={m['n']})</p>")
            parts.append(_table(pd.DataFrame(m["coverage"])))
            parts.append(_table(pd.DataFrame(m["point_vs_print"]), "{:.2f}"))
    parts.append("<h2>Run details</h2>")
    parts.append(_table(pd.DataFrame([{"stage": k, "seconds": v} for k, v in
                                      meta.get("timings", {}).items()]), "{:.2f}"))  # fmt: skip
    if meta.get("calibration_groups"):
        parts.append(_table(pd.DataFrame(meta["calibration_groups"])))
    parts.append("</body></html>")
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def quote_card(row: pd.Series, coverage) -> str:
    """Plain-text quote for one bond (used by ``illiquid quote``)."""
    lines = [
        f"{row['isin']}  {row.get('issuer', '')}  {row.get('rating', '')}  {row.get('sector', '')}",
        f"  valuation date     {pd.Timestamp(row['date']).date()}   regime: {row['regime']}"
        f"   tenor {row['tenor_years']:.2f}y",
        f"  clean price        {row['clean_price']:.4f}   (dirty {row['dirty_price']:.4f}, "
        f"accrued {row['accrued']:.4f})",
        f"  yield / G-spread   {row['yield_pct']:.3f} %  /  {row['spread_bps']:.1f} bps   "
        f"(mod. duration {row['mod_duration']:.2f})",
    ]
    for c in coverage:
        tag = level_tag(c)
        lines.append(
            f"  {round(c * 100):>3d}% interval      price [{row[f'price_lo_{tag}']:.4f}, "
            f"{row[f'price_hi_{tag}']:.4f}]   spread [{row[f'spread_lo_{tag}']:.1f}, "
            f"{row[f'spread_hi_{tag}']:.1f}] bps"
        )
    lines.append(
        f"  evidence           anchor={row['anchor']:.1f} bps (source {int(row['anchor_source'])}),"
        f" bucket obs={row['bucket_n']:.0f}, issuer obs={row['issuer_n']:.0f}, "
        f"own trades={row['own_n']:.0f}, calib group={row['calib_group']}"
    )
    return "\n".join(lines)


VARIANT_LABELS = {
    "baseline": "baseline",
    "nonlinear": "nonlinear spreads",
    "heavy_tail": "heavy tails + bad prints",
    "stress": "sector credit shock",
}


def benchmark_charts(results: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Cross-seed benchmark figures (README): coverage spread and accuracy per variant."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    cov = results.loc[(results["kind"] == "coverage") & (results["regime"] == "illiquid")
                      & np.isclose(results["nominal"], 0.9)]  # fmt: skip
    variants = [v for v in VARIANT_LABELS if v in set(cov["variant"])]
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.axvline(0.9, color=NEUTRAL, ls="--", lw=1.2)
    rng = np.random.default_rng(0)
    for off, (method, color, name) in zip(
        (-0.15, 0.15),
        (("mondrian", BLUE, "Conformal (Mondrian)"), ("gaussian", ORANGE, "Naive Gaussian")),
        strict=True,
    ):
        for i, v in enumerate(variants):
            x = cov.loc[(cov["variant"] == v) & (cov["method"] == method), "empirical"]
            jitter = rng.uniform(-0.06, 0.06, len(x))
            ax.scatter(x, np.full(len(x), i + off) + jitter, s=16, color=color, alpha=0.55, lw=0,
                       label=name if i == 0 else None)  # fmt: skip
            ax.plot([x.mean()] * 2, [i + off - 0.13, i + off + 0.13], color=color, lw=3)
    ax.set_yticks(range(len(variants)), [VARIANT_LABELS[v] for v in variants])
    ax.invert_yaxis()
    ax.set_xlabel("Empirical coverage of the 90 % interval (one dot per seed; bar = mean)")
    ax.set_title("Illiquid bonds: coverage across 20 independent markets", loc="left")
    ax.legend(loc="lower left", ncols=2, bbox_to_anchor=(0, -0.42))
    p = out_dir / "coverage_by_seed.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    paths.append(p)

    pt = results.loc[(results["kind"] == "point") & (results["regime"] == "illiquid")]
    means = pt.groupby(["variant", "method"])["mae_bps"].mean().unstack()
    order = ["model", "issuer curve", "last trade (stale)", "matrix pricing"]
    colors = {"model": BLUE, "issuer curve": AQUA, "last trade (stale)": "#f2a600",
              "matrix pricing": ORANGE}  # fmt: skip
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    h = 0.19
    for j, m in enumerate(order):
        y = np.arange(len(variants)) + (j - 1.5) * h
        vals = means.loc[variants, m].to_numpy()
        ax.barh(y, vals, height=h * 0.85, color=colors[m], label=m)
        if m == "model":
            for yy, vv in zip(y, vals, strict=True):
                ax.text(vv + 0.5, yy, f"{vv:.1f}", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(range(len(variants)), [VARIANT_LABELS[v] for v in variants])
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("MAE vs hidden fair spread, illiquid bonds (bps; mean of 20 seeds)")
    ax.set_title("Point accuracy against industry baselines", loc="left")
    ax.legend(loc="lower left", ncols=4, bbox_to_anchor=(0, -0.42))
    p = out_dir / "accuracy_by_variant.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    paths.append(p)
    return paths
