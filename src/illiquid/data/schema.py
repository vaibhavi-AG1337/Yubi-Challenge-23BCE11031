"""Input contract and validation.

Philosophy: *structural* problems (missing columns, unusable curve) are fatal and raise
``SchemaError`` with every problem listed. *Row-level* problems (a bad print, an unknown
ISIN, a trade after maturity) are quarantined into a ``rejects`` table with a reason and
the pipeline continues -- one bad row from an evaluator's file must never take the
valuation run down.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from illiquid.pricing.daycount import DayCount
from illiquid.pricing.schedule import VALID_FREQUENCIES

RATING_SCALE = (
    "AAA", "AA+", "AA", "AA-", "A+", "A", "A-",
    "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "C", "D",
)  # fmt: skip
RATING_ORD = {r: i for i, r in enumerate(RATING_SCALE)}

BOND_COLUMNS = {
    "isin": "unique instrument id",
    "issuer": "issuer id (bonds of one issuer share credit risk)",
    "sector": "industry sector",
    "rating": "long-term credit rating, e.g. 'AA+', 'CRISIL AA (CE)'",
    "coupon_pct": "annual coupon in percent (0 for zero-coupon)",
    "frequency": "coupons per year: 0, 1, 2, 4 or 12",
    "day_count": "ACT/365F, ACT/360, ACT/ACT-ISDA, ACT/ACT-ICMA, 30/360, 30E/360",
    "issue_date": "YYYY-MM-DD",
    "maturity_date": "YYYY-MM-DD",
}
BOND_OPTIONAL = {"issue_size_cr": np.nan, "secured": 0}
TRADE_COLUMNS = {"trade_date": "YYYY-MM-DD", "isin": "instrument id", "clean_price": "per 100"}
TRADE_OPTIONAL = {"size_cr": np.nan}
CURVE_COLUMNS = {"date": "YYYY-MM-DD", "tenor_years": "years", "yield_pct": "percent"}

_AGENCIES = r"^(CRISIL|ICRA|CARE|IND|INDIA\s*RATINGS|BWR|BRICKWORK|ACUITE|FITCH|S&P|MOODY'?S)\s*"
_RATING_RE = re.compile(r"^(AAA|AA|A|BBB|BB|B|C|D)([+-]?)$")


class SchemaError(ValueError):
    """Structural input problem that makes a valuation run impossible."""


def normalize_rating(raw: object) -> str | None:
    """'CRISIL AA+ (CE)' -> 'AA+'. Returns None for unparseable / short-term ratings."""
    if not isinstance(raw, str):
        return None
    s = re.sub(_AGENCIES, "", raw.strip().upper())
    s = re.sub(r"\(.*?\)", "", s)  # (CE), (SO), (Stable) ...
    s = s.replace("PLUS", "+").replace("MINUS", "-")
    s = re.sub(r"[\s/]+", "", s)
    s = re.sub(r"(STABLE|POSITIVE|NEGATIVE|WATCH.*)$", "", s)
    m = _RATING_RE.match(s)
    if not m:
        return None
    rating = m.group(1) + m.group(2)
    return rating if rating in RATING_ORD else None


@dataclass
class MarketData:
    bonds: pd.DataFrame
    trades: pd.DataFrame
    curve: pd.DataFrame
    rejects: pd.DataFrame
    truth: pd.DataFrame | None = None


class _Rejects:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, source: str, frame: pd.DataFrame, mask: pd.Series, reason: str) -> None:
        for idx, row in frame.loc[mask].iterrows():
            self.rows.append(
                {"source": source, "row": int(idx), "isin": row.get("isin", ""), "reason": reason}
            )

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=["source", "row", "isin", "reason"])


def _require(df: pd.DataFrame, cols: dict, name: str) -> list[str]:
    missing = [c for c in cols if c not in df.columns]
    return [f"{name}: missing required column '{c}' ({cols[c]})" for c in missing]


def _to_date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce", format="mixed").dt.normalize()


def validate(
    bonds: pd.DataFrame,
    trades: pd.DataFrame,
    curve: pd.DataFrame,
    truth: pd.DataFrame | None = None,
) -> MarketData:
    problems = (
        _require(bonds, BOND_COLUMNS, "bonds.csv")
        + _require(trades, TRADE_COLUMNS, "trades.csv")
        + _require(curve, CURVE_COLUMNS, "curve.csv")
    )
    if problems:
        raise SchemaError("\n".join(problems))
    rej = _Rejects()
    curve = _validate_curve(curve.copy(), rej)
    bonds = _validate_bonds(bonds.copy(), rej)
    trades = _validate_trades(trades.copy(), bonds, curve, rej)
    if bonds.empty:
        raise SchemaError("bonds.csv: no valid bonds after validation")
    return MarketData(bonds, trades, curve, rej.frame(), truth)


def _validate_curve(curve: pd.DataFrame, rej: _Rejects) -> pd.DataFrame:
    curve["date"] = _to_date(curve["date"])
    curve["tenor_years"] = pd.to_numeric(curve["tenor_years"], errors="coerce")
    curve["yield_pct"] = pd.to_numeric(curve["yield_pct"], errors="coerce")
    bad = (
        curve["date"].isna()
        | ~np.isfinite(curve["tenor_years"])
        | (curve["tenor_years"] <= 0)
        | ~np.isfinite(curve["yield_pct"])
        | (curve["yield_pct"].abs() > 50)
    )
    rej.add("curve", curve, bad, "unparseable or implausible curve point")
    curve = curve.loc[~bad].drop_duplicates(["date", "tenor_years"], keep="last")
    n_pts = curve.groupby("date")["tenor_years"].transform("size")
    thin = n_pts < 2
    rej.add("curve", curve, thin, "curve date with fewer than 2 tenors")
    curve = curve.loc[~thin]
    if curve.empty:
        raise SchemaError("curve.csv: no usable dates (need >= 2 tenors per date)")
    return curve.sort_values(["date", "tenor_years"]).reset_index(drop=True)


def _validate_bonds(bonds: pd.DataFrame, rej: _Rejects) -> pd.DataFrame:
    for col, default in BOND_OPTIONAL.items():
        if col not in bonds.columns:
            bonds[col] = default
    bonds["isin"] = bonds["isin"].astype(str).str.strip()
    bonds["issuer"] = bonds["issuer"].astype(str).str.strip()
    bonds["sector"] = (
        bonds["sector"].fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    )
    bonds["rating"] = bonds["rating"].map(normalize_rating)
    bonds["coupon_pct"] = pd.to_numeric(bonds["coupon_pct"], errors="coerce")
    bonds["frequency"] = pd.to_numeric(bonds["frequency"], errors="coerce")
    bonds["issue_date"] = _to_date(bonds["issue_date"])
    bonds["maturity_date"] = _to_date(bonds["maturity_date"])
    bonds["issue_size_cr"] = pd.to_numeric(bonds["issue_size_cr"], errors="coerce")
    bonds.loc[bonds["issue_size_cr"] <= 0, "issue_size_cr"] = np.nan
    secured = bonds["secured"].astype(str).str.strip().str.lower()
    bonds["secured"] = secured.isin({"1", "true", "yes", "y", "secured"}).astype(np.int8)

    def parse_dc(x: object) -> str | None:
        try:
            return str(DayCount.parse(str(x)))
        except ValueError:
            return None

    bonds["day_count"] = bonds["day_count"].map(parse_dc)
    checks = [
        (bonds["isin"].duplicated(keep="first"), "duplicate ISIN (first kept)"),
        (bonds["rating"].isna(), "unparseable or unsupported rating"),
        (~bonds["coupon_pct"].between(0, 50), "coupon outside [0, 50] %"),
        (~bonds["frequency"].isin(VALID_FREQUENCIES), "frequency not in {0,1,2,4,12}"),
        (bonds["day_count"].isna(), "unknown day-count convention"),
        (bonds["issue_date"].isna() | bonds["maturity_date"].isna(), "unparseable dates"),
        (bonds["maturity_date"] <= bonds["issue_date"], "maturity on/before issue"),
    ]
    bad = pd.Series(False, index=bonds.index)
    for mask, reason in checks:
        mask = mask.fillna(True) & ~bad
        rej.add("bonds", bonds, mask, reason)
        bad |= mask
    bonds = bonds.loc[~bad].copy()
    bonds["frequency"] = bonds["frequency"].astype(np.int64)
    bonds["rating_ord"] = bonds["rating"].map(RATING_ORD).astype(np.int64)
    return bonds.reset_index(drop=True)


def _validate_trades(
    trades: pd.DataFrame, bonds: pd.DataFrame, curve: pd.DataFrame, rej: _Rejects
) -> pd.DataFrame:
    for col, default in TRADE_OPTIONAL.items():
        if col not in trades.columns:
            trades[col] = default
    trades["isin"] = trades["isin"].astype(str).str.strip()
    trades["trade_date"] = _to_date(trades["trade_date"])
    trades["clean_price"] = pd.to_numeric(trades["clean_price"], errors="coerce")
    trades["size_cr"] = pd.to_numeric(trades["size_cr"], errors="coerce")
    life = bonds.set_index("isin")[["issue_date", "maturity_date"]]
    issue = trades["isin"].map(life["issue_date"])
    maturity = trades["isin"].map(life["maturity_date"])
    curve_dates = set(curve["date"].unique())
    checks = [
        (~trades["isin"].isin(life.index), "unknown or rejected ISIN"),
        (trades["trade_date"].isna(), "unparseable trade date"),
        (~np.isfinite(trades["clean_price"]) | (trades["clean_price"] <= 0), "non-positive price"),
        (trades["clean_price"] > 1000, "price above 10x face"),
        (~trades["trade_date"].isin(curve_dates), "no government curve for trade date"),
        (trades["trade_date"] < issue, "trade before issue date"),
        (trades["trade_date"] >= maturity, "trade on/after maturity"),
    ]
    bad = pd.Series(False, index=trades.index)
    for mask, reason in checks:
        mask = mask.fillna(True) & ~bad
        rej.add("trades", trades, mask, reason)
        bad |= mask
    return (
        trades.loc[~bad].sort_values(["trade_date", "isin"], kind="stable").reset_index(drop=True)
    )
