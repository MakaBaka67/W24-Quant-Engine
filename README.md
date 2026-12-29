# W24 Quant Engine

**Which prices could your backtest actually trade?** W24 Quant Engine is a small Python backtester that records the decision and execution bar for each fill. It includes a signal audit, chronological train/test splits and a drawdown stress test.

Python 3.11+ · Standard library at runtime · MIT · Research use

![A buy signal at 100 fills at 110. The sell signal at 112 fills at 108. The round trip loses 1.82%.](docs/gap.svg)

## Try the example

Run from the repository root. You can work offline once you have the source.

```sh
git clone https://github.com/mbaresakubva-cyber/W24-Quant-Engine.git
cd W24-Quant-Engine
python -m w24_quant_engine
```

The [three synthetic bars](quantengine/gap.csv) show why a seemingly profitable trade can lose money. The strategy makes each decision after the close. Filling at those same closes would turn 100 into 112, a **12% gain**. By waiting for the next open, the simulated trade buys at 110 and sells at 108, a **1.82% loss**.

| Day | At the open | At the close | Closing equity |
| --- | --- | --- | ---: |
| 1 | Start with 1,100 in cash | Request a long position at the 100 close | 1,100 |
| 2 | Buy 10 units at 110 | Mark at 112 and request an exit | 1,120 |
| 3 | Sell 10 units at 108 | Hold cash | 1,080 |

The drop from the peak of 1,120 to 1,080 is **3.57%**. These are invented prices with zero costs. The example tests timing and accounting.

## Inspect the trade ledger

```sh
python -m w24_quant_engine --fee-bps 10 --slippage-bps 3 --json
python -m w24_quant_engine examples/synthetic.csv --window 5 --fee-bps 10 --slippage-bps 3 --paths 500 --block 5 --seed 42
python -m examples.audit
python -m unittest discover -s tests -v
```

The first command emits every fill and closing balance. The second uses a trailing average and resamples five-return blocks of a 90-bar synthetic series. The third compares a trailing average with an intentionally flawed signal that reads tomorrow’s close. The last runs the tests.

For an installed command, use `python -m pip install .` in a virtual environment and then run `w24-quant-engine --help`.

The distribution is `w24-quant-engine`. Use `import w24_quant_engine` in new scripts. The original `quantengine` imports, `python -m quantengine` and `quantengine` command remain available.

## Bring your own CSV

Use one instrument per file. Include an explicit timezone and strictly increasing timestamps. A row names one complete bar. Use `target=1` for long exposure and `target=0` for cash. Repeat a target to keep that state.

```csv
time,open,high,low,close,target
2025-01-06T00:00:00Z,98,101,97,100,1
2025-01-07T00:00:00Z,110,114,109,112,0
2025-01-08T00:00:00Z,108,110,104,105,0
```

```sh
python -m w24_quant_engine prices.csv --cash 1100 --delay 1 --fee-bps 10 --slippage-bps 3 --json > ledger.json
```

With `--window N`, the engine computes its own targets and ignores any target column. One basis point is 0.01%. Fees and slippage apply to each fill. Monetary values and ratios in JSON are decimal strings. Fill indices start at zero and refer to the `marks` array.

## Test a strategy in Python

```python
from w24_quant_engine import Config, above_average, first_revision, read_csv, run

with open("examples/synthetic.csv", newline="") as stream:
    bars, _ = read_csv(stream, with_targets=False)

def strategy(history):
    return above_average(history, window=5)

assert first_revision(bars, strategy) is None
result = run(bars, strategy(bars), Config(fee_bps=10, slippage_bps=3))
print(result.fills[0])
print(f"Final equity {result.equity[-1]:.2f}")
```

A prefix check reruns a deterministic strategy using shorter histories. It reports the first changed target. Passing on one dataset cannot rule out all future-data leakage. A CSV of precomputed targets alone cannot establish how those targets were produced.

## Scope

Version 0.1.0 models one asset, long or cash, fractional units and full fills. It marks open positions at the final close. The simulator has no broker connection, live orders, borrowing, intrabar stops, market calendars, volume limits or corporate-action adjustments. Supply suitable inputs and treat the results as research examples.

[Execution and risk model](docs/model.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)
