"""Loan records and helpers for loading or generating a collateral pool."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Iterable, List, Sequence, Union

import numpy as np

PathLike = Union[str, Path]


@dataclass
class Loan:
    """A single fixed-rate residential mortgage."""

    principal: float
    rate: float
    fico: int
    ltv: float
    age_months: int
    term_months: int
    home_value: float = 0.0

    def __post_init__(self) -> None:
        if self.principal < 0.0:
            raise ValueError(f"Principal cannot be negative. Got: {self.principal}")
        if not (300 <= self.fico <= 850):
            raise ValueError(f"FICO must be between 300 and 850. Got: {self.fico}")
        if not (0.0 <= self.ltv <= 2.0):
            raise ValueError(f"LTV must be between 0.0 and 2.0. Got: {self.ltv}")
        if self.age_months < 0:
            raise ValueError(f"Age cannot be negative. Got: {self.age_months}")
        if self.term_months <= 0:
            raise ValueError(f"Term must be greater than zero. Got: {self.term_months}")
        if self.home_value <= 0.0:
            if self.ltv > 0.0:
                self.home_value = self.principal / self.ltv
            else:
                self.home_value = 0.0

    def is_active(self) -> bool:
        return (self.principal > 1e-8) and (self.age_months < self.term_months)

    def refresh_ltv(self) -> None:
        """Update LTV from the current balance. Home value stays constant."""
        if self.home_value > 0.0:
            self.ltv = max(0.0, self.principal / self.home_value)
        else:
            self.ltv = 0.0


def _loans_from_reader(reader: csv.DictReader, source: str) -> List[Loan]:
    loans: List[Loan] = []
    for row_idx, row in enumerate(reader, start=1):
        try:
            loans.append(
                Loan(
                    principal=float(row["principal"]),
                    rate=float(row["rate"]),
                    fico=int(row["fico"]),
                    ltv=float(row["ltv"]),
                    age_months=int(row["age_months"]),
                    term_months=int(row["term_months"]),
                )
            )
        except (ValueError, KeyError) as exc:
            raise ValueError(
                f"Error parsing row {row_idx} in {source}: {row}. Details: {exc}"
            ) from exc
    if not loans:
        raise ValueError(f"No loans found in {source}")
    return loans


def load_loans_from_csv(csv_path: PathLike) -> List[Loan]:
    """
    Load loans from a CSV with headers:
    principal,rate,fico,ltv,age_months,term_months
    """
    with open(csv_path, mode="r", newline="", encoding="utf-8") as handle:
        return _loans_from_reader(csv.DictReader(handle), source=str(csv_path))


def sample_loans_path() -> Path:
    """Return the packaged synthetic loan tape path when running from a checkout."""
    return Path(__file__).resolve().parent / "data" / "sample_loans.csv"


def load_sample_loans() -> List[Loan]:
    resource = files("rmbs").joinpath("data/sample_loans.csv")
    with resource.open("r", encoding="utf-8") as handle:
        return _loans_from_reader(
            csv.DictReader(handle), source="packaged sample_loans.csv"
        )


def generate_loan_pool(n_loans: int = 100, seed: int = 42) -> List[Loan]:
    """Generate a synthetic pool. The packaged sample tape uses n_loans=100, seed=42."""
    rng = np.random.default_rng(seed)
    loans: List[Loan] = []
    for _ in range(n_loans):
        principal = float(rng.integers(100_000, 500_000))
        rate = float(rng.choice([0.04, 0.045, 0.05, 0.055, 0.06]))
        fico = int(rng.integers(600, 850))
        ltv = float(rng.uniform(0.5, 0.95))
        age_months = int(rng.integers(0, 60))
        term_months = 360
        loans.append(Loan(principal, rate, fico, ltv, age_months, term_months))
    return loans


def write_loans_to_csv(loans: Sequence[Loan], csv_path: PathLike) -> None:
    fieldnames = ["principal", "rate", "fico", "ltv", "age_months", "term_months"]
    with open(csv_path, mode="w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for loan in loans:
            writer.writerow(
                {
                    "principal": f"{loan.principal:.2f}",
                    "rate": f"{loan.rate:.4f}",
                    "fico": loan.fico,
                    "ltv": f"{loan.ltv:.4f}",
                    "age_months": loan.age_months,
                    "term_months": loan.term_months,
                }
            )


def pool_balance(loans: Iterable[Loan]) -> float:
    return float(sum(loan.principal for loan in loans))


def pool_summary(loans: Sequence[Loan]) -> dict:
    """Balance-weighted collateral statistics."""
    balance = pool_balance(loans)
    if balance <= 0.0:
        return {
            "n_loans": len(loans),
            "balance": 0.0,
            "wac": 0.0,
            "wa_fico": 0.0,
            "wa_ltv": 0.0,
            "wa_remaining_term": 0.0,
        }

    wac = sum(loan.principal * loan.rate for loan in loans) / balance
    wa_fico = sum(loan.principal * loan.fico for loan in loans) / balance
    wa_ltv = sum(loan.principal * loan.ltv for loan in loans) / balance
    wa_remaining_term = (
        sum(loan.principal * (loan.term_months - loan.age_months) for loan in loans)
        / balance
    )
    return {
        "n_loans": len(loans),
        "balance": balance,
        "wac": wac,
        "wa_fico": wa_fico,
        "wa_ltv": wa_ltv,
        "wa_remaining_term": wa_remaining_term,
    }
