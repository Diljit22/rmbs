"""Loan-level monthly engine and deal simulation."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Sequence

import numpy as np

from rmbs.loan_pool import Loan, pool_balance
from rmbs.risk_models import DefaultModel, PrepaymentModel
from rmbs.structuring import (
    SERVICING_FEE_ANNUAL,
    Tranche,
    allocate_waterfall,
    apply_write_downs,
    reconcile_tranches_to_collateral,
)

Mode = Literal["deterministic", "monte_carlo"]


def calculate_monthly_payment(
    principal: float, annual_rate: float, months_left: int
) -> float:
    """Fully amortizing monthly payment on a fixed-rate loan."""
    if months_left <= 0 or principal <= 0.0:
        return 0.0
    monthly_rate = annual_rate / 12.0
    if monthly_rate <= 0.0:
        return principal / months_left
    denom = 1.0 - (1.0 + monthly_rate) ** (-months_left)
    if denom < 1e-12:
        return 0.0
    return monthly_rate * principal / denom


def _empty_loan_cashflow() -> Dict[str, float]:
    return {
        "interest": 0.0,
        "principal": 0.0,
        "scheduled_principal": 0.0,
        "prepayment": 0.0,
        "defaulted": 0.0,
        "recovery": 0.0,
        "loss": 0.0,
    }


def simulate_loan_month_deterministic(
    loan: Loan,
    recovery_rate: float,
    default_model: DefaultModel,
    prepayment_model: PrepaymentModel,
) -> Dict[str, float]:
    """
    Apply monthly default and SMM as fractions of remaining balance.

    Event order:
      1. Default a fraction of beginning balance
      2. Collect interest on the surviving balance
      3. Amortize scheduled principal on the surviving balance
      4. Prepay SMM of the balance left after scheduled principal
    """
    if not loan.is_active():
        return _empty_loan_cashflow()

    beginning = loan.principal
    monthly_rate = loan.rate / 12.0
    mdr = default_model.calculate_monthly_rate(loan)
    defaulted = beginning * mdr
    recovery = defaulted * recovery_rate
    loss = defaulted - recovery
    surviving = beginning - defaulted

    interest = surviving * monthly_rate
    scheduled_principal = 0.0
    prepayment = 0.0

    if surviving > 1e-8:
        months_left = loan.term_months - loan.age_months
        payment = calculate_monthly_payment(surviving, loan.rate, months_left)
        scheduled_principal = min(
            surviving, max(0.0, payment - surviving * monthly_rate)
        )
        remaining = surviving - scheduled_principal
        smm = prepayment_model.calculate_monthly_rate(loan)
        prepayment = remaining * smm

    loan.principal = max(0.0, surviving - scheduled_principal - prepayment)
    loan.age_months += 1
    loan.refresh_ltv()

    return {
        "interest": interest,
        "principal": scheduled_principal + prepayment + recovery,
        "scheduled_principal": scheduled_principal,
        "prepayment": prepayment,
        "defaulted": defaulted,
        "recovery": recovery,
        "loss": loss,
    }


def simulate_loan_month_monte_carlo(
    loan: Loan,
    recovery_rate: float,
    default_model: DefaultModel,
    prepayment_model: PrepaymentModel,
    rng: np.random.Generator,
) -> Dict[str, float]:
    """
    Loan-level Bernoulli path.

    A default removes the whole loan. A prepayment draw prepays the entire
    remaining balance after the scheduled payment.
    """
    if not loan.is_active():
        return _empty_loan_cashflow()

    monthly_rate = loan.rate / 12.0
    pd_monthly = default_model.calculate_monthly_rate(loan)
    if rng.random() < pd_monthly:
        defaulted = loan.principal
        recovery = defaulted * recovery_rate
        loan.principal = 0.0
        loan.age_months += 1
        loan.refresh_ltv()
        return {
            "interest": 0.0,
            "principal": recovery,
            "scheduled_principal": 0.0,
            "prepayment": 0.0,
            "defaulted": defaulted,
            "recovery": recovery,
            "loss": defaulted - recovery,
        }

    payment = calculate_monthly_payment(
        loan.principal, loan.rate, loan.term_months - loan.age_months
    )
    interest = loan.principal * monthly_rate
    scheduled_principal = min(loan.principal, max(0.0, payment - interest))
    prepayment = 0.0

    smm = prepayment_model.calculate_monthly_rate(loan)
    if rng.random() < smm:
        prepayment = max(0.0, loan.principal - scheduled_principal)

    loan.principal = max(0.0, loan.principal - scheduled_principal - prepayment)
    loan.age_months += 1
    loan.refresh_ltv()

    return {
        "interest": interest,
        "principal": scheduled_principal + prepayment,
        "scheduled_principal": scheduled_principal,
        "prepayment": prepayment,
        "defaulted": 0.0,
        "recovery": 0.0,
        "loss": 0.0,
    }


@dataclass
class TrancheHistory:
    interest: List[float] = field(default_factory=list)
    principal: List[float] = field(default_factory=list)
    write_down: List[float] = field(default_factory=list)
    balance: List[float] = field(default_factory=list)

    @property
    def total(self) -> List[float]:
        return [i + p for i, p in zip(self.interest, self.principal)]


@dataclass
class SimulationResult:
    mode: Mode
    months_run: int
    tranches: Dict[str, TrancheHistory]
    ending_tranches: List[Tranche]
    pool_interest: List[float]
    pool_principal: List[float]
    pool_scheduled_principal: List[float]
    pool_prepayments: List[float]
    pool_defaults: List[float]
    pool_recoveries: List[float]
    pool_losses: List[float]
    pool_balance: List[float]
    servicing_paid: List[float]
    initial_pool_balance: float

    def tranche_total_cash(self, name: str) -> float:
        history = self.tranches[name]
        return float(sum(history.total))


def run_simulation(
    loans: Sequence[Loan],
    tranches: List[Tranche],
    default_model: DefaultModel,
    prepayment_model: PrepaymentModel,
    months: int = 360,
    recovery_rate: float = 0.60,
    seed: int = 42,
    mode: Mode = "deterministic",
    servicing_fee_annual: float = SERVICING_FEE_ANNUAL,
) -> SimulationResult:
    """Run the collateral engine and sequential waterfall for up to `months`."""
    if mode not in ("deterministic", "monte_carlo"):
        raise ValueError(f"Unknown simulation mode: {mode}")

    sim_loans = copy.deepcopy(list(loans))
    rng = np.random.default_rng(seed)
    initial_pool_balance = pool_balance(sim_loans)

    for tranche in tranches:
        tranche.reset()

    histories = {tranche.name: TrancheHistory() for tranche in tranches}
    pool_interest: List[float] = []
    pool_principal: List[float] = []
    pool_scheduled_principal: List[float] = []
    pool_prepayments: List[float] = []
    pool_defaults: List[float] = []
    pool_recoveries: List[float] = []
    pool_losses: List[float] = []
    pool_balances: List[float] = []
    servicing_paid: List[float] = []

    months_run = 0
    for _ in range(months):
        if not any(loan.is_active() for loan in sim_loans):
            break

        beginning_pool = pool_balance(sim_loans)
        servicing_due = beginning_pool * servicing_fee_annual / 12.0

        totals = _empty_loan_cashflow()
        for loan in sim_loans:
            if mode == "deterministic":
                perf = simulate_loan_month_deterministic(
                    loan, recovery_rate, default_model, prepayment_model
                )
            else:
                perf = simulate_loan_month_monte_carlo(
                    loan, recovery_rate, default_model, prepayment_model, rng
                )
            for key in totals:
                totals[key] += perf[key]

        allocation = allocate_waterfall(
            totals["interest"],
            totals["principal"],
            tranches,
            servicing_due=servicing_due,
        )
        apply_write_downs(totals["loss"], tranches)
        reconcile_tranches_to_collateral(pool_balance(sim_loans), tranches)

        for tranche in tranches:
            history = histories[tranche.name]
            history.interest.append(tranche.interest_paid)
            history.principal.append(tranche.principal_paid)
            history.write_down.append(tranche.write_down)
            history.balance.append(tranche.outstanding_principal)

        pool_interest.append(totals["interest"])
        pool_principal.append(totals["principal"])
        pool_scheduled_principal.append(totals["scheduled_principal"])
        pool_prepayments.append(totals["prepayment"])
        pool_defaults.append(totals["defaulted"])
        pool_recoveries.append(totals["recovery"])
        pool_losses.append(totals["loss"])
        pool_balances.append(pool_balance(sim_loans))
        servicing_paid.append(allocation["servicing_paid"])
        months_run += 1

    return SimulationResult(
        mode=mode,
        months_run=months_run,
        tranches=histories,
        ending_tranches=tranches,
        pool_interest=pool_interest,
        pool_principal=pool_principal,
        pool_scheduled_principal=pool_scheduled_principal,
        pool_prepayments=pool_prepayments,
        pool_defaults=pool_defaults,
        pool_recoveries=pool_recoveries,
        pool_losses=pool_losses,
        pool_balance=pool_balances,
        servicing_paid=servicing_paid,
        initial_pool_balance=initial_pool_balance,
    )
