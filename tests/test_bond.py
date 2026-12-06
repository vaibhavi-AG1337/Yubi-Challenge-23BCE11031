import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from illiquid.pricing import BondBook, BondPricer, BondSpec, DayCount

D = np.datetime64
DCS = list(DayCount)


def bond(coupon=0.08, freq=2, issue="2020-03-15", mat="2030-03-15", dc=DayCount.THIRTY_360):
    return BondPricer(BondSpec("T", coupon, freq, D(issue), D(mat), dc))


@st.composite
def bond_and_settle(draw):
    freq = draw(st.sampled_from([0, 1, 2, 4, 12]))
    coupon = 0.0 if freq == 0 else draw(st.floats(0.0, 0.2))
    dc = draw(st.sampled_from(DCS))
    issue = D("2015-01-01") + np.timedelta64(draw(st.integers(0, 3000)), "D")
    life = draw(st.integers(40, 30 * 365))
    mat = issue + np.timedelta64(life, "D")
    settle = issue + np.timedelta64(draw(st.integers(0, life - 1)), "D")
    return BondPricer(BondSpec("H", coupon, freq, issue, mat, dc)), settle


@settings(max_examples=300, deadline=None)
@given(bond_and_settle(), st.floats(-0.02, 0.40))
def test_price_yield_roundtrip(bs, y):
    p, settle = bs
    clean = p.clean_price(settle, y)
    assert np.all(np.isfinite(clean))
    back = p.ytm_from_clean(settle, clean)
    assert back[0] == pytest.approx(y, abs=1e-9)


@settings(max_examples=200, deadline=None)
@given(bond_and_settle(), st.floats(-0.01, 0.30), st.floats(1e-4, 0.05))
def test_price_strictly_decreasing_and_convex(bs, y, dy):
    p, settle = bs
    p0, d1, d2 = p.risk(settle, y)
    p1 = p.dirty_price(settle, y + dy)
    assert p1[0] < p0[0]
    assert d1[0] < 0 < d2[0]


@settings(max_examples=150, deadline=None)
@given(bond_and_settle(), st.floats(0.0, 0.25))
def test_analytic_duration_matches_finite_difference(bs, y):
    p, settle = bs
    h = 1e-6
    fd = -(p.dirty_price(settle, y + h) - p.dirty_price(settle, y - h)) / (2 * h)
    fd /= p.dirty_price(settle, y)
    assert p.modified_duration(settle, y)[0] == pytest.approx(fd[0], rel=1e-5, abs=1e-8)


@pytest.mark.parametrize("dc", [DayCount.THIRTY_360, DayCount.ACT_ACT_ICMA])
@pytest.mark.parametrize("freq", [1, 2, 4, 12])
def test_par_bond_prices_at_par_on_coupon_date(dc, freq):
    p = bond(0.0735, freq, "2021-06-30", "2031-06-30", dc)
    settle = p.pay_date[3]
    assert p.accrued(settle)[0] == 0.0
    assert p.clean_price(settle, 0.0735)[0] == pytest.approx(100.0, abs=1e-10)


def test_clean_plus_accrued_is_dirty_and_accrual_grows():
    p = bond()
    s = np.array(["2025-03-16", "2025-06-15", "2025-09-14"], dtype="datetime64[D]")
    acc = p.accrued(s)
    assert np.all(np.diff(acc) > 0)
    assert acc[1] == pytest.approx(2.0)  # 30/360: 3 of 6 months of a 4.00 coupon
    np.testing.assert_allclose(p.clean_price(s, 0.07) + acc, p.dirty_price(s, 0.07))


def test_coupon_paid_on_settlement_date_belongs_to_seller():
    p = bond()
    before = p.dirty_price(D("2025-03-14"), 0.08)[0]
    on = p.dirty_price(D("2025-03-15"), 0.08)[0]
    assert before - on == pytest.approx(4.0, abs=0.05)
    assert p.accrued(D("2025-03-15"))[0] == 0.0


def test_short_stub_coupon_and_accrual():
    p = bond(0.09, 1, "2024-05-10", "2029-08-31", DayCount.ACT_ACT_ICMA)
    days_stub = (D("2024-08-31") - D("2024-05-10")).astype(int)
    days_period = (D("2024-08-31") - D("2023-08-31")).astype(int)
    assert p.coupon_amount[0] == pytest.approx(9.0 * days_stub / days_period)
    assert p.accrued(D("2024-05-10"))[0] == 0.0


def test_zero_coupon_closed_form():
    p = bond(0.0, 0, "2024-01-01", "2029-01-01", DayCount.ACT_365F)
    t = 1827 / 365
    assert p.clean_price(D("2024-01-01"), 0.07)[0] == pytest.approx(100 / 1.07**t)
    assert p.accrued(D("2026-01-01"))[0] == 0.0


def test_settlement_outside_life_raises():
    p = bond()
    for s in ("2020-03-14", "2030-03-15", "2031-01-01"):
        with pytest.raises(ValueError):
            p.clean_price(D(s), 0.05)


def test_unreachable_price_gives_nan_not_garbage():
    p = bond()
    assert np.isnan(p.ytm_from_clean(D("2025-01-10"), 1e6)[0])


def test_bad_spec_rejected():
    with pytest.raises(ValueError):
        BondSpec("X", 0.05, 3, D("2020-01-01"), D("2025-01-01"))
    with pytest.raises(ValueError):
        BondSpec("X", -0.01, 2, D("2020-01-01"), D("2025-01-01"))
    with pytest.raises(ValueError):
        BondSpec("X", 0.05, 2, D("2025-01-01"), D("2020-01-01"))


def test_book_vectorised_parity_with_scalar_loop(rng):
    specs = [
        BondSpec(f"B{i}", float(rng.uniform(0, 0.12)), int(f), D("2021-01-15"),
                 D("2021-01-15") + np.timedelta64(int(rng.integers(700, 4000)), "D"), dc)
        for i, (f, dc) in enumerate(zip(rng.choice([0, 1, 2, 4, 12], 40),
                                        rng.choice(DCS, 40), strict=True))
    ]  # fmt: skip
    book = BondBook(specs)
    idx = rng.integers(0, 40, 500)
    settle = D("2022-03-01") + rng.integers(0, 200, 500).astype("timedelta64[D]")
    y = rng.uniform(0.0, 0.15, 500)
    vec = book.clean_from_yield(idx, settle, y)
    loop = [book.pricers[i].clean_price(s, yy)[0] for i, s, yy in zip(idx, settle, y, strict=True)]
    np.testing.assert_allclose(vec, loop, rtol=0, atol=1e-12)
    np.testing.assert_allclose(book.ytm_from_clean(idx, settle, vec), y, atol=1e-9)
