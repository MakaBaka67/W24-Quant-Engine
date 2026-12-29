"""Single-instrument replay. A close decision can first fill at a later open."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Context, Decimal, InvalidOperation, localcontext
from typing import Iterable, Literal

Price = Decimal | str | float | int
ZERO = Decimal(0)
ONE = Decimal(1)
BPS = Decimal(10_000)


def number(value: Price, name: str) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not parsed.is_finite():
        raise ValueError(f"{name} must be finite")
    return parsed


def positive_int(value: int, name: str) -> None:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class Bar:
    """UTC-normalized interval label, open, high, low and close."""

    time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.time, datetime) or self.time.utcoffset() is None:
            raise ValueError("time must include a UTC offset")
        object.__setattr__(self, "time", self.time.astimezone(timezone.utc))
        for name in ("open", "high", "low", "close"):
            price = number(getattr(self, name), name)
            if price <= ZERO:
                raise ValueError(f"{name} must be positive")
            object.__setattr__(self, name, price)
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("low and high must enclose open and close")


@dataclass(frozen=True, slots=True)
class Config:
    initial_cash: Decimal = Decimal("1100")
    fee_bps: Decimal = ZERO
    slippage_bps: Decimal = ZERO
    delay: int = 1

    def __post_init__(self) -> None:
        positive_int(self.delay, "delay")
        for key in ("initial_cash", "fee_bps", "slippage_bps"):
            object.__setattr__(self, key, number(getattr(self, key), key))
        if self.initial_cash <= ZERO:
            raise ValueError("initial_cash must be positive")
        for key in ("fee_bps", "slippage_bps"):
            if not ZERO <= getattr(self, key) < BPS:
                raise ValueError(f"{key} must be in [0, 10000)")


@dataclass(frozen=True, slots=True)
class Fill:
    decision_index: int
    execution_index: int
    side: Literal["BUY", "SELL"]
    price: Decimal
    units: Decimal
    fee: Decimal


@dataclass(frozen=True, slots=True)
class Mark:
    time: datetime
    target: int
    cash: Decimal
    units: Decimal
    equity: Decimal


@dataclass(frozen=True, slots=True)
class Result:
    config: Config
    marks: tuple[Mark, ...]
    fills: tuple[Fill, ...]

    @property
    def equity(self) -> tuple[Decimal, ...]:
        return tuple(mark.equity for mark in self.marks)

    @property
    def total_return(self) -> Decimal:
        with localcontext(Context(prec=34)):
            return self.marks[-1].equity / self.config.initial_cash - ONE

    @property
    def fees(self) -> Decimal:
        with localcontext(Context(prec=34)):
            return sum((fill.fee for fill in self.fills), ZERO)


def checked_bars(bars: Iterable[Bar]) -> tuple[Bar, ...]:
    series = tuple(bars)
    if not series:
        raise ValueError("at least one bar is required")
    previous = None
    for bar in series:
        if not isinstance(bar, Bar):
            raise ValueError("expected Bar objects")
        if previous is not None and bar.time <= previous:
            raise ValueError("timestamps must be unique and strictly increasing")
        previous = bar.time
    return series


def checked_targets(targets: Iterable[int], count: int) -> tuple[int, ...]:
    values = tuple(targets)
    if len(values) != count:
        raise ValueError(f"expected {count} targets, got {len(values)}")
    if any(type(value) is not int or value not in (0, 1) for value in values):
        raise ValueError("every target must be integer 0 (cash) or 1 (long)")
    return values


def run(bars: Iterable[Bar], targets: Iterable[int], config: Config = Config()) -> Result:
    """Replay one desired state per close. Return open positions marked to the last close."""
    series = checked_bars(bars)
    signals = checked_targets(targets, len(series))
    fills: list[Fill] = []
    marks: list[Mark] = []
    with localcontext(Context(prec=34)):
        cash, units = config.initial_cash, ZERO
        rate, slip = config.fee_bps / BPS, config.slippage_bps / BPS
        for i, bar in enumerate(series):
            decision = i - config.delay
            desired = signals[decision] if decision >= 0 else 0
            if desired and not units:
                price = bar.open * (ONE + slip)
                # Reserve the fee before buying, so the cash balance cannot go negative.
                gross = cash / (ONE + rate)
                units = gross / price
                fills.append(Fill(decision, i, "BUY", price, units, cash - gross))
                cash = ZERO
            elif not desired and units:
                price = bar.open * (ONE - slip)
                gross = units * price
                fee = gross * rate
                fills.append(Fill(decision, i, "SELL", price, units, fee))
                cash, units = gross - fee, ZERO
            marks.append(Mark(bar.time, signals[i], cash, units, cash + units * bar.close))
    return Result(config, tuple(marks), tuple(fills))
