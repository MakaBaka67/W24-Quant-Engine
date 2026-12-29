from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext
from random import Random
from unittest import TestCase

from quantengine import Bar, Config, above_average, first_revision, max_drawdown, run, walk_forward


START = datetime(2025, 1, 1, tzinfo=timezone.utc)


def series(*prices):
    return tuple(Bar(START + timedelta(days=i), D(p), D(p), D(p), D(p))
                 for i, p in enumerate(prices))


class ReplayTests(TestCase):
    def test_gap_is_paid(self):
        bars = (Bar(START, D(98), D(101), D(97), D(100)),
                Bar(START + timedelta(days=1), D(110), D(114), D(109), D(112)),
                Bar(START + timedelta(days=2), D(108), D(110), D(104), D(105)))
        result = run(bars, [1, 0, 0])
        self.assertEqual(result.equity, (1100, 1120, 1080))
        self.assertEqual([(f.decision_index, f.execution_index, f.side, f.price) for f in result.fills],
                         [(0, 1, "BUY", 110), (1, 2, "SELL", 108)])
        self.assertEqual(round(result.total_return, 6), D("-0.018182"))
        self.assertEqual(round(max_drawdown(result.equity), 6), D("0.035714"))

    def test_costs_both_sides_and_no_borrowing(self):
        cfg = Config(initial_cash=D("1020.10"), fee_bps=D(100), slippage_bps=D(100))
        result = run(series(100, 100, 100), [1, 0, 0], cfg)
        first, last = result.fills
        self.assertEqual((first.price, first.units, first.fee), (101, 10, D("10.10")))
        self.assertEqual((last.price, last.fee), (99, D("9.90")))
        self.assertEqual(result.marks[1].cash, 0)
        self.assertEqual(result.fees, 20)
        self.assertEqual(result.equity[-1], D("980.10"))

    def test_repeated_target_does_not_trade_again(self):
        result = run(series(1, 2, 3, 4, 5), [1, 1, 1, 0, 0])
        self.assertEqual([f.execution_index for f in result.fills], [1, 4])

    def test_delayed_targets_keep_their_order(self):
        result = run(series(10, 11, 12, 13, 14), [1, 0, 1, 0, 0], Config(delay=2))
        self.assertEqual([f.price for f in result.fills], [12, 13, 14])

    def test_no_final_liquidation(self):
        result = run(series(10, 11, 19), [1, 1, 0])
        self.assertEqual(len(result.fills), 1)
        self.assertEqual(result.marks[-1].units, 100)
        self.assertEqual(result.equity[-1], 1900)

    def test_last_decision_has_no_open_to_fill_at(self):
        self.assertEqual(run(series(10), [1]).fills, ())
        self.assertEqual(run(series(11, 12), [1, 0], Config(delay=2)).fills, ())

    def test_bad_config(self):
        for invalid in ({"initial_cash": "0"}, {"delay": 0}, {"delay": 1.2},
                        {"delay": True}, {"fee_bps": -1}, {"slippage_bps": 10000},
                        {"fee_bps": "NaN"}, {"initial_cash": "Infinity"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Config(**invalid)

    def test_bad_targets_and_empty_series(self):
        for targets in ([], [2], [True], [-1], [1, 1], [1.0]):
            with self.subTest(targets=targets), self.assertRaises(ValueError):
                run(series(10), targets)
        with self.assertRaises(ValueError):
            run([], [])

    def test_time_and_prices_checked(self):
        for prices in [(1, 2, 0, 1), (3, 2, 1, 1), (1, 2, 1, 3), (1, "NaN", 1, 2)]:
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                Bar(START, *prices)
        with self.assertRaises(ValueError):
            Bar(START.replace(tzinfo=None), 1, 1, 1, 1)
        for bars in (series(2, 1)[::-1], series(1) * 2):
            with self.assertRaises(ValueError):
                run(bars, [1, 0])

    def test_decimal_precision_is_local(self):
        bars = series(100, 137, 10)
        expected = run(bars, [1, 0, 0], Config(fee_bps=D(9)))
        with localcontext() as ctx:
            ctx.prec = 5
            actual = run(bars, [1, 0, 0], Config(fee_bps=D(9)))
            self.assertEqual(expected, actual)
            self.assertEqual(ctx.prec, 5)

    def test_random_replays_match_independent_cashflow_formula(self):
        rng = Random(704)
        for _ in range(80):
            prices = [rng.randint(50, 140) for _ in range(30)]
            flags = [rng.randrange(2) for _ in prices]
            delay = rng.randint(1, 5)
            result = run(series(*prices), flags, Config(fee_bps=D(12), slippage_bps=D(5), delay=delay))
            cash, shares = 1100.0, 0.0
            for i, mark in enumerate(result.marks):
                holding = i >= delay and flags[i - delay] == 1
                if holding and not shares:
                    shares, cash = cash / prices[i] / 1.0005 / 1.0012, 0.0
                elif not holding and shares:
                    cash, shares = shares * prices[i] * 0.9995 * 0.9988, 0.0
                self.assertAlmostEqual(float(mark.equity), cash + prices[i] * shares, places=7)
                self.assertGreaterEqual(mark.cash, 0)
                self.assertEqual(bool(mark.units), holding)


class ValidationTests(TestCase):
    def test_warmup_and_ties(self):
        self.assertEqual(above_average(series(9, 10, 10, 9), 2), (0, 1, 0, 0))
        self.assertEqual(above_average(series(1, 2), 5), (0, 0))
        with self.assertRaises(ValueError):
            above_average(series(4), 0)

    def test_trailing_mean_is_prefix_stable(self):
        self.assertIsNone(first_revision(series(10, 11, 19, 13, 7), lambda x: above_average(x, 3)))

    def test_finds_future_dependency(self):
        def cheating(bars):
            return [int(b.close > a.close) for a, b in zip(bars, bars[1:])] + [0]
        mismatch = first_revision(series(10, 11, 7), cheating)
        self.assertEqual((mismatch.index, mismatch.prefix_length), (0, 1))
        self.assertEqual((mismatch.prefix_target, mismatch.full_target), (0, 1))

    def test_bad_strategy_length(self):
        with self.assertRaises(ValueError):
            first_revision(series(4, 5), lambda _: [])

    def test_future_bar_changes_leave_prior_ledger_unchanged(self):
        a, b = series(4, 5, 2, 10, 11), series(4, 5, 2, 10, 1)
        ra, rb = (run(x, above_average(x, 2)) for x in (a, b))
        self.assertEqual(ra.marks[:4], rb.marks[:4])
        self.assertEqual([f for f in ra.fills if f.execution_index < 4],
                         [f for f in rb.fills if f.execution_index < 4])

    def test_windows_have_a_gap_and_non_overlapping_tests(self):
        self.assertEqual(list(walk_forward(10, 4, 2, 1)),
                         [(range(4), range(5, 7)), (range(2, 6), range(7, 9))])
        self.assertEqual(list(walk_forward(6, 4, 2, 1)), [])
        with self.assertRaises(ValueError):
            list(walk_forward(12, 3, 2, -1))
