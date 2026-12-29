"""Payment, WAL, and yield checks."""

import numpy as np

from rmbs.metrics import (
    calculate_monthly_irr,
    calculate_wal,
    nominal_annual_yield,
)
from rmbs.simulation import calculate_monthly_payment


def test_monthly_payment_on_standard_30_year_loan() -> None:
    payment = calculate_monthly_payment(100_000.0, 0.06, 360)
    assert abs(payment - 599.55) < 0.01


def test_wal_matches_hand_calculation_on_principal_schedule() -> None:
    # Principal of 100 at months 12, 24, and 36.
    # WAL = (1*100 + 2*100 + 3*100) / 300 = 2.0 years.
    principal = np.zeros(36)
    principal[11] = 100.0
    principal[23] = 100.0
    principal[35] = 100.0
    wal = calculate_wal(principal)
    assert wal is not None
    assert abs(wal - 2.0) < 1e-12


def test_wal_ignores_interest() -> None:
    principal = np.array([0.0, 0.0, 1_000.0])
    interest = np.array([50.0, 50.0, 50.0])
    wal_principal = calculate_wal(principal)
    wal_total = calculate_wal(principal + interest)
    assert wal_principal == 0.25
    assert wal_total != wal_principal


def test_par_bond_yield_matches_coupon_on_nominal_annual_basis() -> None:
    coupon_annual = 0.04
    monthly_coupon = 100.0 * coupon_annual / 12.0
    cashflows = [monthly_coupon] * 11 + [100.0 + monthly_coupon]
    monthly_irr = calculate_monthly_irr(cashflows, price=100.0)
    annual_yield = nominal_annual_yield(monthly_irr)
    assert monthly_irr is not None
    assert annual_yield is not None
    assert abs(monthly_irr - coupon_annual / 12.0) < 1e-8
    assert abs(annual_yield - coupon_annual) < 1e-6
