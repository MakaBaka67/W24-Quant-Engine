# Auditing a portfolio replay

Generate the demo from the repository root or an installed copy. Pick a new output path each time. The report writer refuses to overwrite a file.

```sh
python -m w24_quant_engine portfolio --demo --report replay.html --json > replay.json
```

This example uses 272 synchronized daily bars for each of three invented assets. It starts with 10,000 units of cash across the entire portfolio, charges 5 basis points per fill and applies 2 basis points of adverse slippage. The delay is one bar. All three portfolio modes share those CLI defaults. The Python API accepts the original `Config` defaults, so pass costs explicitly when comparing runs.

## What to inspect

1. Open the HTML file in a browser. Choose **Drawdown** and select an asset to chart its account. The four numbers at the top always summarize the whole portfolio.
2. Expand a fold under **Walk-forward**. Compare each candidate’s net training return to the selected window. Inspect the following test period separately.
3. Under **Fills**, filter by symbol or side. Check that a decision at a close reaches the market at a later open. A position already at the desired target creates no extra fill.
4. **Download JSON** exports the complete ledger even when a chart or table is filtered. The file preserves decimal amounts as strings. The report uses rounded values and equally spaced bars.

The report works offline with JavaScript enabled and embeds every balance, target and fill. Treat a report made with private inputs as private. The example uses fictional data solely to show how to test the software.

## Files and capital

Use one CSV per symbol, a common valuation currency and the [single-asset OHLC format](../README.md#bring-your-own-csv). Asset labels start with an ASCII letter or digit and can also contain a period, underscore, colon or hyphen. The limit is 32 characters. Symbols are case sensitive.

```sh
python -m w24_quant_engine portfolio --asset A=a.csv --asset B=b.csv --weight A=0.5 --weight B=0.3 --targets --cash 1000 --fee-bps 0 --slippage-bps 0
python -m w24_quant_engine portfolio --asset A=a.csv --asset B=b.csv --window 12 --report fixed.html
python -m w24_quant_engine portfolio --asset A=a.csv --asset B=b.csv --train 120 --gap 3 --test 30 --windows 5 15 40 --report rolling.html
```

- **Supplied targets** require a `target` column with integer 0 or 1 in every file. The engine cannot audit how these signals were generated.
- **Fixed window** generates targets from each asset’s own trailing mean. Both this mode and rolling selection ignore target columns.
- **Rolling selection** is the default portfolio mode. If no windows are supplied, it compares 5, 10, 20 and 40 bars.

All assets must have identical, strictly increasing timestamps after UTC conversion. A missing bar in one file is an error. Use a consistent bar convention and align your input intentionally. No forward filling, dropping unmatched rows or currency conversion occurs.

The default split is equal. For custom weights specify a positive fraction for every asset, with a sum at most one. The difference stays in an idle reserve. Each asset reinvests its own proceeds. Weights drift with performance. There is no borrowing or transfer between assets. See the [fill formulas](model.md#accounting).

For example, with 500 in A, 300 in B and 200 reserved, a 20% gain in A and a 10% loss in B leave 600 + 270 + 200 = 1,070 before costs. Portfolio drawdown comes from the combined closing equity curve. Averaging separate asset drawdowns would ignore when the losses occurred.

## How selection works

For the demo, zero-based input indices give the following timeline.

| Fold | Fit on | Exclude from fitting | Replay decisions on |
| --- | --- | --- | --- |
| 1 | 0–89 | 90–91 | 92–121 |
| 2 | 30–119 | 120–121 | 122–151 |
| 3 | 60–149 | 150–151 | 152–181 |
| 4 | 90–179 | 180–181 | 182–211 |
| 5 | 120–209 | 210–211 | 212–241 |
| 6 | 150–239 | 240–241 | 242–271 |

Each fit starts with the original budgets in cash. The same candidate window applies to every asset. For each candidate, simulate only the training bars after accounting for fees, slippage and delay. Mark any open positions at the last training close. Select the highest net portfolio return. The shorter window wins a tie. Each candidate must be at least two bars long and allow at least one training fill. A test period must be longer than the delay.

Freeze the selected window for that test period. Previously observed closes, including gap observations, can warm up the trailing mean. The gap is an exclusion from fitting. The first test close can create a decision, with the earliest fill one bar later. A training order cannot enter the test account.

All test periods feed one continuous replay. A pending order from the last close of one test can fill in the next. Cash and positions carry over, including when the window changes. Fold return and drawdown include the move from the preceding closing balance. Overall drawdown tracks the running peak across all test periods. Incomplete trailing test periods are counted as `unused_tail` and omitted. No complete fold is an error.

A later training set can include earlier test observations once they are in the past. Changing candidate windows after looking at the test results can still overfit the study. The six periods in this demo illustrate accounting. They cannot establish a trading edge.

## Python example

```python
from w24_quant_engine import Config, portfolio_ledger, synthetic_panel, validate_windows

study = validate_windows(
    synthetic_panel(), [5, 10, 20, 40], train=90, test=30, gap=2,
    config=Config(initial_cash=10000, fee_bps=5, slippage_bps=2, delay=1),
)
ledger = portfolio_ledger(study, synthetic=True)
assert len(study.folds) == 6
assert len(ledger["time"]) == 180
for fill in ledger["fills"]:
    assert fill["execution_index"] == fill["decision_index"] + 1
print(study.portfolio.equity[-1])
```

The shared `time` array starts at the first replayed bar. Index zero in the demo is input bar 92. Look up `time[decision_index]` and `time[execution_index]` for a fill. Each asset has arrays of targets, cash, units and closing equity on this clock. For custom signals call `run_portfolio(assets, targets, config, weights=weights)` with matching symbol keys.

[Accounting and timing tests](../tests/test_portfolio.py) · [Command and report tests](../tests/test_portfolio_cli.py)
