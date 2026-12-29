"""Drawdown and circular block resampling of close-to-close equity changes."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from random import Random
from typing import Iterable

from .core import ONE, ZERO, Price, number, positive_int


def _curve(values: Iterable[Price]) -> tuple[Decimal, ...]:
    curve = tuple(number(x, "equity") for x in values)
    if not curve or min(curve) <= ZERO:
        raise ValueError("equity must be a nonempty series of positive values")
    return curve


def max_drawdown(values: Iterable[Price]) -> Decimal:
    """Largest peak-to-trough loss as a positive fraction, using the supplied marks."""
    curve = _curve(values)
    with localcontext(Context(prec=34)):
        peak, worst = curve[0], ZERO
        for value in curve:
            peak = max(peak, value)
            worst = max(worst, (peak - value) / peak)
    return worst


@dataclass(frozen=True, slots=True)
class Stress:
    paths: int
    block: int
    seed: int
    return_p05: Decimal
    return_p50: Decimal
    return_p95: Decimal
    drawdown_p95: Decimal


def bootstrap(
    values: Iterable[Price], *, paths: int = 1000, block: int = 1, seed: int = 42
) -> Stress:
    """Resample contiguous blocks of observed equity ratios to the original horizon."""
    positive_int(paths, "paths")
    positive_int(block, "block")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    curve = _curve(values)
    count = len(curve) - 1
    if not 1 <= block <= count:
        raise ValueError("block must fit within the available close-to-close returns")
    rng = Random(seed)
    returns, losses = [], []
    with localcontext(Context(prec=34)):
        factors = [right / left for left, right in zip(curve, curve[1:])]
        for _ in range(paths):
            value, peak, loss = ONE, ONE, ZERO
            for offset in range(0, count, block):
                first = rng.randrange(count)
                for j in range(min(block, count - offset)):
                    value *= factors[(first + j) % count]
                    peak = max(peak, value)
                    loss = max(loss, (peak - value) / peak)
            returns.append(value - ONE)
            losses.append(loss)
    returns.sort()
    losses.sort()

    def rank(p: int) -> int:
        return (p * paths + 99) // 100 - 1

    return Stress(paths, block, seed, returns[rank(5)], returns[rank(50)],
                  returns[rank(95)], losses[rank(95)])
