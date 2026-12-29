"""Bond analytics: monthly IRR, labeled annual yields, and principal WAL."""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np


def calculate_monthly_irr(
    cashflows: Sequence[float],
    price: float,
    tolerance: float = 1e-10,
    max_iter: int = 200,
) -> Optional[float]:
    """
    Monthly IRR that prices `cashflows` to `price`.

    Cash flows are assumed to arrive at the end of each month, starting in
    month 1. Returns None if the IRR is undefined.
    """
    if price <= 0.0 or len(cashflows) == 0:
        return None

    cfs = np.asarray(cashflows, dtype=float)
    if np.sum(cfs) < 1e-9:
        return None

    times = np.arange(1, len(cfs) + 1)

    def npv(monthly_rate: float) -> float:
        base = np.maximum(1.0 + monthly_rate, 0.01)
        return float(np.sum(cfs / (base**times)) - price)

    lower, upper = -0.20, 5.0
    npv_lower = npv(lower)
    npv_upper = npv(upper)

    if npv_lower * npv_upper > 0:
        return None

    for _ in range(max_iter):
        mid = (lower + upper) / 2.0
        value = npv(mid)
        if abs(value) < tolerance:
            return mid
        if value > 0.0:
            lower = mid
        else:
            upper = mid

    return (lower + upper) / 2.0


def nominal_annual_yield(monthly_irr: Optional[float]) -> Optional[float]:
    """Bond-style annual yield: monthly IRR times 12."""
    if monthly_irr is None:
        return None
    return monthly_irr * 12.0


def effective_annual_yield(monthly_irr: Optional[float]) -> Optional[float]:
    """Effective annual yield: (1 + monthly IRR) ** 12 - 1."""
    if monthly_irr is None:
        return None
    return (1.0 + monthly_irr) ** 12 - 1.0


def calculate_wal(principal_cashflows: Sequence[float]) -> Optional[float]:
    """
    Weighted average life in years.

    WAL = sum(t_years * principal_t) / sum(principal_t).
    Interest cash flows are excluded.
    """
    principals = np.asarray(principal_cashflows, dtype=float)
    total_principal = float(np.sum(principals))
    if total_principal < 1e-9:
        return None

    months = np.arange(1, len(principals) + 1)
    weighted_sum = float(np.sum((months / 12.0) * principals))
    return weighted_sum / total_principal
