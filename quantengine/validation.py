"""Causality diagnostics for deterministic strategies and chronological fold helpers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

from .core import Bar, checked_bars, checked_targets, positive_int


def above_average(bars: Iterable[Bar], window: int) -> tuple[int, ...]:
    """Long if the close exceeds its trailing mean. Stay in cash during warm-up."""
    positive_int(window, "window")
    series = checked_bars(bars)
    targets = []
    with localcontext(Context(prec=34)):
        total = Decimal(0)
        for i, bar in enumerate(series):
            total += bar.close
            if i >= window:
                total -= series[i - window].close
            targets.append(int(i + 1 >= window and bar.close * window > total))
    return tuple(targets)


@dataclass(frozen=True, slots=True)
class Revision:
    index: int
    prefix_length: int
    prefix_target: int
    full_target: int


def first_revision(
    bars: Iterable[Bar], strategy: Callable[[tuple[Bar, ...]], Iterable[int]]
) -> Revision | None:
    """Return the first historical target that changes with more data.

    The strategy must be deterministic and start fresh per call. Run on short samples.
    A pass is evidence for this input only. A precomputed target column cannot be audited.
    """
    series = checked_bars(bars)
    full = checked_targets(strategy(series), len(series))
    for n in range(1, len(series)):
        short = checked_targets(strategy(series[:n]), n)
        for i, target in enumerate(short):
            if target != full[i]:
                return Revision(i, n, target, full[i])
    return None


def walk_forward(
    length: int, train: int, test: int, gap: int = 0
) -> Iterator[tuple[range, range]]:
    """Yield fixed-length train/test ranges. Incomplete final tests are discarded."""
    for name, value in (("length", length), ("train", train), ("test", test)):
        positive_int(value, name)
    if type(gap) is not int or gap < 0:
        raise ValueError("gap must be a non-negative integer")
    for start in range(0, length - train - gap - test + 1, test):
        split = start + train
        yield range(start, split), range(split + gap, split + gap + test)
