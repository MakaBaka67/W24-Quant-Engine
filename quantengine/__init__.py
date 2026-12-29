"""W24 Quant Engine. Replay close decisions, inspect fills and test signal stability."""

from .core import Bar, Config, Fill, Mark, Result, run
from .risk import Stress, bootstrap, max_drawdown
from .validation import Revision, above_average, first_revision, walk_forward

__version__ = "0.1.0"
__all__ = [
    "Bar", "Config", "Fill", "Mark", "Result", "Revision", "Stress",
    "above_average", "bootstrap", "first_revision", "max_drawdown", "run", "walk_forward",
]
