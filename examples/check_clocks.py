"""Reproduce a repeated local hour and a missing bar with invented prices.

Run from the source tree with python -m examples.check_clocks.
"""

from datetime import datetime
from decimal import Decimal

from w24_quant_engine import Bar, Config, run_portfolio


def bars(times, prices):
    return tuple(
        Bar(datetime.fromisoformat(time), price, price, price, price)
        for time, price in zip(times, prices, strict=True)
    )


def sample():
    # The first two labels show 01:30 twice. Their offsets differ by one hour.
    local = bars(
        ["2025-11-02T01:30:00-04:00", "2025-11-02T01:30:00-05:00",
         "2025-11-02T02:30:00-05:00", "2025-11-02T03:30:00-05:00"],
        [90, 100, 80, 120],
    )
    utc = bars(
        ["2025-11-02T05:30:00Z", "2025-11-02T06:30:00Z",
         "2025-11-02T07:30:00Z", "2025-11-02T08:30:00Z"],
        [50, 50, 50, 50],
    )
    return {"LOCAL": local, "UTC": utc}


def main():
    panel = sample()
    targets = {"LOCAL": [1, 0, 0, 0], "UTC": [0, 0, 0, 0]}
    clock = [bar.time.strftime("%H:%M") for bar in panel["LOCAL"]]
    print("UTC bars:", ", ".join(clock))
    for delay, expected in [(1, 900), (2, 1250)]:
        # The two assets start with 500 each. Only LOCAL trades.
        result = run_portfolio(panel, targets, Config(initial_cash=1000, delay=delay))
        trading = next(s.result for s in result.sleeves if s.symbol == "LOCAL")
        entry, exit_fill = trading.fills
        final = result.equity[-1]
        if final != Decimal(expected):
            raise AssertionError(f"Expected {expected}, got {final}")
        print(f"Delay {delay}: buy {entry.price} at {clock[entry.execution_index]}, "
              f"sell {exit_fill.price} at {clock[exit_fill.execution_index]}, "
              f"ending equity {final:.2f}")
    # Remove 06:30 UTC from only the second instrument.
    utc = panel["UTC"]
    incomplete = {**panel, "UTC": (utc[0], *utc[2:])}
    try:
        run_portfolio(incomplete, {**targets, "UTC": [0, 0, 0]}, Config(initial_cash=1000))
    except ValueError as exc:
        print("Missing bar rejected:", exc)
    else:
        raise AssertionError("A missing bar was silently accepted")


if __name__ == "__main__":
    main()
