"""Plain-text tables for scenario and sensitivity output."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from rmbs.loan_pool import Loan, pool_summary
from rmbs.metrics import (
    calculate_monthly_irr,
    calculate_wal,
    effective_annual_yield,
    nominal_annual_yield,
)
from rmbs.simulation import SimulationResult
from rmbs.structuring import SERVICING_FEE_ANNUAL, Tranche


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_pct(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.{digits}f}%"


def _fmt_num(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}"


def _pad(text: str, width: int, align: str = "right") -> str:
    if align == "left":
        return text.ljust(width)
    return text.rjust(width)


def format_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def render(row: Sequence[str], align_left_first: bool = True) -> str:
        cells = []
        for idx, cell in enumerate(row):
            align = "left" if idx == 0 and align_left_first else "right"
            cells.append(_pad(cell, widths[idx], align=align))
        return "  ".join(cells)

    line = "  ".join("-" * width for width in widths)
    out = [render(headers), line]
    out.extend(render(row) for row in rows)
    return "\n".join(out)


def tranche_metrics(
    result: SimulationResult, tranche: Tranche
) -> Dict[str, Optional[float]]:
    history = result.tranches[tranche.name]
    monthly_irr = calculate_monthly_irr(history.total, tranche.initial_principal)
    principal_paid = float(sum(history.principal))
    interest_paid = float(sum(history.interest))
    ending_balance = tranche.outstanding_principal
    principal_loss = float(sum(history.write_down)) if history.write_down else 0.0
    return {
        "principal_paid": principal_paid,
        "interest_paid": interest_paid,
        "total_cash": principal_paid + interest_paid,
        "ending_balance": ending_balance,
        "principal_loss": principal_loss,
        "wal": calculate_wal(history.principal),
        "monthly_irr": monthly_irr,
        "annual_yield": nominal_annual_yield(monthly_irr),
        "effective_annual_yield": effective_annual_yield(monthly_irr),
    }


def format_scenario_report(
    loans: Sequence[Loan],
    result: SimulationResult,
    *,
    scenario_name: str,
    source_label: str,
    annual_default_probability: float,
    psa_speed: float,
    recovery_rate: float,
    servicing_fee_annual: float = SERVICING_FEE_ANNUAL,
) -> str:
    summary = pool_summary(loans)
    lines: List[str] = [
        "RMBS sequential-pay structuring demo",
        f"Pool: {source_label}",
        (
            f"Loans: {summary['n_loans']}    "
            f"Balance: {_fmt_money(summary['balance'])}    "
            f"WAC: {_fmt_pct(summary['wac'])}    "
            f"WA FICO: {summary['wa_fico']:.0f}    "
            f"WA LTV: {_fmt_pct(summary['wa_ltv'], 1)}    "
            f"WA remaining term: {summary['wa_remaining_term']:.1f} months"
        ),
        "",
        f"Scenario: {scenario_name}",
        f"Mode: {result.mode}",
        f"Model annual default probability: {_fmt_pct(annual_default_probability)}",
        f"PSA speed: {psa_speed:.0f}",
        f"Recovery rate: {_fmt_pct(recovery_rate, 0)}",
        f"Servicing fee: {_fmt_pct(servicing_fee_annual)} annual",
        f"Months simulated: {result.months_run}",
        "",
        "Waterfall",
        "  1. Servicing fee",
        "  2. Senior interest",
        "  3. Mezzanine interest",
        "  4. Senior principal",
        "  5. Mezzanine principal",
        "  6. Equity principal",
        "  7. Remaining cash to equity as residual yield",
        "  If interest is short, principal covers the gap.",
        "  Realized losses write down equity, then mezz, then senior.",
        "  Bond principal above collateral is written down the same way.",
        "",
        "Pool collections",
    ]

    pool_rows = [
        ["Interest collected", _fmt_money(sum(result.pool_interest))],
        ["Scheduled principal", _fmt_money(sum(result.pool_scheduled_principal))],
        ["Prepayments", _fmt_money(sum(result.pool_prepayments))],
        ["Recoveries", _fmt_money(sum(result.pool_recoveries))],
        ["Defaulted balance", _fmt_money(sum(result.pool_defaults))],
        ["Realized losses", _fmt_money(sum(result.pool_losses))],
        ["Servicing fees", _fmt_money(sum(result.servicing_paid))],
        [
            "Ending pool balance",
            _fmt_money(
                result.pool_balance[-1]
                if result.pool_balance
                else summary["balance"]
            ),
        ],
    ]
    lines.append(format_table(["Item", "Amount"], pool_rows))
    lines.extend(["", "Tranche results"])

    tranche_rows = []
    for tranche in result.ending_tranches:
        metrics = tranche_metrics(result, tranche)
        tranche_rows.append(
            [
                tranche.name,
                _fmt_money(tranche.initial_principal),
                _fmt_pct(tranche.coupon_rate),
                _fmt_money(metrics["principal_paid"] or 0.0),
                _fmt_money(metrics["interest_paid"] or 0.0),
                _fmt_money(metrics["ending_balance"] or 0.0),
                _fmt_money(metrics["principal_loss"] or 0.0),
                _fmt_num(metrics["wal"]),
                _fmt_pct(metrics["monthly_irr"], 4),
                _fmt_pct(metrics["annual_yield"]),
                _fmt_pct(metrics["effective_annual_yield"]),
            ]
        )

    lines.append(
        format_table(
            [
                "Tranche",
                "Balance",
                "Coupon",
                "Principal paid",
                "Interest / residual",
                "Ending balance",
                "Write-down",
                "WAL (yrs)",
                "Monthly IRR",
                "Annual yield",
                "Effective annual",
            ],
            tranche_rows,
        )
    )
    lines.extend(
        [
            "",
            "Annual yield is 12 times the monthly IRR.",
            "Effective annual yield is (1 + monthly IRR) ** 12 - 1.",
            "WAL uses principal cash flows only.",
            "Write-down is principal loss allocated from equity upward.",
        ]
    )

    snapshots = _annual_snapshots(result)
    if snapshots:
        lines.extend(["", "Year-end balances", format_table(
            ["Year", "Pool", "Senior", "Mezz", "Equity", "Cumulative loss"],
            snapshots,
        )])

    return "\n".join(lines)


def _annual_snapshots(result: SimulationResult) -> List[List[str]]:
    if result.months_run == 0:
        return []

    rows = [
        [
            "0",
            _fmt_money(result.initial_pool_balance),
            _fmt_money(result.ending_tranches[0].initial_principal),
            _fmt_money(result.ending_tranches[1].initial_principal),
            _fmt_money(result.ending_tranches[2].initial_principal),
            _fmt_money(0.0),
        ]
    ]
    cumulative_loss = 0.0
    names = [tranche.name for tranche in result.ending_tranches]
    for month in range(result.months_run):
        cumulative_loss += result.pool_losses[month]
        if (month + 1) % 12 == 0 or month + 1 == result.months_run:
            year_label = (
                "Final" if (month + 1) % 12 else str((month + 1) // 12)
            )
            rows.append(
                [
                    year_label,
                    _fmt_money(result.pool_balance[month]),
                    _fmt_money(result.tranches[names[0]].balance[month]),
                    _fmt_money(result.tranches[names[1]].balance[month]),
                    _fmt_money(result.tranches[names[2]].balance[month]),
                    _fmt_money(cumulative_loss),
                ]
            )
    return rows


def format_sensitivity_header() -> str:
    return "\n".join(
        [
            "RMBS sensitivity grid (deterministic)",
            "Rows: model annual default probability",
            "Columns: PSA prepayment speed",
            "Cells: annual yield / WAL. Annual yield is 12 times the monthly IRR.",
            "WAL uses principal cash flows only.",
        ]
    )
