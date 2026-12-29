"""Deterministic sensitivity grid over default probability and PSA speed."""

from __future__ import annotations

from typing import List, Sequence

from rmbs.loan_pool import Loan
from rmbs.metrics import calculate_monthly_irr, calculate_wal, nominal_annual_yield
from rmbs.report import format_sensitivity_header, format_table
from rmbs.risk_models import LogisticDefaultModel, PSAModel
from rmbs.simulation import run_simulation
from rmbs.structuring import Tranche


def _cell(annual_yield, wal) -> str:
    yield_text = "n/a" if annual_yield is None else f"{annual_yield * 100:5.2f}%"
    wal_text = "n/a" if wal is None else f"{wal:4.2f}y"
    return f"{yield_text}/{wal_text}"


def run_sensitivity_grid(
    loans: Sequence[Loan],
    tranches: List[Tranche],
    default_scenarios: Sequence[float],
    psa_scenarios: Sequence[float],
    recovery_rate: float = 0.60,
    months: int = 360,
) -> str:
    """
    Simulate each default-probability / PSA pair and return a printed grid.

    The row input is LogisticDefaultModel.base_pd_annual, not a CDR.
    Prepayments use deterministic SMM.
    """
    blocks = [format_sensitivity_header(), ""]

    for tranche in tranches:
        headers = ["Annual PD"] + [f"{psa:.0f} PSA" for psa in psa_scenarios]
        rows = []
        for pd_annual in default_scenarios:
            row = [f"{pd_annual * 100:.1f}%"]
            for psa in psa_scenarios:
                result = run_simulation(
                    loans=loans,
                    tranches=tranches,
                    default_model=LogisticDefaultModel(base_pd_annual=pd_annual),
                    prepayment_model=PSAModel(speed=psa),
                    months=months,
                    recovery_rate=recovery_rate,
                    mode="deterministic",
                )
                history = result.tranches[tranche.name]
                monthly_irr = calculate_monthly_irr(
                    history.total, tranche.initial_principal
                )
                wal = calculate_wal(history.principal)
                row.append(_cell(nominal_annual_yield(monthly_irr), wal))
            rows.append(row)
        blocks.append(f"Tranche: {tranche.name}")
        blocks.append(format_table(headers, rows))
        blocks.append("")

    return "\n".join(blocks).rstrip() + "\n"
