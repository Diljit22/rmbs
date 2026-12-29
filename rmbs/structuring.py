"""Tranche definitions and a sequential-pay cash-flow waterfall."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence

SERVICING_FEE_ANNUAL = 0.0025  # 25 bp on beginning pool balance


@dataclass
class Tranche:
    name: str
    outstanding_principal: float
    coupon_rate: float
    initial_principal: float = 0.0
    interest_paid: float = 0.0
    principal_paid: float = 0.0
    unpaid_interest: float = 0.0
    write_down: float = 0.0
    cumulative_write_down: float = 0.0
    is_residual: bool = False

    def __post_init__(self) -> None:
        if self.initial_principal == 0.0:
            self.initial_principal = self.outstanding_principal

    def reset(self) -> None:
        self.outstanding_principal = self.initial_principal
        self.interest_paid = 0.0
        self.principal_paid = 0.0
        self.unpaid_interest = 0.0
        self.write_down = 0.0
        self.cumulative_write_down = 0.0


def standard_structure(total_principal: float) -> List[Tranche]:
    """Illustrative 70/20/10 senior / mezzanine / residual structure."""
    senior = total_principal * 0.70
    mezz = total_principal * 0.20
    equity = total_principal * 0.10
    return [
        Tranche("Senior", senior, coupon_rate=0.04),
        Tranche("Mezz", mezz, coupon_rate=0.06),
        Tranche("Equity", equity, coupon_rate=0.00, is_residual=True),
    ]


def allocate_waterfall(
    total_interest: float,
    total_principal: float,
    tranches: Sequence[Tranche],
    servicing_due: float = 0.0,
) -> dict:
    """
    Sequential-pay waterfall.

    Interest and principal stay in separate accounts. If interest cannot
    cover servicing or a debt coupon, principal is diverted to cover the
    shortfall.

    Order:
      1. Servicing fee
      2. Senior interest, including unpaid carry
      3. Mezzanine interest, including unpaid carry
      4. Senior principal
      5. Mezzanine principal
      6. Equity principal
      7. Remaining cash to equity as residual yield
    """
    interest = max(total_interest, 0.0)
    principal = max(total_principal, 0.0)

    for tranche in tranches:
        tranche.interest_paid = 0.0
        tranche.principal_paid = 0.0
        tranche.write_down = 0.0

    servicing_paid, interest, principal = _pay_from_collections(
        max(servicing_due, 0.0), interest, principal
    )

    debt = [t for t in tranches if not t.is_residual]
    residual = next((t for t in tranches if t.is_residual), None)

    for tranche in debt:
        if tranche.outstanding_principal <= 1e-8 and tranche.unpaid_interest <= 1e-8:
            continue
        interest_due = (
            tranche.outstanding_principal * (tranche.coupon_rate / 12.0)
            + tranche.unpaid_interest
        )
        pay_interest, interest, principal = _pay_from_collections(
            interest_due, interest, principal
        )
        tranche.interest_paid = pay_interest
        tranche.unpaid_interest = interest_due - pay_interest

    pay_order = list(debt)
    if residual is not None:
        pay_order.append(residual)

    for tranche in pay_order:
        if tranche.outstanding_principal <= 1e-8 or principal <= 1e-12:
            continue
        pay_principal = min(tranche.outstanding_principal, principal)
        tranche.principal_paid = pay_principal
        tranche.outstanding_principal -= pay_principal
        principal -= pay_principal

    leftover = interest + principal
    if residual is not None and leftover > 1e-8:
        residual.interest_paid += leftover
        leftover = 0.0

    return {
        "servicing_paid": servicing_paid,
        "undistributed": leftover,
    }


def _pay_from_collections(
    amount_due: float, interest: float, principal: float
) -> tuple:
    """Pay `amount_due` from interest first, then divert principal if needed."""
    paid_from_interest = min(amount_due, interest)
    interest -= paid_from_interest
    remaining = amount_due - paid_from_interest
    paid_from_principal = min(remaining, principal)
    principal -= paid_from_principal
    return paid_from_interest + paid_from_principal, interest, principal


def apply_write_downs(realized_loss: float, tranches: Sequence[Tranche]) -> float:
    """
    Write realized collateral losses down from the residual upward.

    Equity absorbs losses first, then mezzanine, then senior.
    Returns any loss that exceeds remaining tranche principal.
    """
    remaining = max(realized_loss, 0.0)
    for tranche in reversed(list(tranches)):
        if remaining <= 1e-12 or tranche.outstanding_principal <= 1e-12:
            continue
        write_down = min(tranche.outstanding_principal, remaining)
        tranche.outstanding_principal -= write_down
        tranche.write_down += write_down
        tranche.cumulative_write_down += write_down
        remaining -= write_down
    return remaining


def reconcile_tranches_to_collateral(
    pool_balance: float, tranches: Sequence[Tranche]
) -> float:
    """
    If bond principal exceeds remaining collateral, write the gap down
    from equity upward. This captures principal diverted to cover interest.
    """
    bond_balance = sum(tranche.outstanding_principal for tranche in tranches)
    shortfall = bond_balance - max(pool_balance, 0.0)
    if shortfall <= 1e-8:
        return 0.0
    apply_write_downs(shortfall, tranches)
    return shortfall
