"""Exact portfolio ledgers and a portable, self-contained HTML view."""

from __future__ import annotations

import json
from dataclasses import asdict
from importlib.resources import files

from . import __version__
from .io import encode
from .portfolio import Portfolio
from .walkforward import Validation


def portfolio_ledger(
    run: Portfolio | Validation, *, synthetic: bool = False, window: int | None = None,
) -> dict:
    """Use a shared time axis and zero-based indices relative to the replay."""
    check = run if isinstance(run, Validation) else None
    portfolio = check.portfolio if check else run
    if check and window is not None:
        raise ValueError("a walk-forward run has a selected window per fold")
    assets = []
    fills = []
    for sleeve in portfolio.sleeves:
        result = sleeve.result
        assets.append({
            "symbol": sleeve.symbol,
            "initial_cash": result.config.initial_cash,
            "fees": result.fees,
            "net_return": result.total_return,
            "equity": result.equity,
            "cash": [m.cash for m in result.marks],
            "units": [m.units for m in result.marks],
            "target": [m.target for m in result.marks],
        })
        fills.extend({"symbol": sleeve.symbol, **asdict(f)} for f in result.fills)
    return {
        "version": __version__,
        "synthetic": synthetic,
        "config": asdict(portfolio.config),
        "strategy": "walk_forward" if check else ("above_average" if window else "targets"),
        "window": window,
        "validation": None if not check else {
            "train": check.train, "test": check.test, "gap": check.gap,
            "unused_tail": check.unused_tail, "folds": [asdict(f) for f in check.folds],
        },
        "time": [m.time for m in portfolio.sleeves[0].result.marks],
        "reserve": portfolio.reserve,
        "equity": portfolio.equity,
        "summary": {
            "final_equity": portfolio.equity[-1], "total_return": portfolio.total_return,
            "max_drawdown": portfolio.drawdown, "fees": portfolio.fees,
        },
        "assets": assets,
        "fills": sorted(fills, key=lambda f: (f["execution_index"], f["symbol"])),
    }


def render_report(data: dict) -> str:
    """Return offline HTML. Keep JSON data inert even for untrusted strings."""
    template = files("quantengine").joinpath("report.html").read_text(encoding="utf-8")
    payload = json.dumps(data, default=encode, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace("<!--LEDGER-->", payload, 1)
