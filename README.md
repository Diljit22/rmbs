# RMBS structuring demo

This Python demo prices a simple sequential-pay residential mortgage deal. It reads a loan tape, projects monthly collateral cash flows, sends those collections through a senior / mezzanine / equity waterfall, and reports WAL, yield, and write-downs.

The default collateral is a packaged synthetic pool of 100 fixed-rate loans. Load another tape with `--csv`.

```mermaid
flowchart LR
  tape[Loan tape] --> engine[Monthly loan engine]
  engine --> collections[Interest, principal, recoveries, losses]
  collections --> waterfall[Sequential waterfall]
  waterfall --> tranches[Senior / Mezz / Equity]
  tranches --> analytics[WAL, yield, write-downs]
```

## What the demo does

- Amortizes each loan monthly.
- Applies defaults and prepayments at the loan level.
- Pays a 25 bp annual servicing fee.
- Runs a sequential-pay waterfall.
- Writes realized losses down from equity to senior.
- Reports WAL from principal cash flows only.
- Reports monthly IRR, annual yield (`12 * monthly IRR`), and effective annual yield (`(1 + monthly IRR) ** 12 - 1`).

Two collateral paths are available:

- Deterministic, the default. The monthly default rate and SMM are applied as fractions of remaining balance.
- Monte Carlo, `--monte-carlo`. Each loan draws a whole-loan default and an all-or-nothing prepayment.

The default and prepayment inputs are:

- `LogisticDefaultModel(base_pd_annual=...)`. This is a scoring heuristic on FICO and current LTV, not a fitted credit model. The sensitivity grid rows are this annual default probability.
- `PSAModel(speed=...)`. 100 PSA means CPR rises linearly to 6% over 30 months, then stays flat.

LTV changes only because principal amortizes. Home value is held constant at `original principal / original LTV`.

## Structure and waterfall

The illustrative structure is 70% senior at 4%, 20% mezzanine at 6%, and 10% equity with no coupon. Bonds are purchased at par.

Cash is applied in this order:

1. Servicing fee
2. Senior interest
3. Mezzanine interest
4. Senior principal
5. Mezzanine principal
6. Equity principal
7. Remaining cash to equity as residual yield

If interest cannot cover servicing or a debt coupon, principal is diverted to cover the gap. After cash is applied, realized collateral losses are written down from equity to senior. If bond principal still exceeds remaining collateral, that gap is written down the same way.

## Figures from the sample pool

These plots come from the packaged 100-loan pool. Regenerate them with `python scripts/make_readme_figures.py`.

In the base run, senior cash flow is paid first. Mezzanine principal starts after senior is retired. Equity receives residual cash and the last principal.

![Monthly cash flow by tranche in the base scenario](docs/base_cashflows.png)

Balances fall as the pool amortizes. Under stress, equity is written down first and mezzanine principal is impaired. Senior remains whole in both runs.

![Collateral and tranche balances in the base and stress scenarios](docs/balances.png)

![Principal write-downs by tranche in the base and stress scenarios](docs/write_downs.png)

The sensitivity heatmaps use annual yield. Senior stays at its 4% coupon across this grid. Mezzanine and equity yields fall as the model default probability rises.

![Annual yield by default probability and PSA speed](docs/sensitivity.png)

## Install

```bash
pip install -e ".[dev]"
pytest
```

## Run a scenario

```bash
python -m rmbs --scenario base
```

Other named scenarios are `stress` and `optimistic`. `--csv path/to/loans.csv` loads another tape with columns `principal,rate,fico,ltv,age_months,term_months`.

Printed output from a fresh `python -m rmbs --scenario base` run:

```
RMBS sequential-pay structuring demo
Pool: packaged sample_loans.csv
Loans: 100    Balance: 31,752,399.00    WAC: 5.03%    WA FICO: 717    WA LTV: 72.0%    WA remaining term: 332.0 months

Scenario: base
Mode: deterministic
Model annual default probability: 3.00%
PSA speed: 100
Recovery rate: 60%
Servicing fee: 0.25% annual
Months simulated: 359

Waterfall
  1. Servicing fee
  2. Senior interest
  3. Mezzanine interest
  4. Senior principal
  5. Mezzanine principal
  6. Equity principal
  7. Remaining cash to equity as residual yield
  If interest is short, principal covers the gap.
  Realized losses write down equity, then mezz, then senior.
  Bond principal above collateral is written down the same way.

Pool collections
Item                        Amount
-------------------  -------------
Interest collected   13,777,155.61
Scheduled principal  10,124,293.28
Prepayments          16,255,606.73
Recoveries            3,223,499.39
Defaulted balance     5,372,498.99
Realized losses       2,148,999.59
Servicing fees          684,806.96
Ending pool balance           0.00

Tranche results
Tranche        Balance  Coupon  Principal paid  Interest / residual  Ending balance    Write-down  WAL (yrs)  Monthly IRR  Annual yield  Effective annual
-------  -------------  ------  --------------  -------------------  --------------  ------------  ---------  -----------  ------------  ----------------
Senior   22,226,679.30   4.00%   22,226,679.30         4,838,319.10            0.00          0.00       5.44      0.3333%         4.00%             4.07%
Mezz      6,350,479.80   6.00%    6,350,479.80         6,809,512.10            0.00          0.00      17.87      0.5000%         6.00%             6.17%
Equity    3,175,239.90   0.00%      995,595.77         1,475,161.98            0.00  2,179,644.13      26.17     -0.1296%        -1.56%            -1.54%

Annual yield is 12 times the monthly IRR.
Effective annual yield is (1 + monthly IRR) ** 12 - 1.
WAL uses principal cash flows only.
Write-down is principal loss allocated from equity upward.
```

