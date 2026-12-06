"""End-to-end invariants of a valuation run."""

import numpy as np
import pandas as pd
import pytest
from conftest import fast_config, small_market

from illiquid.data.schema import validate
from illiquid.pipeline import level_tag, value_book

LEVELS = (0.5, 0.8, 0.9, 0.95)


def test_deterministic(data, result):
    again = value_book(data, fast_config())
    pd.testing.assert_frame_equal(result.predictions, again.predictions)


def test_every_live_bond_gets_a_finite_quote(result):
    p = result.predictions
    assert len(p) > 0
    ok = ~p["no_market_data"]
    for col in ("clean_price", "dirty_price", "spread_bps", "yield_pct", "mod_duration"):
        assert np.isfinite(p.loc[ok, col]).all(), col
    assert (p.loc[ok, "clean_price"] > 0).all()
    assert (p.loc[ok, "accrued"] >= 0).all()
    np.testing.assert_allclose(p["clean_price"] + p["accrued"], p["dirty_price"])


def test_point_inside_nested_intervals_in_both_spaces(result):
    p = result.predictions.loc[~result.predictions["no_market_data"]]
    prev_s = prev_p = None
    for c in LEVELS:
        t = level_tag(c)
        s_lo, s_hi = p[f"spread_lo_{t}"], p[f"spread_hi_{t}"]
        p_lo, p_hi = p[f"price_lo_{t}"], p[f"price_hi_{t}"]
        assert (s_lo <= p["spread_bps"]).all() and (p["spread_bps"] <= s_hi).all()
        assert (p_lo <= p["clean_price"] + 1e-9).all() and (p["clean_price"] <= p_hi + 1e-9).all()
        if prev_s is not None:
            assert (s_lo <= prev_s[0] + 1e-9).all() and (s_hi >= prev_s[1] - 1e-9).all()
            assert (p_lo <= prev_p[0] + 1e-9).all() and (p_hi >= prev_p[1] - 1e-9).all()
        prev_s, prev_p = (s_lo, s_hi), (p_lo, p_hi)


def test_coverage_identical_in_price_and_spread_space(result, market):
    """Price is monotone in yield, so 'next print inside the price band' must hold exactly
    when 'next print's spread inside the spread band' holds."""
    df = result.predictions.merge(market.truth, on="isin")
    df = df[df["in_scope"]]
    for c in LEVELS:
        t = level_tag(c)
        in_s = (df["trade_spread_bps"] >= df[f"spread_lo_{t}"]) & (
            df["trade_spread_bps"] <= df[f"spread_hi_{t}"]
        )
        in_p = (df["trade_clean_price"] >= df[f"price_lo_{t}"] - 1e-7) & (
            df["trade_clean_price"] <= df[f"price_hi_{t}"] + 1e-7
        )
        assert (in_s == in_p).mean() > 0.995  # only exact-boundary ties may differ


def test_calibration_issuers_disjoint_from_training(result):
    v = result.valuer
    train_issuers = set(v.panel.issuer_code[v.train_X["bond_idx"]])
    cal_issuers = set(v.panel.issuer_code[v.cal_X["bond_idx"]])
    assert train_issuers and cal_issuers
    assert not train_issuers & cal_issuers


def test_fit_uses_only_data_before_cutoff(result):
    v = result.valuer
    assert v.train_X["day_idx"].max() < v.fit_end
    assert v.cal_X["day_idx"].max() < v.fit_end


def test_one_calibration_draw_per_bond_and_regime(result):
    f = result.valuer.cal_frame
    assert not f.duplicated(["bond_idx", "regime"]).any()


def test_valuation_ignores_the_future(data, market):
    """Valuing as of an earlier date must be identical whether or not later trades and
    curves exist in the input -- the strongest end-to-end no-look-ahead check."""
    dates = np.sort(market.curve["date"].unique())
    val = dates[-15]
    full = value_book(data, fast_config(), valuation_date=val)
    cut = validate(
        market.bonds,
        market.trades.loc[market.trades["trade_date"] <= val],
        market.curve.loc[market.curve["date"] <= val],
    )
    trunc = value_book(cut, fast_config(), valuation_date=val)
    pd.testing.assert_frame_equal(full.predictions, trunc.predictions)


def test_unseen_sector_and_illiquid_new_issue_still_priced(market):
    bonds = market.bonds.copy()
    new = bonds.iloc[0].copy()
    new.update({"isin": "NEWISSUE01", "issuer": "BRAND-NEW", "sector": "Aviation",
                "rating": "BBB-", "issue_date": str(market.curve["date"].max())[:10]})  # fmt: skip
    bonds = pd.concat([bonds, new.to_frame().T], ignore_index=True)
    res = value_book(validate(bonds, market.trades, market.curve), fast_config())
    row = res.predictions.set_index("isin").loc["NEWISSUE01"]
    assert row["regime"] == "illiquid"
    assert np.isfinite(row["clean_price"]) and np.isfinite(row["price_lo_90"])
    assert row["issuer_n"] == 0


def test_garbage_rows_quarantined_run_completes(market):
    trades = market.trades.copy()
    junk = trades.sample(40, random_state=0).copy()
    junk["clean_price"] = junk["clean_price"].astype(object)
    junk.iloc[:10, junk.columns.get_loc("clean_price")] = "n/a"
    junk.iloc[10:20, junk.columns.get_loc("isin")] = "GHOST"
    junk.iloc[20:30, junk.columns.get_loc("clean_price")] = 0.0
    junk.iloc[30:40, junk.columns.get_loc("clean_price")] = 900.0  # absurd -> no yield
    data = validate(market.bonds, pd.concat([trades, junk], ignore_index=True), market.curve)
    res = value_book(data, fast_config())
    assert len(res.valuer.panel.rejects) >= 40
    assert np.isfinite(res.predictions["clean_price"]).all()


@pytest.mark.parametrize("method", ["split", "weighted"])
def test_alternative_methods_produce_valid_intervals(data, method):
    p = value_book(data, fast_config(method=method)).predictions
    finite = np.isfinite(p["spread_lo_90"])
    # Weighted conformal may honestly return an unbounded interval for a bond whose
    # characteristics carry more weight than the whole calibration set -- never NaN.
    assert finite.mean() >= (1.0 if method == "split" else 0.9)
    assert not p["spread_lo_90"].isna().any()
    assert (p["spread_lo_95"] <= p["spread_lo_90"]).all()
    assert (p["spread_hi_95"] >= p["spread_hi_90"]).all()


def test_contaminated_prints_degrade_gracefully():
    """5 % fat-finger prints: accuracy may degrade modestly; coverage must hold."""
    clean_m = small_market(seed=11)
    dirty_m = small_market(seed=11, bad_print_prob=0.05)
    out = {}
    for name, m in (("clean", clean_m), ("dirty", dirty_m)):
        res = value_book(validate(m.bonds, m.trades, m.curve), fast_config())
        df = res.predictions.merge(m.truth, on="isin")
        df = df[df["in_scope"]]
        mae = np.mean(np.abs(df["spread_bps"] - df["fair_spread_bps"]))
        cov = np.mean((df["trade_spread_bps"] >= df["spread_lo_90"])
                      & (df["trade_spread_bps"] <= df["spread_hi_90"]))  # fmt: skip
        out[name] = (mae, cov)
    assert out["dirty"][0] < 1.35 * out["clean"][0]
    assert out["dirty"][1] >= 0.85
