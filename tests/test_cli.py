"""CLI output checks for scenario tables and CSV loading."""

from pathlib import Path

from rmbs.cli import SCENARIOS, main
from rmbs.loan_pool import (
    load_loans_from_csv,
    load_sample_loans,
    pool_balance,
    sample_loans_path,
)
from rmbs.risk_models import LogisticDefaultModel, PSAModel
from rmbs.simulation import run_simulation
from rmbs.structuring import standard_structure


def test_packaged_sample_pool_is_larger_than_three_loans() -> None:
    loans = load_sample_loans()
    assert len(loans) >= 100


def test_csv_flag_loads_external_tape(tmp_path: Path, capsys) -> None:
    csv_path = tmp_path / "tiny.csv"
    csv_path.write_text(
        "principal,rate,fico,ltv,age_months,term_months\n"
        "100000,0.06,720,0.80,0,360\n",
        encoding="utf-8",
    )
    loans = load_loans_from_csv(csv_path)
    assert len(loans) == 1

    main(["--csv", str(csv_path), "--scenario", "base", "--months", "12"])
    output = capsys.readouterr().out
    assert "Loans: 1" in output
    assert str(csv_path) in output


def test_base_scenario_prints_labeled_yields(capsys) -> None:
    main(["--scenario", "base"])
    output = capsys.readouterr().out
    assert "Monthly IRR" in output
    assert "Annual yield" in output
    assert "Annual yield is 12 times the monthly IRR." in output
    assert "WAL uses principal cash flows only." in output
    assert "Senior" in output
    assert "Mezz" in output
    assert "Equity" in output


def test_sensitivity_labels_annual_default_probability(capsys) -> None:
    main(["--sensitivity"])
    output = capsys.readouterr().out
    assert "model annual default probability" in output
    assert "CDR" not in output
    assert "Annual PD" in output
    assert "Tranche: Senior" in output


def test_stress_scenario_equity_loses_principal_first(capsys) -> None:
    loans = load_sample_loans()
    tranches = standard_structure(pool_balance(loans))
    config = SCENARIOS["stress"]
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

    equity = result.ending_tranches[2]
    mezz = result.ending_tranches[1]
    senior = result.ending_tranches[0]
    assert equity.cumulative_write_down > 0.0
    assert equity.cumulative_write_down >= mezz.cumulative_write_down
    if senior.cumulative_write_down > 0.0:
        assert mezz.outstanding_principal <= 1e-6
        assert equity.outstanding_principal <= 1e-6
    if mezz.cumulative_write_down > 0.0:
        assert equity.cumulative_write_down + 1e-6 >= equity.initial_principal

    main(["--scenario", "stress"])
    output = capsys.readouterr().out
    assert "Write-down" in output
    assert "Equity" in output
    equity_write_down = f"{equity.cumulative_write_down:,.2f}"
    assert equity_write_down in output
    # Equity is the first tranche to lose principal; the table reports that write-down.
    assert equity.cumulative_write_down > senior.cumulative_write_down


def test_sample_csv_path_exists() -> None:
    assert sample_loans_path().exists()
