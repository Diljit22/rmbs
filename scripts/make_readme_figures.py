"""Regenerate the figures used in the README from the packaged sample pool."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np

from rmbs.cli import SCENARIOS
from rmbs.loan_pool import load_sample_loans, pool_balance
from rmbs.metrics import calculate_monthly_irr, nominal_annual_yield
from rmbs.risk_models import LogisticDefaultModel, PSAModel
from rmbs.simulation import run_simulation
from rmbs.structuring import standard_structure
from rmbs.visualization import (
    plot_balances,
    plot_sensitivity_heatmaps,
    plot_tranche_cash_flows,
    plot_write_downs,
)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PD_VALUES = [0.01, 0.03, 0.06, 0.10]
PSA_VALUES = [50.0, 100.0, 150.0, 200.0]


def run_named_scenario(name: str):
    loans = load_sample_loans()
    tranches = standard_structure(pool_balance(loans))
    config = SCENARIOS[name]
    result = run_simulation(
        loans=loans,
        tranches=tranches,
        default_model=LogisticDefaultModel(
            base_pd_annual=config["annual_default_probability"]
        ),
        prepayment_model=PSAModel(speed=config["psa_speed"]),
        recovery_rate=config["recovery_rate"],
        mode="deterministic",
    )
    return loans, result


def sensitivity_yields(loans):
    yields = {
        "Senior": np.full((len(PD_VALUES), len(PSA_VALUES)), np.nan),
        "Mezz": np.full((len(PD_VALUES), len(PSA_VALUES)), np.nan),
        "Equity": np.full((len(PD_VALUES), len(PSA_VALUES)), np.nan),
    }
    for i, pd_annual in enumerate(PD_VALUES):
        for j, psa in enumerate(PSA_VALUES):
            tranches = standard_structure(pool_balance(loans))
            result = run_simulation(
                loans=loans,
                tranches=tranches,
                default_model=LogisticDefaultModel(base_pd_annual=pd_annual),
                prepayment_model=PSAModel(speed=psa),
                recovery_rate=0.60,
                mode="deterministic",
            )
            for tranche in tranches:
                monthly_irr = calculate_monthly_irr(
                    result.tranches[tranche.name].total,
                    tranche.initial_principal,
                )
                annual = nominal_annual_yield(monthly_irr)
                if annual is not None:
                    yields[tranche.name][i, j] = annual
    return yields


def main() -> None:
    loans, base = run_named_scenario("base")
    _, stress = run_named_scenario("stress")
    DOCS.mkdir(exist_ok=True)

    plot_tranche_cash_flows(base, DOCS / "base_cashflows.png")
    plot_balances(base, stress, DOCS / "balances.png")
    plot_write_downs({"Base": base, "Stress": stress}, DOCS / "write_downs.png")
    plot_sensitivity_heatmaps(
        PD_VALUES,
        PSA_VALUES,
        sensitivity_yields(loans),
        DOCS / "sensitivity.png",
    )
    print(f"Wrote figures to {DOCS}")


if __name__ == "__main__":
    main()
