"""Run an offline backtest from the command line."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import Config, __version__, above_average, bootstrap, max_drawdown, run
from .core import number
from .io import encode, ledger, read_csv


def main(argv: list[str] | None = None) -> None:
    args_list = sys.argv[1:] if argv is None else argv
    if args_list[:1] == ["portfolio"]:
        from .portfolio_cli import main as portfolio_main

        return portfolio_main(args_list[1:])
    parser = argparse.ArgumentParser(
        epilog="For multi-asset runs: w24-quant-engine portfolio --help",
        prog="w24-quant-engine",
        description="W24 Quant Engine replays close decisions at future opens."
    )
    parser.add_argument("csv", nargs="?", type=Path, help="OHLC file (default: synthetic gap demo)")
    parser.add_argument("--window", type=int, help="use trailing mean instead of the target column")
    parser.add_argument("--cash", default="1100", help="starting cash (default: 1100)")
    parser.add_argument("--fee-bps", default="0", help="commission per fill in basis points")
    parser.add_argument("--slippage-bps", default="0", help="adverse shift per fill in basis points")
    parser.add_argument("--delay", type=int, default=1, help="bars from decision to fill, minimum 1")
    parser.add_argument("--paths", type=int, help="enable a block bootstrap with this many paths")
    parser.add_argument("--block", type=int, default=1, help="returns per block (default: 1)")
    parser.add_argument("--seed", type=int, default=42, help="bootstrap seed (default: 42)")
    parser.add_argument("--json", action="store_true", help="print the full ledger as JSON")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    try:
        config = Config(number(args.cash, "cash"), number(args.fee_bps, "fee_bps"),
                        number(args.slippage_bps, "slippage_bps"), args.delay)
        source = args.csv if args.csv is not None else files("quantengine").joinpath("gap.csv")
        with source.open("r", encoding="utf-8-sig", newline="") as stream:
            bars, targets = read_csv(stream, with_targets=args.window is None)
        if args.window is not None:
            targets = above_average(bars, args.window)
        result = run(bars, targets, config)
        stress = None
        if args.paths is not None:
            stress = bootstrap(result.equity, paths=args.paths, block=args.block, seed=args.seed)
        elif args.block != 1 or args.seed != 42:
            raise ValueError("use --paths to enable --block and --seed")
    except (OSError, ArithmeticError, csv.Error, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(ledger(result, window=args.window, stress=stress), default=encode, indent=2))
        return

    title = "Synthetic gap demo" if args.csv is None else args.csv.name
    print(f"W24 Quant Engine {__version__}  |  {title}  |  {len(bars)} bars")
    print("Decision bar -> Fill bar    Side     Price      Units        Fee")
    for fill in result.fills:
        print(f"{fill.decision_index:>12} -> {fill.execution_index:<11} "
              f"{fill.side:<4} {fill.price:>9.4f} {fill.units:>10.4f} {fill.fee:>10.4f}")
    print(f"Equity {config.initial_cash:.2f} -> {result.equity[-1]:.2f}  |  "
          f"Return {result.total_return:+.2%}  |  Max drawdown {max_drawdown(result.equity):.2%}")
    print(f"Fees {result.fees:.4f}  |  Final state {'long' if result.marks[-1].units else 'cash'}")
    if stress:
        print(f"Resampled paths {stress.paths}  |  Block {stress.block}  |  Seed {stress.seed}")
        print(f"Return p05 {stress.return_p05:+.2%}  p50 {stress.return_p50:+.2%}  "
              f"p95 {stress.return_p95:+.2%}  |  Drawdown p95 {stress.drawdown_p95:.2%}")


if __name__ == "__main__":
    main()
