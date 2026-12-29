# How W24 Quant Engine replays trades

## Timing

Each timestamp identifies a bar, normalized to UTC. The engine processes records in file order. It rejects duplicate or decreasing times and positive-price violations. The four prices must satisfy `low <= min(open, close) <= max(open, close) <= high`. Missing sessions stay missing. Delay counts observed bars.

For each bar with zero-based index `i` the engine applies the desired state from `i - delay` at the open. Before the first eligible decision it holds cash. A delay of one is the earliest supported execution. Decisions without a subsequent eligible bar never fill. While a position is open, another long target leaves the units unchanged.

The trailing average uses the current close and the preceding `window - 1` closes. Its target stays at zero until the window fills, and also when the close equals the mean. The demo takes the supplied target column directly.

## Accounting

Let `s = slippage_bps / 10000` and `f = fee_bps / 10000`. The open price is `O`.

| Event | Calculation |
| --- | --- |
| Buy | Price = `O × (1 + s)`. Spendable amount = `cash / (1 + f)`. Units = spendable amount divided by price. |
| Buy fee | Starting cash less spendable amount. The new cash balance is zero. |
| Sell | Price = `O × (1 − s)`. Gross proceeds = units times price. |
| Sell fee | Gross proceeds times `f`. The new cash balance is gross proceeds less the fee. |
| Mark | Cash plus units times the close. There is no forced sale when the data ends. |

The model permits fractional units and uses decimal arithmetic with 34 significant digits. Slippage is an adverse price adjustment and can cross the recorded high or low. No rounding to exchange tick sizes, spread, taxes or currency conversion is included. A marked open position has no hypothetical exit cost.

With 1,020.10 cash, a flat price of 100, a 1% fee and 1% slippage on each side, the model buys 10 units at 101, pays 10.10, sells at 99 and pays 9.90. The ending balance is 980.10. See [the accounting checks](../tests/test_replay.py).

## Detecting revisions

`first_revision` compares all earlier targets on each shorter history with those of the full run. It returns the first mismatch in prefix-length order. If a decision at index 1 changes when a third candle arrives, the audit can expose it. A mismatch can also come from hidden state or uncontrolled randomness. A pass on one input is limited evidence. Adjusted datasets, point-in-time membership and external features need separate checks.

Start the strategy with clean state for every invocation. Checking all prefixes of a linear-time strategy costs quadratic time, so use small representative slices.

## Walk-forward ranges

```python
from w24_quant_engine import walk_forward

for train, test in walk_forward(length=12, train=5, test=3, gap=1):
    print(list(train), list(test))
```

The first training set uses indices 0–4, skips 5 and tests 6–8. The next trains on 3–7, skips 8 and tests 9–11. Refit only on each training range. Pick the gap for the information horizon of your labels. The helper yields index ranges and discards incomplete final test windows. It performs no training or parameter selection itself.

## Drawdown and resampling

Total return = final equity divided by initial cash minus one. At each close, drawdown is the distance below the highest equity seen so far divided by that peak. The largest value is reported as a positive fraction. A close-only series cannot reveal every intrabar loss.

`bootstrap` takes a positive equity curve. For each path it samples the starting position of a block uniformly with replacement. It copies successive equity ratios, wrapping around the series as needed, until the path reaches its original length. The last block is truncated. Percentiles use nearest ranks. The same seed and inputs reproduce the same random draws on the same Python version.

These scenarios reshuffle realized portfolio returns including any costs already paid. They do not simulate new prices, refit the strategy, capture unseen regimes or estimate the probability of a future loss. A longer block preserves more local ordering but yields fewer independent draws. Treat small samples as arithmetic demonstrations.

## Reference commands

```sh
python -m w24_quant_engine --delay 2
python -m w24_quant_engine examples/synthetic.csv --window 5 --fee-bps 10 --slippage-bps 3 --paths 500 --block 5 --seed 42
```

With a two-bar delay, the first order in the gap example executes at the third open, and the exit remains unfilled. The second command exercises all 90 invented candles. The [risk and CLI tests](../tests/test_risk_and_cli.py) also cover flat equity, short histories and invalid inputs.
