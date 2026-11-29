import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from openpyxl import load_workbook

from bodive.memory import Refused
from bodive.pilot_metrics import summarize


class CommercialPilotTests(unittest.TestCase):
    def test_cli_exports_offline_workbook_and_refuses_overwrite(self):
        with TemporaryDirectory() as path:
            output = Path(path) / "pilot.xlsx"
            env = {**os.environ, "BODIVE_MODE": "simulation",
                   "BODIVE_STATE_PATH": str(Path(path) / "state.sqlite")}
            cmd = [sys.executable, "-m", "bodive.cli", "catalog-preview",
                   "client_profitability", str(output)]
            result = subprocess.run(cmd, env=env, capture_output=True, check=True)
            self.assertFalse(json.loads(result.stdout)["published"])
            previous_bytes = output.read_bytes()
            retry = subprocess.run(cmd, env=env, capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertEqual(output.read_bytes(), previous_bytes)
            with output.open("rb") as stream:
                workbook = load_workbook(stream)
                self.addCleanup(workbook.close)
                sheet = workbook["Clients"]
                self.assertEqual(workbook.sheetnames, ["Start Here", "Clients", "Example"])
                self.assertTrue(all(cell.value is None for cell in sheet[2][:7]))
                self.assertEqual(sheet["H2"].value, '=IF(COUNT(D2:G2)=0,"",D2-E2)')
                self.assertEqual(sheet["I2"].value, '=IF(COUNT(D2:G2)=0,"",E2-F2)')
                self.assertEqual(sheet["J2"].value, '=IF(COUNT(D2:G2)=0,"",D2-G2)')
                self.assertEqual(sheet["K2"].value,
                                 '=IF(COUNT(D2:G2)=0,"",IF(SUM(B2:C2)=0,"",J2/SUM(B2:C2)))')
                self.assertIn("J101", sheet["K101"].value)
                self.assertEqual(sheet["J103"].value, "=SUM(J2:J101)")
                self.assertEqual(sheet["K103"].value,
                                 '=IF(SUM(B103:C103)=0,"",J103/SUM(B103:C103))')
                self.assertEqual(workbook["Example"]["D2"].value, 600)
                self.assertFalse(workbook._external_links)

    def test_metrics_do_not_double_count_or_book_sales(self):
        row = {"channel": "owned", "visits": 20, "checkout_starts": 4,
               "paid_orders": 3, "refunded_orders": 1}
        report = summarize([row])
        self.assertFalse(report["booked"])
        self.assertEqual(report["channels"][0]["retained_conversion"], 0.1)
        without_checkout = summarize([{**row, "checkout_starts": None}])
        self.assertIsNone(without_checkout["channels"][0]["checkout_starts"])
        self.assertEqual(without_checkout["channels"][0]["retained_conversion"], 0.1)
        for rows in ([row, row], [{**row, "checkout_starts": 2}],
                     [{**row, "paid_orders": True}], [{**row, "email": "extra"}]):
            with self.subTest(rows=rows), self.assertRaises(Refused):
                summarize(rows)

    def test_zero_visits_leave_conversion_unknown(self):
        row = {"channel": "community", "visits": 0, "checkout_starts": 0,
               "paid_orders": 0, "refunded_orders": 0}
        self.assertIsNone(summarize([row])["channels"][0]["retained_conversion"])

    def test_review_uses_attributed_visits_and_retained_orders(self):
        for visits, paid, refunded, expected in (
            (99, 1, 1, "collect_more_attributed_visits"),
            (100, 1, 1, "review_listing_and_offer"),
            (100, 1, 0, "continue_tracking_retained_orders"),
            (50, 4, 1, "verify_payouts_and_repeat"),
        ):
            with self.subTest(visits=visits, paid=paid, refunded=refunded):
                row = {"channel": "owned", "visits": visits, "checkout_starts": None,
                       "paid_orders": paid, "refunded_orders": refunded}
                self.assertEqual(summarize([row])["channels"][0]["suggested_review"], expected)
