"""Waterfall order, cash conservation, and sequential principal."""

from rmbs.loan_pool import Loan
from rmbs.risk_models import ZeroDefaultModel, ZeroPrepaymentModel
from rmbs.simulation import run_simulation
from rmbs.structuring import (
    Tranche,
    allocate_waterfall,
    apply_write_downs,
    standard_structure,
)


def test_waterfall_pays_senior_interest_before_mezz_principal() -> None:
    tranches = [
        Tranche("Senior", outstanding_principal=1000.0, coupon_rate=0.06),
        Tranche("Mezz", outstanding_principal=500.0, coupon_rate=0.08),
        Tranche(
            "Equity",
            outstanding_principal=100.0,
            coupon_rate=0.00,
            is_residual=True,
        ),
    ]

    # Servicing 0. Senior interest due = 5. Mezz interest due = 3.333...
    allocate_waterfall(
        total_interest=10.0,
        total_principal=90.0,
        tranches=tranches,
        servicing_due=0.0,
    )

    assert abs(tranches[0].interest_paid - 5.0) < 1e-9
    assert abs(tranches[1].interest_paid - 500.0 * 0.08 / 12.0) < 1e-9
    assert abs(tranches[0].principal_paid - 90.0) < 1e-9
    assert tranches[1].principal_paid == 0.0


def test_zero_default_zero_prepay_conserves_cash_and_pays_senior_first() -> None:
    loans = [
        Loan(100_000.0, 0.06, 750, 0.80, 0, 360),
        Loan(200_000.0, 0.05, 680, 0.75, 12, 360),
    ]
    tranches = standard_structure(300_000.0)
    result = run_simulation(
        loans=loans,
        tranches=tranches,
        default_model=ZeroDefaultModel(),
        prepayment_model=ZeroPrepaymentModel(),
        months=24,
        recovery_rate=0.60,
        mode="deterministic",
    )

    pool_cash = sum(result.pool_interest) + sum(result.pool_principal)
    tranche_cash = sum(result.tranche_total_cash(name) for name in result.tranches)
    servicing = sum(result.servicing_paid)
    assert abs(pool_cash - (tranche_cash + servicing)) < 1e-6

    senior_principal = result.tranches["Senior"].principal
    mezz_principal = result.tranches["Mezz"].principal
    assert sum(senior_principal) > 0.0
    assert sum(mezz_principal) == 0.0
    assert result.ending_tranches[0].outstanding_principal > 0.0

    for tranche in result.ending_tranches:
        history = result.tranches[tranche.name]
        accounted = (
            sum(history.principal)
            + sum(history.write_down)
            + tranche.outstanding_principal
        )
        assert abs(accounted - tranche.initial_principal) < 1e-4


def test_write_downs_hit_equity_before_mezz() -> None:
    tranches = standard_structure(1_000.0)
    apply_write_downs(150.0, tranches)
    assert abs(tranches[2].cumulative_write_down - 100.0) < 1e-9
    assert abs(tranches[1].cumulative_write_down - 50.0) < 1e-9
    assert tranches[0].cumulative_write_down == 0.0
    assert tranches[2].outstanding_principal == 0.0

