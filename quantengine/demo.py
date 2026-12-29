"""Purely synthetic, synchronized daily bars for the portfolio example."""

from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, localcontext
from random import Random

from .core import Bar


def synthetic_panel() -> dict[str, tuple[Bar, ...]]:
    """Create three fictional series with changing trends and overnight gaps."""
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    panel = {}
    with localcontext(Context(prec=34)):
        for name, seed, initial, trends in (
            ("ORBIT", 15, 100, (28, -24, 32, 17, -26, 35, -20, 30, 10)),
            ("GROVE", 28, 75, (-12, 20, 13, -18, 27, 22, -40, 18, 25)),
            ("TIDE", 43, 48, (22, 14, -14, 25, 17, -27, 30, 22, -18)),
        ):
            rng = Random(seed)
            close = Decimal(initial)
            bars = []
            for i in range(272):
                drift = trends[min(i // 30, len(trends) - 1)]
                opening = round(close * (10000 + rng.randint(-65, 65)) / 10000, 2)
                close = round(opening * (10000 + drift + rng.randint(-170, 170)) / 10000, 2)
                high = max(opening, close) + Decimal("0.35")
                low = min(opening, close) - Decimal("0.35")
                bars.append(Bar(start + timedelta(days=i), opening, high, low, close))
            panel[name] = tuple(bars)
    return panel
