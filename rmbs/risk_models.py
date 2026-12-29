"""Default and prepayment models used by the loan-level engine."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod

from rmbs.loan_pool import Loan


class PrepaymentModel(ABC):
    """Returns a monthly prepayment rate (SMM) for a loan."""

    @abstractmethod
    def calculate_monthly_rate(self, loan: Loan) -> float:
        pass


class ConstantPrepaymentRateModel(PrepaymentModel):
    """Flat annual CPR converted to SMM."""

    def __init__(self, cpr_annual: float = 0.10):
        self.cpr_annual = min(max(cpr_annual, 0.0), 0.99)

    def calculate_monthly_rate(self, loan: Loan) -> float:
        return 1.0 - (1.0 - self.cpr_annual) ** (1.0 / 12.0)


class PSAModel(PrepaymentModel):
    """
    PSA curve: CPR rises linearly to 6% CPR at month 30, then stays flat.
    `speed` is a percent of that curve, so 100 is 100 PSA.
    """

    def __init__(self, speed: float = 100.0):
        self.speed = max(speed, 0.0)

    def calculate_monthly_rate(self, loan: Loan) -> float:
        age = max(1, loan.age_months)
        base_cpr = 0.06 * (age / 30.0) if age < 30 else 0.06
        cpr_annual = base_cpr * (self.speed / 100.0)
        cpr_annual = min(max(cpr_annual, 0.0), 0.99)
        return 1.0 - (1.0 - cpr_annual) ** (1.0 / 12.0)


class DefaultModel(ABC):
    """Returns a monthly default rate for a loan."""

    @abstractmethod
    def calculate_monthly_rate(self, loan: Loan) -> float:
        pass


class ZeroDefaultModel(DefaultModel):
    def calculate_monthly_rate(self, loan: Loan) -> float:
        return 0.0


class ZeroPrepaymentModel(PrepaymentModel):
    def calculate_monthly_rate(self, loan: Loan) -> float:
        return 0.0


class LogisticDefaultModel(DefaultModel):
    """
    Maps a base annual default probability to a monthly rate.

    The annual probability is shifted with a logistic curve using FICO and
    current LTV. This is a scoring heuristic, not a fitted credit model.
    LTV changes only because principal amortizes; home prices are constant.
    """

    def __init__(
        self,
        base_pd_annual: float = 0.03,
        fico_weight: float = -0.002,
        ltv_weight: float = 0.01,
    ):
        self.base_pd_annual = min(max(base_pd_annual, 0.0), 0.99)
        self.fico_weight = fico_weight
        self.ltv_weight = ltv_weight

    def calculate_monthly_rate(self, loan: Loan) -> float:
        if self.base_pd_annual <= 1e-9:
            return 0.0

        intercept = -math.log((1.0 / self.base_pd_annual) - 1.0 + 1e-9)
        fico_diff = loan.fico - 680
        ltv_diff_percent = (loan.ltv - 0.8) * 100.0

        z = (
            intercept
            + (self.fico_weight * fico_diff)
            + (self.ltv_weight * ltv_diff_percent)
        )
        pd_annual = 1.0 / (1.0 + math.exp(-z))
        pd_monthly = 1.0 - (1.0 - pd_annual) ** (1.0 / 12.0)
        return min(max(pd_monthly, 0.0), 1.0)
