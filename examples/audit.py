"""Run with python -m examples.audit from the repository root."""
from pathlib import Path

from quantengine import above_average, first_revision
from quantengine.io import read_csv


def peek(bars):
    """Intentionally incorrect. A future close changes the current target."""
    return [int(b.close > a.close) for a, b in zip(bars, bars[1:])] + [0]


if __name__ == "__main__":
    with Path(__file__).with_name("synthetic.csv").open(newline="") as source:
        prices, _ = read_csv(source, with_targets=False)
    print("Trailing average:", first_revision(prices, lambda bars: above_average(bars, 5)))
    print("Future close:", first_revision(prices, peek))
