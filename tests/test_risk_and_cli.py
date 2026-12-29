import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from quantengine import bootstrap, max_drawdown
from quantengine.__main__ import main
from quantengine.io import read_csv


HEADER = "time,open,high,low,close,target\n"
FIRST = "2025-01-06T02:00:00+02:00,98,101,97,100,1\n"


class RiskTests(unittest.TestCase):
    def test_running_peak_and_recovery(self):
        self.assertEqual(max_drawdown([100, 120, 96, 130, 117]), Decimal("0.2"))
        self.assertEqual(max_drawdown([100, 101, 102]), 0)
        self.assertEqual(max_drawdown([10]), 0)

    def test_flat_stress(self):
        outcome = bootstrap([55] * 10, paths=37, block=4)
        self.assertEqual(outcome.drawdown_p95, 0)
        self.assertEqual(outcome.return_p05, 0)
        self.assertEqual(outcome.return_p95, 0)

    def test_two_marks(self):
        outcome = bootstrap([100, 75], paths=1)
        self.assertEqual(outcome.drawdown_p95, Decimal("0.25"))
        self.assertEqual(outcome.return_p50, Decimal("-0.25"))

    def test_full_blocks_keep_total_return(self):
        outcome = bootstrap([10, 20, 10, 40], paths=30, block=3)
        self.assertEqual(outcome.return_p05, 3)
        self.assertEqual(outcome.return_p95, 3)

    def test_fixed_seed_preserves_stress_output(self):
        curve = [100, 105, 91, 122, 101, 87, 99]
        a = bootstrap(curve, paths=40, seed=1, block=2)
        b = bootstrap(curve, paths=40, seed=1, block=2)
        c = bootstrap(curve, paths=40, seed=2, block=2)
        self.assertEqual(a, b)
        self.assertNotEqual(a.return_p50, c.return_p50)
        self.assertLessEqual(a.return_p05, a.return_p50)
        self.assertLessEqual(a.return_p50, a.return_p95)
        self.assertTrue(0 <= a.drawdown_p95 <= 1)

    def test_invalid_paths_and_equity(self):
        for values in ([], [0, 1], [1, -1], [1, "Inf"], ["NaN"]):
            with self.assertRaises(ValueError):
                max_drawdown(values)
        for opts in ({"paths": 0}, {"block": 0}, {"block": 2}, {"seed": "a"}):
            with self.assertRaises(ValueError):
                bootstrap([1, 2], **opts)
        with self.assertRaises(ValueError):
            bootstrap([1])


class CSVTests(unittest.TestCase):
    def test_normalize_to_utc(self):
        bars, targets = read_csv(io.StringIO(HEADER + FIRST))
        self.assertEqual(bars[0].time.isoformat(), "2025-01-06T00:00:00+00:00")
        self.assertEqual(targets, (1,))

    def test_missing_or_duplicate_fields(self):
        for header in ["time,open", HEADER.replace("time,", "time,time,")]:
            with self.assertRaises(ValueError):
                read_csv(io.StringIO(header))

    def test_failure_includes_line_number(self):
        for row in [FIRST.rstrip() + ",extra", FIRST.replace(",1\n", "\n"),
                    FIRST.replace("+02:00", ""), FIRST.replace(",1\n", ",2\n"),
                    FIRST.replace("98", "NaN"), FIRST.replace("101", "90"),
                    FIRST.replace("97", "-100")]:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "CSV line 2"):
                read_csv(io.StringIO(HEADER + row))

    def test_offset_equivalent_timestamp_is_duplicate(self):
        with self.assertRaisesRegex(ValueError, "CSV line 3"):
            read_csv(io.StringIO(HEADER + FIRST + FIRST.replace("02:00:00+02:00", "00:00:00Z")))


class CLITests(unittest.TestCase):
    def invoke(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            main(list(argv))
        return buf.getvalue()

    def test_compatible_api(self):
        import quantengine
        import w24_quant_engine as w24

        for name in quantengine.__all__:
            self.assertIs(getattr(w24, name), getattr(quantengine, name))
        self.assertIs(w24.read_csv, read_csv)
        self.assertEqual(w24.__version__, quantengine.__version__)

    def test_module_entry_points_agree(self):
        def replay(module):
            output = subprocess.check_output(
                [sys.executable, "-m", module, "--fee-bps", "10", "--json"], text=True
            )
            return json.loads(output)

        self.assertEqual(replay("w24_quant_engine"), replay("quantengine"))
        self.assertIn("W24 Quant Engine", self.invoke())

    def test_builtin_example(self):
        report = self.invoke()
        self.assertIn("Return -1.82%", report)
        self.assertIn("Max drawdown 3.57%", report)

    def test_json_ledger(self):
        report = json.loads(self.invoke("--json"))
        self.assertEqual(report["summary"]["final_equity"], "1080")
        self.assertEqual(report["marks"][0]["time"], "2025-01-06T00:00:00Z")
        self.assertEqual(report["fills"][1]["decision_index"], 1)
        self.assertEqual(report["fills"][1]["execution_index"], 2)
        self.assertFalse(report["summary"]["open_position"])
        self.assertIsNone(report["stress"])

    def test_file_without_targets(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            rows = (HEADER + FIRST + FIRST.replace("01-06", "01-07")).splitlines()
            path.write_text("\n".join(line.rsplit(",", 1)[0] for line in rows), encoding="utf-8-sig")
            params = [str(path), "--window", "2", "--json", "--paths", "5", "--seed", "1"]
            out = self.invoke(*params)
            self.assertEqual(out, self.invoke(*params))
            obj = json.loads(out)
            self.assertEqual(obj["stress"]["seed"], 1)
            self.assertEqual(obj["strategy"]["window"], 2)

    def test_validation_exit_status(self):
        for args in [["--delay", "0"], ["--fee-bps", "inf"], ["--paths", "0"],
                     ["--slippage-bps", "-5"], ["--block", "2"], ["--window", "0"]]:
            errors = io.StringIO()
            with redirect_stderr(errors), self.assertRaises(SystemExit) as exc:
                main(args)
            self.assertEqual(exc.exception.code, 2)
            self.assertIn("error:", errors.getvalue())
            self.assertNotIn("Traceback", errors.getvalue())
