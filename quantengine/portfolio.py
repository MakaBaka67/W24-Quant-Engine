"""Synchronized multi-asset replay with a single, explicitly partitioned budget."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, Context, Decimal, localcontext

from .core import ONE, ZERO, Bar, Config, Price, Result, checked_bars, number, run
from .risk import max_drawdown

Universe = Mapping[str, Iterable[Bar]]
Weights = Mapping[str, Price] | None


@dataclass(frozen=True, slots=True)
class Sleeve:
    """The account assigned to one asset, including its idle cash."""

    symbol: str
    result: Result


@dataclass(frozen=True, slots=True)
class Portfolio:
    config: Config
    sleeves: tuple[Sleeve, ...]
    reserve: Decimal
    equity: tuple[Decimal, ...]

    @property
    def total_return(self) -> Decimal:
        with localcontext(Context(prec=34)):
            return self.equity[-1] / self.config.initial_cash - ONE

    @property
    def fees(self) -> Decimal:
        with localcontext(Context(prec=34)):
            return sum((s.result.fees for s in self.sleeves), ZERO)

    @property
    def drawdown(self) -> Decimal:
        return max_drawdown(self.equity)


def aligned(assets: Universe) -> dict[str, tuple[Bar, ...]]:
    """Reject calendar gaps instead of silently trading stale prices."""
    if not assets:
        raise ValueError("provide at least one asset")
    for symbol in assets:
        if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}", symbol):
            raise ValueError("symbol must start with a letter or digit and use 1–32 ASCII letters, digits or ._:-")
    panel = {}
    clock = None
    for symbol in sorted(assets):
        series = checked_bars(assets[symbol])
        times = tuple(bar.time for bar in series)
        if clock is not None and times != clock:
            raise ValueError(f"{symbol}: timestamps must match every other asset exactly in UTC")
        panel[symbol] = series
        clock = times
    return panel


def _budgets(symbols: tuple[str, ...], cash: Decimal, weights: Weights) -> dict[str, Decimal]:
    # Run inside the replay's 34-digit context. Assign any division remainder
    # to the last symbol, so splitting 100 into thirds cannot create money.
    if weights is None:
        part = cash / len(symbols)
        amounts = {name: part for name in symbols}
        amounts[symbols[-1]] = cash - sum(tuple(amounts.values())[:-1], ZERO)
        return amounts
    if set(weights) != set(symbols):
        raise ValueError("weights must name every asset exactly once")
    fractions = {s: number(weights[s], f"{s} weight") for s in symbols}
    # Round upward while checking the cap, even for a tiny extra weight.
    with localcontext(Context(prec=68, rounding=ROUND_CEILING)):
        total = sum(fractions.values(), ZERO)
    if any(not ZERO < w <= ONE for w in fractions.values()) or total > ONE:
        raise ValueError("weights must be positive fractions with a sum at most 1")
    amounts = {name: cash * weight for name, weight in fractions.items()}
    if total == ONE:
        amounts[symbols[-1]] = cash - sum(tuple(amounts.values())[:-1], ZERO)
    return amounts


def run_portfolio(
    assets: Universe, targets: Mapping[str, Iterable[int]], config: Config = Config(),
    *, weights: Weights = None,
) -> Portfolio:
    """Partition starting cash once. Each asset reinvests only its own proceeds."""
    panel = aligned(assets)
    if set(targets) != set(panel):
        raise ValueError("targets must name every asset exactly once")
    with localcontext(Context(prec=34)):
        budgets = _budgets(tuple(panel), config.initial_cash, weights)
        reserve = config.initial_cash - sum(budgets.values(), ZERO)
        if reserve < ZERO:
            raise ValueError("allocation exceeds available cash at replay precision")
        sleeves = tuple(
            Sleeve(name, run(series, targets[name], replace(config, initial_cash=budgets[name])))
            for name, series in panel.items()
        )
        equity = tuple(
            sum((mark.equity for mark in row), ZERO) + reserve
            for row in zip(*(s.result.marks for s in sleeves), strict=True)
        )
    return Portfolio(config, sleeves, reserve, equity)
