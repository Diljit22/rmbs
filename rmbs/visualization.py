"""Plots of collateral balances, tranche cash flows, and sensitivity results."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Sequence

import matplotlib.pyplot as plt
import numpy as np

from rmbs.simulation import SimulationResult

TRANCHE_COLORS = {
    "Senior": "#1f4e79",
    "Mezz": "#c47b17",
    "Equity": "#6b4c7a",
}


def _months(result: SimulationResult) -> np.ndarray:
    return np.arange(1, result.months_run + 1)


def plot_tranche_cash_flows(
    result: SimulationResult, path: Optional[Path] = None
) -> None:
    """Stacked area plot of monthly principal plus interest by tranche."""
    tranche_names = list(result.tranches.keys())
    arrays = [np.array(result.tranches[name].total) for name in tranche_names]
    max_len = max((arr.shape[0] for arr in arrays), default=0)
    data_matrix = np.zeros((max_len, len(tranche_names)))

    for idx, arr in enumerate(arrays):
        data_matrix[: arr.shape[0], idx] = arr

    months = np.arange(1, max_len + 1)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.stackplot(
        months,
        data_matrix.T,
        labels=tranche_names,
        colors=[TRANCHE_COLORS[name] for name in tranche_names],
        alpha=0.9,
    )
    ax.set_xlabel("Month")
    ax.set_ylabel("Cash flow ($)")
    ax.set_title("Monthly cash flow by tranche")
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="upper right", frameon=False)
    fig.tight_layout()
    _show_or_save(fig, path)


def plot_balances(
    base: SimulationResult,
    stress: SimulationResult,
    path: Optional[Path] = None,
) -> None:
    """Pool and tranche balances under the base and stress scenarios."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
    for ax, result, title in (
        (axes[0], base, "Base"),
        (axes[1], stress, "Stress"),
    ):
        months = _months(result)
        ax.plot(
            months,
            np.array(result.pool_balance) / 1e6,
            color="#333333",
            linewidth=2.0,
            label="Pool",
        )
        for name, history in result.tranches.items():
            ax.plot(
                months,
                np.array(history.balance) / 1e6,
                color=TRANCHE_COLORS[name],
                linewidth=1.6,
                label=name,
            )
        ax.set_title(title)
        ax.set_xlabel("Month")
        ax.grid(True, linestyle="--", alpha=0.4)
    axes[0].set_ylabel("Balance ($ millions)")
    axes[1].legend(loc="upper right", frameon=False)
    fig.suptitle("Collateral and tranche balances", y=1.02)
    fig.tight_layout()
    _show_or_save(fig, path)


def plot_write_downs(
    scenarios: Dict[str, SimulationResult], path: Optional[Path] = None
) -> None:
    """Grouped bars of tranche write-downs by scenario."""
    names = ["Senior", "Mezz", "Equity"]
    labels = list(scenarios.keys())
    x = np.arange(len(names))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    for idx, label in enumerate(labels):
        result = scenarios[label]
        values = [
            sum(result.tranches[name].write_down) / 1e6 for name in names
        ]
        offset = (idx - (len(labels) - 1) / 2.0) * width
        ax.bar(
            x + offset,
            values,
            width=width,
            label=label,
            color=["#4c78a8", "#f58518"][idx % 2],
        )

    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylabel("Write-down ($ millions)")
    ax.set_title("Principal write-downs by tranche")
    ax.legend(frameon=False)
    ax.grid(True, axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    _show_or_save(fig, path)


def plot_sensitivity_heatmaps(
    pd_values: Sequence[float],
    psa_values: Sequence[float],
    yields: Dict[str, np.ndarray],
    path: Optional[Path] = None,
) -> None:
    """Heatmaps of annual yield for each tranche."""
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
    for ax, name in zip(axes, ["Senior", "Mezz", "Equity"]):
        grid = yields[name] * 100.0
        image = ax.imshow(grid, cmap="coolwarm", aspect="auto")
        ax.set_title(name)
        ax.set_xticks(range(len(psa_values)))
        ax.set_xticklabels([f"{psa:.0f}" for psa in psa_values])
        ax.set_xlabel("PSA")
        for row in range(grid.shape[0]):
            for col in range(grid.shape[1]):
                value = grid[row, col]
                text = "n/a" if np.isnan(value) else f"{value:.1f}"
                ax.text(col, row, text, ha="center", va="center", fontsize=8)
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    axes[0].set_yticks(range(len(pd_values)))
    axes[0].set_yticklabels([f"{pd * 100:.0f}%" for pd in pd_values])
    axes[0].set_ylabel("Model annual default probability")
    fig.suptitle("Annual yield by default probability and PSA speed", y=1.03)
    fig.tight_layout()
    _show_or_save(fig, path)


def _show_or_save(fig: plt.Figure, path: Optional[Path]) -> None:
    if path is None:
        plt.show()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
