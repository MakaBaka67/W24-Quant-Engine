"""Accounting, delayed fills and walk-forward isolation on invented prices."""

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, localcontext

from w24_quant_engine import (
    Bar, Config, above_average, max_drawdown, run, run_portfolio, synthetic_panel,
    validate_windows,
)


def series(prices, offset=0):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return tuple(Bar(start + timedelta(days=i + offset), p, p, p, p) for i, p in enumerate(prices))


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.a = series([100, 100, 110, 120])
        self.b = series([50, 50, 45, 40])
        self.panel = {"B": self.b, "A": self.a}
        self.targets = {"A": [1, 1, 0, 0], "B": [1, 1, 0, 0]}

    def test_capital_is_shared_once(self):
        p = run_portfolio(self.panel, self.targets, Config(1000))
        self.assertEqual(p.equity, (1000, 1000, 1000, 1000))
        self.assertEqual(p.drawdown, 0)
        self.assertEqual([s.result.equity[-1] for s in p.sleeves], [600, 400])
        self.assertEqual([len(s.result.fills) for s in p.sleeves], [2, 2])

    def test_mixed_weights_and_idle_reserve(self):
        p = run_portfolio(self.panel, self.targets, Config(1000), weights={"A": ".6", "B": ".2"})
        self.assertEqual(p.reserve, 200)
        self.assertEqual(p.equity, (1000, 1000, 1040, 1080))
        self.assertEqual(p.total_return, Decimal(".08"))

    def test_three_way_split_and_deterministic_order(self):
        assets = dict(self.panel, C=self.a)
        signals = dict(self.targets, C=[0] * 4)
        a = run_portfolio(assets, signals, Config(100))
        b = run_portfolio(dict(reversed(assets.items())), signals, Config(100))
        self.assertEqual(a, b)
        self.assertEqual(a.reserve, 0)
        self.assertEqual(a.equity[0], 100)
        self.assertEqual(tuple(s.symbol for s in a.sleeves), ("A", "B", "C"))

    def test_composed_costs_and_delayed_fills(self):
        config = Config("2040.20", 100, 100, 2)
        p = run_portfolio({"A": series([100] * 4), "B": series([100] * 4)},
                          {"A": [1, 0, 0, 0], "B": [1, 0, 0, 0]}, config)
        self.assertEqual(p.fees, 40)
        self.assertEqual(p.equity[-1], Decimal("1960.20"))
        for sleeve in p.sleeves:
            self.assertEqual([f.execution_index for f in sleeve.result.fills], [2, 3])
            self.assertTrue(all(m.cash >= 0 for m in sleeve.result.marks))

    def test_one_asset_matches_existing_replay(self):
        config = Config(1100, 10, 4, 2)
        replay = run(self.a, self.targets["A"], config)
        p = run_portfolio({"A": iter(self.a)}, {"A": iter(self.targets["A"])}, config)
        self.assertEqual(p.sleeves[0].result, replay)
        self.assertEqual(p.equity, replay.equity)
        self.assertEqual(p.fees, replay.fees)

    def test_misaligned_timestamps_and_missing_rows(self):
        for wrong in (self.a[:-1], series([100] * 4, 1), self.a[::-1]):
            with self.subTest(series=wrong), self.assertRaises(ValueError):
                run_portfolio({"A": self.a, "B": wrong}, self.targets)

    def test_symbols_weights_and_target_keys(self):
        for bad in ("", "A B", "a" * 33, "<b>", 1):
            with self.subTest(symbol=bad), self.assertRaises(ValueError):
                run_portfolio({bad: self.a}, {bad: self.targets["A"]})
        for weights in ({"A": ".7"}, {"A": 1, "B": ".1"}, {"A": 1, "B": "1e-40"},
                        {"A": -1, "B": 1}, {"A": 0, "B": 1}, {"A": ".1", "B": "NaN"}):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                run_portfolio(self.panel, self.targets, weights=weights)
        for targets in ({}, {"A": [1]}, dict(self.targets, C=[]), dict(self.targets, B=[0.5] * 4)):
            with self.assertRaises(ValueError):
                run_portfolio(self.panel, targets)
        with self.assertRaises(ValueError):
            run_portfolio({}, {})

    def test_ambient_decimal_context_does_not_change_replay(self):
        result = run_portfolio(self.panel, self.targets, Config(1000, 9, 3))
        with localcontext(Context(prec=4)):
            other = run_portfolio(self.panel, self.targets, Config(1000, 9, 3))
            self.assertEqual(result, other)
            self.assertEqual(result.total_return, other.total_return)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.bars = series([10, 12, 11, 9, 13, 11, 12, 18, 10, 15, 14, 19, 18, 17, 22, 25, 24])
        self.opts = dict(train=6, test=3, gap=1, config=Config(1000, 7, 4))

    def fit(self, bars):
        return validate_windows({"A": bars}, [4, 2, 3], **self.opts)

    def test_fold_coverage_tail_and_start_in_cash(self):
        result = self.fit(self.bars)
        self.assertEqual(len(result.folds), 3)
        self.assertEqual(result.unused_tail, 1)
        self.assertEqual(result.folds[0].train_end, self.bars[5].time)
        self.assertEqual(result.folds[0].test_start, self.bars[7].time)
        self.assertEqual(result.folds[-1].test_end, self.bars[15].time)
        self.assertEqual(len(result.portfolio.equity), 9)
        self.assertEqual(result.portfolio.equity[0], 1000)
        self.assertEqual(result.portfolio, self.fit(self.bars[:-1]).portfolio)

    def test_gap_and_test_prices_cannot_change_training_selection(self):
        first = self.fit(self.bars).folds[0]
        perturbed = self.bars[:6] + series([500, 1, 600, 1, 500, 10, 9, 10, 100, 10, 10], 6)
        after = self.fit(perturbed).folds[0]
        self.assertEqual((first.window, first.scores), (after.window, after.scores))

    def test_future_changes_preserve_earlier_decisions_and_fills(self):
        a = self.fit(self.bars)
        b = self.fit(self.bars[:12] + series([10, 1000, 3, 2000, 30], 12))
        self.assertEqual(a.folds[0], b.folds[0])
        self.assertEqual(a.folds[1].scores, b.folds[1].scores)
        left, right = (v.portfolio.sleeves[0].result for v in (a, b))
        self.assertEqual(left.marks[:5], right.marks[:5])
        self.assertEqual([f for f in left.fills if f.execution_index < 5],
                         [f for f in right.fills if f.execution_index < 5])

    def test_training_scores_match_separate_costed_replays(self):
        result = self.fit(self.bars)
        for i, fold in enumerate(result.folds):
            sample = self.bars[i * 3:i * 3 + 6]
            for score in fold.scores:
                replay = run(sample, above_average(sample, score.window), self.opts["config"])
                self.assertEqual(score.net_return, replay.total_return)
            self.assertEqual(fold.window, max(fold.scores, key=lambda s: s.net_return).window)

    def test_ties_choose_smallest_window_without_testing(self):
        result = self.fit(series([10] * 17))
        self.assertEqual([f.window for f in result.folds], [2, 2, 2])
        self.assertEqual(result.portfolio.fees, 0)

    def test_warm_up_without_pre_test_orders(self):
        bars = series(range(10, 25))
        v = validate_windows({"A": bars}, [3], train=5, test=3, gap=1)
        replay = v.portfolio.sleeves[0].result
        self.assertEqual(replay.marks[0].target, 1)
        self.assertEqual(replay.marks[0].units, 0)
        self.assertEqual(len(replay.fills), 1)
        self.assertEqual(replay.fills[0].execution_index, 1)

    def test_delayed_order_crosses_fold_boundary(self):
        bars = series([10, 10, 10, 10, 9, 8, 10, 12, 14, 11])
        result = validate_windows({"A": bars}, [2], train=4, test=3, config=Config(delay=2))
        replay = result.portfolio.sleeves[0].result
        self.assertEqual([(f.decision_index, f.execution_index) for f in replay.fills], [(2, 4)])
        self.assertEqual(replay.fills[0].price, 14)

    def test_fold_returns_and_drawdowns_include_boundary_jump(self):
        p = self.fit(self.bars)
        start = p.portfolio.config.initial_cash
        with localcontext(Context(prec=34)):
            for index, fold in enumerate(p.folds):
                curve = (start,) + p.portfolio.equity[3 * index:3 * index + 3]
                self.assertEqual(fold.net_return, curve[-1] / start - 1)
                self.assertEqual(fold.drawdown, max_drawdown(curve))
                start = curve[-1]
            self.assertEqual(start, p.portfolio.equity[-1])

    def test_reject_invalid_splits_and_candidates(self):
        for opts in (dict(train=18), dict(gap=-1), dict(test=1), dict(train=0), dict(test=True)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                validate_windows({"A": self.bars}, [2], **(self.opts | opts))
        for windows in ([], [2, 2], [True], [1], [6], [3.5]):
            with self.subTest(windows=windows), self.assertRaises(ValueError):
                validate_windows({"A": self.bars}, windows, **self.opts)

    def test_demo_composes_one_weighted_out_of_sample_curve(self):
        panel = synthetic_panel()
        weights = {"ORBIT": ".35", "GROVE": ".25", "TIDE": ".25"}
        config = Config(10000, 5, 2)
        result = validate_windows(panel, [5, 10, 20, 40], train=90, test=30, gap=2,
                                  config=config, weights=weights)
        self.assertEqual(result.portfolio.reserve, 1500)
        self.assertEqual(len(result.folds), 6)
        signals = {}
        for name, bars in panel.items():
            signals[name] = [
                above_average(bars[:i+1], result.folds[(i-92)//30].window)[-1]
                for i in range(92, len(bars))
            ]
        expected = run_portfolio({s: bars[92:] for s, bars in panel.items()},
                                 signals, config, weights=weights)
        self.assertEqual(result.portfolio, expected)
