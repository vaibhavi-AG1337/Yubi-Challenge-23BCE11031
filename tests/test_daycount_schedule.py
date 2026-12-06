import numpy as np
import pytest

from illiquid.pricing import DayCount, add_months, coupon_schedule, year_fraction
from illiquid.pricing.schedule import is_month_end

D = np.datetime64


def yf(a, b, dc, **kw):
    return float(year_fraction(D(a), D(b), dc, **kw))


def test_act_fixed():
    assert yf("2024-01-01", "2025-01-01", DayCount.ACT_365F) == pytest.approx(366 / 365)
    assert yf("2024-01-01", "2024-07-01", DayCount.ACT_360) == pytest.approx(182 / 360)


@pytest.mark.parametrize(
    ("start", "end", "bond_basis", "eurobond"),
    [
        ("2024-01-31", "2024-03-31", 60, 60),  # D1=31->30, then D2=31->30 under both
        ("2024-01-15", "2024-03-31", 76, 75),  # bond basis keeps D2=31 when D1<30
        ("2024-02-29", "2024-08-31", 182, 181),
        ("2023-12-31", "2024-12-31", 360, 360),
    ],
)
def test_thirty_360_variants(start, end, bond_basis, eurobond):
    assert yf(start, end, DayCount.THIRTY_360) == pytest.approx(bond_basis / 360)
    assert yf(start, end, DayCount.THIRTY_E_360) == pytest.approx(eurobond / 360)


def test_act_act_isda_splits_leap_year():
    assert yf("2023-12-01", "2024-03-01", DayCount.ACT_ACT_ISDA) == pytest.approx(
        31 / 365 + 60 / 366
    )
    assert yf("2023-01-01", "2026-01-01", DayCount.ACT_ACT_ISDA) == pytest.approx(3.0)


def test_act_act_icma_regular_period_is_one_over_f():
    v = yf("2024-02-15", "2024-08-15", DayCount.ACT_ACT_ICMA,
           ref_start=D("2024-02-15"), ref_end=D("2024-08-15"), frequency=2)  # fmt: skip
    assert v == pytest.approx(0.5)
    with pytest.raises(ValueError):
        yf("2024-02-15", "2024-08-15", DayCount.ACT_ACT_ICMA)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("ACT/365", DayCount.ACT_365F), ("actual/360", DayCount.ACT_360),
     ("ACT/ACT", DayCount.ACT_ACT_ICMA), ("30/360 Bond Basis", DayCount.THIRTY_360),
     ("30E/360", DayCount.THIRTY_E_360), ("ACT/ACT-ISDA", DayCount.ACT_ACT_ISDA)],
)  # fmt: skip
def test_daycount_parse(raw, expected):
    assert DayCount.parse(raw) is expected


def test_daycount_parse_rejects_unknown():
    with pytest.raises(ValueError):
        DayCount.parse("BUS/252")


def test_add_months_clamps_and_eom():
    assert add_months(D("2024-01-31"), 1) == D("2024-02-29")
    assert add_months(D("2023-01-31"), 1) == D("2023-02-28")
    assert add_months(D("2024-02-29"), 12) == D("2025-02-28")
    assert add_months(D("2024-02-29"), 6, end_of_month=True) == D("2024-08-31")


def test_regular_schedule():
    s = coupon_schedule(D("2020-03-15"), D("2030-03-15"), 2)
    assert s[0] == D("2020-03-15") and s[-1] == D("2030-03-15")
    assert s.size == 21
    assert np.all(np.diff(s.astype(np.int64)) > 0)


def test_short_first_stub():
    issue = D("2024-05-10")
    s = coupon_schedule(issue, D("2029-08-31"), 1)
    assert s[0] < issue < s[1]
    assert np.all(s[1:] > issue)


def test_end_of_month_roll():
    s = coupon_schedule(D("2025-02-28"), D("2030-02-28"), 2)
    assert np.all(is_month_end(s[1:]))
    assert D("2029-08-31") in s


def test_zero_coupon_schedule():
    s = coupon_schedule(D("2024-01-01"), D("2029-01-01"), 0)
    assert list(s) == [D("2024-01-01"), D("2029-01-01")]


@pytest.mark.parametrize("freq", [3, 6, -1])
def test_invalid_frequency(freq):
    with pytest.raises(ValueError):
        coupon_schedule(D("2024-01-01"), D("2029-01-01"), freq)


def test_maturity_before_issue():
    with pytest.raises(ValueError):
        coupon_schedule(D("2029-01-01"), D("2024-01-01"), 2)
