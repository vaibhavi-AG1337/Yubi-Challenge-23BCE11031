"""Command-line interface: ``illiquid {generate,run,backtest,quote,bench,demo}``."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from illiquid.data.generator import VARIANTS, generate_market, make_config
from illiquid.data.io import load_market
from illiquid.data.schema import SchemaError
from illiquid.evaluation import evaluate_against_truth, evaluate_backtest
from illiquid.pipeline import METHODS, ValuationConfig, level_tag, next_trade_backtest, value_book
from illiquid.report import quote_card, write_report


def _coverage(s: str) -> tuple[float, ...]:
    vals = tuple(sorted(float(x) for x in s.split(",")))
    if not all(0 < v < 1 for v in vals):
        raise argparse.ArgumentTypeError("coverage levels must be in (0, 1), e.g. 0.8,0.9,0.95")
    return vals


def _config(args) -> ValuationConfig:
    cov = tuple(sorted(set(args.coverage) | {0.9}))  # 90 % always reported
    return ValuationConfig(
        coverage=cov, method=args.method, seed=args.seed, illiquid_days=args.illiquid_days,
        calib_fraction=args.calib_fraction,
    )  # fmt: skip


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.datetime64, pd.Timestamp)):
        return str(o)
    raise TypeError(type(o))


PRED_COLUMNS = [
    "isin", "issuer", "sector", "rating", "date", "regime", "tenor_years", "clean_price",
    "dirty_price", "accrued", "yield_pct", "spread_bps", "mod_duration", "govt_yield_pct",
]  # fmt: skip
DIAG_COLUMNS = ["anchor", "anchor_source", "bucket_n", "issuer_n", "own_days", "own_n",
                "scale_bps", "calib_group", "in_scope", "no_market_data"]  # fmt: skip


def cmd_generate(args) -> int:
    market = generate_market(make_config(args.variant, args.seed, n_issuers=args.n_issuers))
    out = market.save(args.out)
    print(f"wrote {len(market.bonds)} bonds, {len(market.trades)} trades, "
          f"{market.curve['date'].nunique()} curve dates -> {out}")  # fmt: skip
    return 0


def cmd_run(args) -> int:
    t0 = time.perf_counter()
    data = load_market(args.data)
    cfg = _config(args)
    res = value_book(data, cfg)
    pred = res.predictions
    panel = res.valuer.panel
    meta_cols = panel.bonds.set_index("isin")[["issuer", "sector", "rating"]]
    pred = pred.join(meta_cols, on="isin")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bands = [f"{k}_{level_tag(c)}" for c in cfg.coverage
             for k in ("price_lo", "price_hi", "spread_lo", "spread_hi")]  # fmt: skip
    pred[PRED_COLUMNS + bands + DIAG_COLUMNS].to_csv(out / "predictions.csv", index=False)
    panel.rejects.to_csv(out / "rejects.csv", index=False)

    metrics: dict = {}
    if data.truth is not None:
        metrics = evaluate_against_truth(pred, data.truth, cfg.coverage)
    backtest = None
    if args.backtest_days > 0:
        bt = next_trade_backtest(data, cfg, holdout_days=args.backtest_days)
        backtest = evaluate_backtest(bt, cfg.coverage)
    runtime = time.perf_counter() - t0
    meta = {
        "valuation_date": str(panel.valuation_date),
        "method": cfg.method,
        "runtime_s": runtime,
        "timings": res.timings,
        "n_bonds_valued": len(pred),
        "n_rejects": len(panel.rejects),
        "calibration_groups": res.valuer.calibrator.summary(),
        "config": asdict(cfg),
    }
    payload = {"meta": meta, "truth_metrics": metrics, "backtest": backtest}
    (out / "metrics.json").write_text(json.dumps(payload, indent=2, default=_json_default))
    write_report(out / "report.html", pred, data.truth, metrics, backtest, meta,
                 figure_dir=out / "figures")  # fmt: skip
    _print_summary(pred, metrics, backtest, meta, out)
    return 0


def _print_summary(pred, metrics, backtest, meta, out: Path) -> None:
    print(f"\nValued {len(pred)} bonds as of {meta['valuation_date']} in {meta['runtime_s']:.1f}s"
          f"  ({(pred['regime'] == 'illiquid').sum()} illiquid, "
          f"{(pred['regime'] == 'liquid').sum()} liquid; {meta['n_rejects']} input rows "
          "quarantined)")  # fmt: skip
    for regime in ("illiquid", "liquid"):
        if regime not in metrics:
            continue
        m = metrics[regime]
        pt = pd.DataFrame(m["point"]).set_index("method")["mae_bps"]
        cov = pd.DataFrame(m["coverage"])
        cells = "  ".join(f"{r.nominal:.0%}->{r.empirical:.1%}" for r in cov.itertuples())
        print(f"  [{regime:8s} n={m['n']:4d}] MAE {pt['model']:.1f} bps (matrix "
              f"{pt['matrix pricing']:.1f}, stale {pt['last trade (stale)']:.1f}) | "
              f"coverage {cells}")  # fmt: skip
    if backtest:
        for scen, m in backtest.items():
            cov = pd.DataFrame(m["coverage"])
            cells = "  ".join(f"{r.nominal:.0%}->{r.empirical:.1%}" for r in cov.itertuples())
            print(f"  [backtest {scen:7s} n={m['n']:4d}] coverage vs actual prints {cells}")
    if metrics or backtest:
        print(
            "  note: all bonds share one valuation day, so a single run's coverage varies by a\n"
            "        few points; the guarantee is on average (80-world means: bench/SUMMARY.md)"
        )
    print(f"\nOutputs: {out}/predictions.csv  metrics.json  report.html  rejects.csv  figures/")


def cmd_backtest(args) -> int:
    data = load_market(args.data)
    cfg = _config(args)
    bt = next_trade_backtest(data, cfg, holdout_days=args.backtest_days or 20)
    res = evaluate_backtest(bt, cfg.coverage)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bt.to_csv(out / "backtest_predictions.csv", index=False)
    (out / "backtest.json").write_text(json.dumps(res, indent=2, default=_json_default))
    for scen, m in res.items():
        print(scen, pd.DataFrame(m["coverage"]).round(3).to_string(index=False), sep="\n")
    return 0


def cmd_quote(args) -> int:
    path = Path(args.predictions)
    if not path.is_file():
        print(f"{path} not found - run `illiquid run` first", file=sys.stderr)
        return 2
    pred = pd.read_csv(path)
    hit = pred.loc[pred["isin"] == args.isin]
    if hit.empty:
        print(f"ISIN {args.isin} not in {path}", file=sys.stderr)
        return 1
    levels = sorted(
        {int(c.rsplit("_", 1)[1]) / 100 for c in pred.columns if c.startswith("price_lo_")}
    )
    print(quote_card(hit.iloc[0], levels))
    return 0


def cmd_demo(args) -> int:
    data_dir = Path(args.data)
    if not (data_dir / "bonds.csv").is_file():
        cmd_generate(argparse.Namespace(variant="baseline", seed=42, n_issuers=300, out=data_dir))
    rc = cmd_run(replace_ns(args, backtest_days=args.backtest_days or 20))
    if rc == 0:
        pred = pd.read_csv(Path(args.out) / "predictions.csv")
        isin = pred.loc[pred["regime"] == "illiquid", "isin"].iloc[0]
        print("\nSample quote (illiquid bond):")
        cmd_quote(argparse.Namespace(predictions=Path(args.out) / "predictions.csv", isin=isin))
    return rc


def replace_ns(ns: argparse.Namespace, **kw) -> argparse.Namespace:
    d = vars(ns).copy()
    d.update(kw)
    return argparse.Namespace(**d)


def cmd_bench(args) -> int:
    from illiquid.bench import run_bench

    run_bench(
        out=Path(args.out), seeds=range(args.seeds), variants=args.variants.split(","),
        workers=args.workers, scale=args.scale,
    )  # fmt: skip
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="illiquid", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def valuation_args(p):
        p.add_argument("--data", default="data/sample", help="dir with bonds/trades/curve.csv")
        p.add_argument("--out", default="out")
        p.add_argument("--method", choices=METHODS, default="mondrian")
        p.add_argument("--coverage", type=_coverage, default=(0.5, 0.8, 0.9, 0.95))
        p.add_argument("--illiquid-days", type=int, default=30)
        p.add_argument("--calib-fraction", type=float, default=0.4)
        p.add_argument("--seed", type=int, default=0)
        p.add_argument("--backtest-days", type=int, default=0,
                       help="also run a next-trade backtest over the last N days")  # fmt: skip

    g = sub.add_parser("generate", help="write a synthetic market (with hidden truth)")
    g.add_argument("--out", default="data/sample")
    g.add_argument("--variant", choices=sorted(VARIANTS), default="baseline")
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--n-issuers", type=int, default=300)
    g.set_defaults(fn=cmd_generate)

    r = sub.add_parser("run", help="value every live bond on the valuation date")
    valuation_args(r)
    r.set_defaults(fn=cmd_run)

    b = sub.add_parser("backtest", help="next-trade backtest against actual prints")
    valuation_args(b)
    b.set_defaults(fn=cmd_backtest)

    q = sub.add_parser("quote", help="print the quote card for one ISIN")
    q.add_argument("isin")
    q.add_argument("--predictions", default="out/predictions.csv")
    q.set_defaults(fn=cmd_quote)

    d = sub.add_parser("demo", help="generate sample data if missing, run, backtest, quote")
    valuation_args(d)
    d.set_defaults(fn=cmd_demo)

    be = sub.add_parser("bench", help="multi-seed x multi-variant statistical benchmark")
    be.add_argument("--out", default="bench")
    be.add_argument("--seeds", type=int, default=10)
    be.add_argument("--variants", default=",".join(VARIANTS))
    be.add_argument("--workers", type=int, default=8)
    be.add_argument("--scale", type=int, default=10, help="scale factor for the scaling run")
    be.set_defaults(fn=cmd_bench)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except SchemaError as e:
        print(f"input error:\n{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
