# Contributing to W24 Quant Engine

A useful report can be three rows long. Give the smallest invented CSV that reproduces the issue, the exact command, the Python version, and the fills or balance you expected. Please remove private data and keys.

## First contributions

- Add a daylight-saving transition case that includes two distinct UTC offsets.
- Show how a delayed exit changes exposure across a price gap.
- Compare a short drawdown path with a hand calculation under resampling.
- Improve an example that was hard to follow on your first run.
- Test a partial portfolio allocation and explain the uninvested balance.
- Check an open position that crosses a walk-forward boundary.

## Before opening a pull request

1. Create a branch from the latest main branch.
2. Add a failing test that captures the problem. Include small synthetic data only.
3. Make a focused change. Document any change to timing or accounting.
4. Run the checks below on Python 3.11 or later.
5. In the pull request, describe the problem, the fix and the checks you ran.

```sh
python -m unittest discover -s tests -v
python -m w24_quant_engine
python -m examples.audit
python -m w24_quant_engine portfolio --demo
```

Keep the default runtime free of external packages. Do not send exchange credentials, account statements, paid datasets or third-party code you cannot share.
