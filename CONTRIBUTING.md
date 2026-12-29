# Contributing to W24 Quant Engine

You can check a replay with four invented prices. You only need Python 3.11 or newer and the source files. The examples work offline without a trading account, market feed or extra Python packages.

[Browse starter issues](https://github.com/mbaresakubva-cyber/W24-Quant-Engine/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) · [See all open issues](https://github.com/mbaresakubva-cyber/W24-Quant-Engine/issues) · [Report a problem or describe a use case](https://github.com/mbaresakubva-cyber/W24-Quant-Engine/issues/new/choose)

## Run your first check

Clone the repository or [download the current source](https://github.com/mbaresakubva-cyber/W24-Quant-Engine/archive/refs/heads/main.zip). Run these commands from the directory containing `pyproject.toml`. If your system uses `python3` or `py`, use that launcher throughout.

```sh
python --version
python -m examples.check_clocks
python -m unittest discover -s tests
```

The [clock example](examples/check_clocks.py) uses two assets. The first has two bars at 01:30 local time, with different UTC offsets. Those bars correspond to 05:30 and 06:30 UTC. The second asset uses UTC throughout.

Both accounts start with 500. Only the first trades. Each close requests a position and the engine fills at a later open. There are no fees in this example.

| Delay | Entry | Exit | Final portfolio value |
| --- | --- | --- | --- |
| One bar | 5 units at 100 | 5 units at 80 | 500 + 400 = 900 |
| Two bars | 6.25 units at 80 | 6.25 units at 120 | 500 + 750 = 1,250 |

The final check removes only the 06:30 UTC record from the second asset. Expect a rejection message. This protects the replay from comparing different hours as if they were simultaneous.

## Choose a change

| Area | Start here | Run a focused check |
| --- | --- | --- |
| Execution or fees | [Single-asset replay](quantengine/core.py) | `python -m unittest discover -s tests -p test_replay.py` |
| Asset calendars or allocation | [Portfolio](quantengine/portfolio.py) | `python -m unittest discover -s tests -p test_portfolio.py` |
| Window selection | [Walk-forward validation](quantengine/walkforward.py) | `python -m unittest discover -s tests -p test_portfolio.py` |
| Drawdown or bootstrap | [Risk calculations](quantengine/risk.py) | `python -m unittest discover -s tests -p test_risk_and_cli.py` |
| CSV errors or reporting | [Portfolio CLI](quantengine/portfolio_cli.py) | `python -m unittest discover -s tests -p test_portfolio_cli.py` |

If an issue already has a proposed fix, read the discussion before starting another. For a change to accounting or timing, explain how it fits the [execution model](docs/model.md) or [portfolio guide](docs/portfolio.md).

## Submit a change

1. Fork the repository, clone your fork and create a branch from the current `main`.
2. Reproduce the behavior with a small synthetic example. For a bug fix, add a test that fails on the original code.
3. Make the smallest change that solves the problem. Keep the runtime free of external dependencies. Explain any changes to existing commands or JSON fields.
4. Run the focused check and the complete test suite. For a documentation change, run the relevant example and check the links.
5. Open a pull request into `mbaresakubva-cyber/W24-Quant-Engine:main`. Describe what you observed, what changed and how you verified it. Include the relevant issue number if there is one.

## Report a discrepancy

Search [existing issues](https://github.com/mbaresakubva-cyber/W24-Quant-Engine/issues) first. Include your Python version, the W24 version or commit, the command and the first value that differs from your calculation. A few invented rows with explicit UTC offsets are usually enough. If posting about a report, include the browser and describe the view.

Everything posted here is public. Remove credentials, private paths, account identifiers, trading records and licensed data. An exported report includes the ledger, so reproduce a private problem using invented inputs before sharing it.
