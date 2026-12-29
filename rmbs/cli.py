"""Command-line entry for the RMBS structuring demo."""

from __future__ import annotations

import argparse
from typing import Optional, Sequence

from rmbs.loan_pool import load_loans_from_csv, load_sample_loans, pool_balance
from rmbs.report import format_scenario_report
from rmbs.risk_models import LogisticDefaultModel, PSAModel
from rmbs.sensitivity import run_sensitivity_grid
from rmbs.simulation import run_simulation
from rmbs.structuring import standard_structure

SCENARIOS = {
    "base": {
        "annual_default_probability": 0.03,
        "psa_speed": 100.0,
        "recovery_rate": 0.60,
    },
    "stress": {
        "annual_default_probability": 0.06,
        "psa_speed": 75.0,
        "recovery_rate": 0.45,
    },
    "optimistic": {
        "annual_default_probability": 0.01,
        "psa_speed": 150.0,
        "recovery_rate": 0.70,
    },
}


def parse_arguments(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sequential-pay RMBS structuring demo."
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="Path to a loan CSV. Defaults to the packaged synthetic pool.",
    )
    parser.add_argument(
        "--months",
        type=int,
        default=360,
        help="Maximum number of months to simulate.",
    )
    parser.add_argument(
        "--scenario",
        type=str,
        choices=sorted(SCENARIOS),
        default="base",
        help="Assumption set for a single run.",
    )
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="Print the default-probability / PSA sensitivity grid.",
    )
    parser.add_argument(
        "--monte-carlo",
        action="store_true",
        help="Use loan-level random default and all-or-nothing prepayment draws.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for Monte Carlo mode.",
    )
    parser.add_argument(
        "--show-plot",
        action="store_true",
        help="Show a stacked cash-flow chart after a single scenario.",
    )
    return parser.parse_args(argv)


def load_pool(csv_path: Optional[str]):
    if csv_path:
        loans = load_loans_from_csv(csv_path)
        return loans, csv_path
    return load_sample_loans(), "packaged sample_loans.csv"


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_arguments(argv)
    loans, source_label = load_pool(args.csv)
    tranches = standard_structure(pool_balance(loans))
    mode = "monte_carlo" if args.monte_carlo else "deterministic"

    if args.sensitivity:
        if args.monte_carlo:
            print("Sensitivity uses the deterministic path; --monte-carlo is ignored.")
        grid = run_sensitivity_grid(
            loans=loans,
            tranches=tranches,
            default_scenarios=[0.01, 0.03, 0.06, 0.10],
            psa_scenarios=[50.0, 100.0, 150.0, 200.0],
            months=args.months,
        )
        print(grid, end="")
        return

    config = SCENARIOS[args.scenario]
    result = run_simulation(
        loans=loans,
        tranches=tranches,
        default_model=LogisticDefaultModel(
            base_pd_annual=config["annual_default_probability"]
        ),
        prepayment_model=PSAModel(speed=config["psa_speed"]),
        months=args.months,
        recovery_rate=config["recovery_rate"],
        seed=args.seed,
        mode=mode,
    )
    print(
        format_scenario_report(
            loans,
            result,
            scenario_name=args.scenario,
            source_label=source_label,
            annual_default_probability=config["annual_default_probability"],
            psa_speed=config["psa_speed"],
            recovery_rate=config["recovery_rate"],
        )
    )

    if args.show_plot:
        from rmbs.visualization import plot_tranche_cash_flows

        plot_tranche_cash_flows(result)


if __name__ == "__main__":
    main()
