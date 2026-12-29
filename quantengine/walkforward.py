"""Rolling selection of one trailing-average window for the entire portfolio."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext

from .core import ONE, Config, positive_int
from .portfolio import Portfolio, Universe, Weights, aligned, run_portfolio
from .risk import max_drawdown
from .validation import above_average, walk_forward


@dataclass(frozen=True, slots=True)
class Score:
    window: int
    net_return: Decimal


@dataclass(frozen=True, slots=True)
class Fold:
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    scores: tuple[Score, ...]
    window: int
    net_return: Decimal
    drawdown: Decimal


@dataclass(frozen=True, slots=True)
class Validation:
    portfolio: Portfolio
    folds: tuple[Fold, ...]
    train: int
    test: int
    gap: int
    unused_tail: int


def validate_windows(
    assets: Universe, windows: Iterable[int], *, train: int, test: int, gap: int = 0,
    config: Config = Config(), weights: Weights = None,
) -> Validation:
    """Select on train only and replay all out-of-sample decisions in one account.

    The gap excludes bars from fitting. Observations already available at a
    test close can warm up its indicator. Only test closes can submit orders.
    """
    panel = aligned(assets)
    clock = next(iter(panel.values()))
    choices = tuple(windows)
    positive_int(train, "train")
    positive_int(test, "test")
    if test <= config.delay:
        raise ValueError("test must exceed the execution delay")
    for window in choices:
        positive_int(window, "window")
        if window < 2 or window + config.delay > train:
            raise ValueError("each window must be at least 2 and allow one training fill")
    if not choices or len(set(choices)) != len(choices):
        raise ValueError("provide one or more distinct windows")
    candidates = sorted(choices)
    decisions = {name: [] for name in panel}
    selections = []
    for fit, holdout in walk_forward(len(clock), train, test, gap):
        sample = {key: bars[fit.start:fit.stop] for key, bars in panel.items()}
        scores = []
        for window in candidates:
            signals = {key: above_average(bars, window) for key, bars in sample.items()}
            replay = run_portfolio(sample, signals, config, weights=weights)
            scores.append(Score(window, replay.total_return))
        # Sorted candidates make ties deterministic without inspecting test data.
        best = max(scores, key=lambda score: score.net_return).window
        selections.append((fit, holdout, tuple(scores), best))
        for name, bars in panel.items():
            history = bars[holdout.start - best + 1:holdout.stop]
            decisions[name].extend(above_average(history, best)[best - 1:])

    if not selections:
        raise ValueError("insufficient history for one complete train, gap and test fold")
    first = selections[0][1].start
    stop = selections[-1][1].stop
    tested = {name: bars[first:stop] for name, bars in panel.items()}
    # Replay once, keeping delayed orders, positions and costs across every boundary.
    portfolio = run_portfolio(tested, decisions, config, weights=weights)
    folds = []
    with localcontext(Context(prec=34)):
        for fit, holdout, scores, best in selections:
            offset = holdout.start - first
            start = portfolio.equity[offset - 1] if offset else config.initial_cash
            curve = (start,) + portfolio.equity[offset:offset + test]
            folds.append(Fold(
                clock[fit.start].time, clock[fit[-1]].time,
                clock[holdout.start].time, clock[holdout[-1]].time,
                scores, best, curve[-1] / start - ONE, max_drawdown(curve),
            ))
    return Validation(portfolio, tuple(folds), train, test, gap, len(clock) - stop)
