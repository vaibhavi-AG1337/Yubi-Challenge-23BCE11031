"""Load a market-data directory (bonds.csv, trades.csv, curve.csv[, truth.csv])."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from illiquid.data.schema import MarketData, SchemaError, validate

REQUIRED_FILES = ("bonds.csv", "trades.csv", "curve.csv")


def load_market(directory: str | Path) -> MarketData:
    d = Path(directory)
    missing = [f for f in REQUIRED_FILES if not (d / f).is_file()]
    if missing:
        raise SchemaError(f"{d}: missing input file(s): {', '.join(missing)}")
    frames = {f: pd.read_csv(d / f) for f in REQUIRED_FILES}
    truth = None
    if (d / "truth.csv").is_file():
        truth = pd.read_csv(d / "truth.csv", parse_dates=["valuation_date"])
    return validate(frames["bonds.csv"], frames["trades.csv"], frames["curve.csv"], truth)
