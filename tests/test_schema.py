import pandas as pd
import pytest

from illiquid.data.schema import SchemaError, normalize_rating, validate


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("AAA", "AAA"), ("CRISIL AA+", "AA+"), ("AA (CE)", "AA"), ("icra a-", "A-"),
     ("CARE BBB+ / Stable", "BBB+"), ("AA plus", "AA+"), ("A1+", None), ("XYZ", None),
     (None, None), ("", None), ("D", "D")],
)  # fmt: skip
def test_normalize_rating(raw, expected):
    assert normalize_rating(raw) == expected


def test_missing_columns_are_fatal_and_all_listed(market):
    with pytest.raises(SchemaError) as e:
        validate(market.bonds.drop(columns=["rating", "coupon_pct"]), market.trades, market.curve)
    assert "rating" in str(e.value) and "coupon_pct" in str(e.value)


def test_row_level_problems_are_quarantined_not_fatal(market):
    bonds = market.bonds.copy()
    good = bonds.iloc[0].copy()
    bad_rows = []
    for patch in (
        {"isin": good["isin"]},  # duplicate
        {"isin": "BADRATING", "rating": "A1+"},
        {"isin": "BADDC", "day_count": "BUS/252"},
        {"isin": "BADFREQ", "frequency": 3},
        {"isin": "BACKWARDS", "maturity_date": "2000-01-01"},
        {"isin": "BADCPN", "coupon_pct": 75},
    ):
        r = good.copy()
        for k, v in patch.items():
            r[k] = v
        bad_rows.append(r)
    bonds = pd.concat([bonds, pd.DataFrame(bad_rows)], ignore_index=True)

    trades = market.trades.copy()
    t0 = trades.iloc[0]
    extra = pd.DataFrame(
        [
            {**t0, "isin": "UNKNOWN"},
            {**t0, "clean_price": -5.0},
            {**t0, "clean_price": "abc"},
            {**t0, "trade_date": "not-a-date"},
            {**t0, "trade_date": "1999-01-04"},  # no curve that day / before issue
        ]
    )
    trades = pd.concat([trades, extra], ignore_index=True)
    out = validate(bonds, trades, market.curve)
    assert len(out.bonds) == len(market.bonds)
    assert len(out.trades) == len(market.trades)
    reasons = set(out.rejects["reason"])
    for frag in ("duplicate", "rating", "day-count", "frequency", "maturity", "coupon",
                 "unknown", "non-positive", "unparseable trade date", "curve"):  # fmt: skip
        assert any(frag in r for r in reasons), frag


def test_curve_dates_with_one_tenor_rejected(market):
    curve = market.curve.copy()
    lonely = pd.DataFrame([{"date": "2030-01-01", "tenor_years": 5.0, "yield_pct": 6.5}])
    out = validate(market.bonds, market.trades, pd.concat([curve, lonely], ignore_index=True))
    assert (out.rejects["reason"] == "curve date with fewer than 2 tenors").sum() == 1


def test_empty_curve_is_fatal(market):
    with pytest.raises(SchemaError):
        validate(market.bonds, market.trades, market.curve.iloc[:0])


def test_optional_columns_defaulted(market):
    out = validate(market.bonds.drop(columns=["issue_size_cr", "secured"]),
                   market.trades.drop(columns=["size_cr"]), market.curve)  # fmt: skip
    assert out.bonds["issue_size_cr"].isna().all()
    assert (out.bonds["secured"] == 0).all()
