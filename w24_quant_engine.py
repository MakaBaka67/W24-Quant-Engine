"""W24 Quant Engine public API and module entry point.

Both import names refer to the same classes, so existing strategy code and
new callers can exchange bars, configurations and results directly.
"""

from quantengine import (
    Bar, Config, Fill, Mark, Result, Revision, Stress, __version__,
    above_average, bootstrap, first_revision, max_drawdown, run, walk_forward,
)
from quantengine.io import read_csv

__all__ = [
    "Bar", "Config", "Fill", "Mark", "Result", "Revision", "Stress",
    "__version__", "above_average", "bootstrap", "first_revision", "max_drawdown",
    "read_csv", "run", "walk_forward",
]

if __name__ == "__main__":
    from quantengine.__main__ import main

    main()