In the base run, senior and mezzanine are repaid in full. Equity takes a write-down of 2,179,644.13.

`python -m rmbs --scenario stress` uses a 6% model annual default probability, 75 PSA, and 45% recovery. On the same pool, equity is written down first:

```
Senior   22,226,679.30   4.00%   22,226,679.30         5,890,091.21            0.00          0.00       6.63      0.3333%         4.00%             4.07%
Mezz      6,350,479.80   6.00%    3,317,909.55         6,577,910.22            0.00  3,032,570.25      22.36      0.2845%         3.41%             3.47%
Equity    3,175,239.90   0.00%            0.00           598,152.15            0.00  3,175,239.90        n/a     -5.2184%       -62.62%           -47.44%
```

## Sensitivity grid

```bash
python -m rmbs --sensitivity
```

The grid uses the deterministic path. Rows are the model's annual default probability. Columns are PSA speed. Each cell is annual yield / WAL.

```
RMBS sensitivity grid (deterministic)
Rows: model annual default probability
Columns: PSA prepayment speed
Cells: annual yield / WAL. Annual yield is 12 times the monthly IRR.
WAL uses principal cash flows only.

Tranche: Senior
Annual PD        50 PSA       100 PSA       150 PSA       200 PSA
---------  ------------  ------------  ------------  ------------
1.0%        4.00%/8.21y   4.00%/5.76y   4.00%/4.36y   4.00%/3.49y
3.0%        4.00%/7.63y   4.00%/5.44y   4.00%/4.17y   4.00%/3.37y
6.0%        4.00%/6.97y   4.00%/5.07y   4.00%/3.93y   4.00%/3.21y
10.0%       4.00%/6.22y   4.00%/4.64y   4.00%/3.67y   4.00%/3.02y

Tranche: Mezz
Annual PD         50 PSA        100 PSA        150 PSA        200 PSA
---------  -------------  -------------  -------------  -------------
1.0%        6.00%/21.31y   6.00%/17.25y   6.00%/13.74y   6.00%/11.15y
3.0%        6.00%/22.56y   6.00%/17.87y   6.00%/14.14y   6.00%/11.41y
6.0%        4.64%/22.66y   5.18%/18.93y   5.70%/15.53y   6.00%/12.32y
10.0%       2.37%/22.48y   3.23%/18.50y   3.90%/15.17y   4.50%/12.63y

Tranche: Equity
Annual PD          50 PSA        100 PSA        150 PSA        200 PSA
---------  --------------  -------------  -------------  -------------
1.0%         2.97%/26.74y   3.03%/24.80y   3.16%/22.22y   3.26%/19.44y
3.0%       -10.50%/29.54y  -1.56%/26.17y  -0.19%/23.36y   0.45%/20.31y
6.0%          -45.54%/n/a    -51.42%/n/a    -57.61%/n/a  -6.79%/23.98y
10.0%         -72.14%/n/a    -97.23%/n/a   -103.45%/n/a   -109.91%/n/a
```

## Limitations

This is a structuring demo. It does not:

- Underwrite loans, check income or documentation, or approve a tape
- Use CDR or CPR as direct deal inputs; the default input is a model annual default probability, and prepayments follow a PSA curve
- Move house prices, so LTV changes only with amortization
- Model refinance incentive, burnout, or a stochastic rate path
- Apply recovery lags, foreclosure expenses, or a varying recovery rate
- Include an overcollateralization test, interest-coverage test, or performance trigger
- Use pro-rata pay, step-down credit enhancement, reserve funds, or swap payments
- Model payment delay, day count, or a business-day calendar
- Represent a rated agency or non-agency offering document

The 70/20/10 structure and 4% / 6% coupons are illustrative.
