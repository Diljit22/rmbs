"""Collateral engine checks."""

from rmbs.loan_pool import Loan, generate_loan_pool
from rmbs.risk_models import PSAModel, ZeroDefaultModel, ZeroPrepaymentModel
from rmbs.simulation import run_simulation, simulate_loan_month_deterministic
from rmbs.structuring import standard_structure


def test_deterministic_prepayment_is_a_fraction_of_remaining_balance() -> None:
    loan = Loan(100_000.0, 0.06, 720, 0.80, 30, 360)
    beginning = loan.principal
    cash = simulate_loan_month_deterministic(
        loan,
        recovery_rate=0.60,
        default_model=ZeroDefaultModel(),
        prepayment_model=PSAModel(speed=100.0),
    )
    assert cash["prepayment"] > 0.0
    assert cash["prepayment"] < beginning
    assert loan.principal > 0.0
    assert abs(
        beginning - cash["scheduled_principal"] - cash["prepayment"] - loan.principal
    ) < 1e-6


def test_ltv_falls_as_principal_amortizes() -> None:
    loan = Loan(100_000.0, 0.06, 720, 0.80, 0, 360)
    start_ltv = loan.ltv
    simulate_loan_month_deterministic(
        loan,
        recovery_rate=0.60,
        default_model=ZeroDefaultModel(),
        prepayment_model=ZeroPrepaymentModel(),
    )
    assert loan.ltv < start_ltv
    assert abs(loan.ltv - loan.principal / loan.home_value) < 1e-12


def test_generated_pool_is_reproducible() -> None:
    first = generate_loan_pool(n_loans=20, seed=42)
    second = generate_loan_pool(n_loans=20, seed=42)
    assert [loan.principal for loan in first] == [loan.principal for loan in second]


def test_monte_carlo_mode_runs() -> None:
    loans = [Loan(150_000.0, 0.05, 700, 0.75, 6, 360)]
    tranches = standard_structure(150_000.0)
    result = run_simulation(
        loans=loans,
        tranches=tranches,
        default_model=ZeroDefaultModel(),
        prepayment_model=PSAModel(speed=100.0),
        months=6,
        mode="monte_carlo",
        seed=7,
    )
    assert result.mode == "monte_carlo"
    assert result.months_run == 6
    assert len(result.tranches["Senior"].principal) == 6
