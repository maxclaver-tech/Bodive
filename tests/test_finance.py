import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import cli, director, finance, settlements, supervisor, tasks
from bodive.memory import Memory, Refused


class FinanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")
        self.key = director.plan(self.db, "Sample product", 1000, 200, 300)

    def cmd(self, text):
        return finance.command(self.db, text)

    def stage(self, sale="s1", currency="EUR"):
        return self.cmd(f"sample {self.key} - studio p1 {sale} {currency} 1200")

    def purchase(self, category, amount, ref, units=0):
        proposal = self.cmd(f"propose {self.key} studio {category} {amount} {units} | Supplies")
        key = proposal["id"]
        self.db.decide(key, proposal["digest"], True, "simulation")
        self.db.claim(key, {"expense"})
        self.cmd(f"cost {key} {amount} {ref} CONFIRMO")
        return key

    def test_isolated_cash_pending_forecast_and_legacy(self):
        self.db.income(700, "old")
        self.db.record_product_receipt(self.key, 100, 25, "legacy", "simulation")
        self.stage()
        self.stage()
        self.stage("s2", "USD")
        result = self.cmd("report")
        self.assertEqual(result["mode"], "simulation")
        self.assertEqual(result["company"]["pending_minor"], {"EUR":1200, "USD":1200})
        self.assertEqual(result["company"]["profit_cents"], 0)
        self.assertEqual(result["excluded_legacy_income_cents"], 775)
        forecast = self.cmd("forecast 1200 10 1000 300 200")
        self.assertFalse(forecast["booked"])
        self.assertEqual(forecast["rows"][0]["hypothetical_profit_cents"], 8500)
        self.assertEqual(self.cmd("report")["company"], result["company"])
        self.assertEqual(self.cmd("reinvest " + self.key)["ceiling_cents"], 0)

    def test_fees_profit_margins_and_department_totals(self):
        self.stage()
        self.stage("s2", "USD")
        self.cmd("settle s1 1200 130 70 1000 line-1 bank-1 CONFIRMO")
        for mismatch in ("", "GBP 1200 ", "USD 1100 "):
            with self.assertRaises(Refused):
                self.cmd(f"settle s2 1100 100 0 1000 line-2 bank-2 {mismatch}CONFIRMO")
        self.assertEqual(len(self.cmd("pending")["sales"]), 1)
        self.cmd("settle s2 1100 100 0 1000 line-2 bank-2 USD 1200 CONFIRMO")
        self.assertEqual(self.cmd("pending")["sales"], [])
        self.db.hosting_cost(800, "invoice", "simulation")
        self.purchase("manufacturing", 300, "make")
        proposal = self.db.propose("expense", {}, 200)
        tasks.add(self.db, "d1", "marketing", "Test", 7, "Proof", approval=proposal["id"])
        self.db.decide(proposal["id"], proposal["digest"], True, "simulation")
        result = self.cmd("report")
        cash = result["company"]
        self.assertEqual(cash["fees_cents"], 230)
        self.assertEqual(cash["other_deductions_cents"], 70)
        self.assertEqual(cash["infrastructure_cents"], 800)
        self.assertEqual(cash["manufacturing_cents"], 300)
        self.assertEqual(cash["expenses_cents"], 1100)
        self.assertEqual(cash["profit_cents"], 900)
        self.assertEqual(cash["margin_bps"], 3913)
        self.assertEqual(result["departments"]["marketing"]["held_cents"], 200)
        self.assertEqual(self.cmd("product "+self.key)["profit_cents"], 1700)
        self.assertEqual(self.cmd("department studio")["profit_cents"], 1700)
        self.assertEqual(result["budget"]["available_cents"], 8700)
        for group in ("departments", "products"):
            self.assertEqual(sum(x["profit_cents"] for x in result[group].values()), cash["profit_cents"])
        self.assertEqual(self.db.report()["profit_cents"], cash["profit_cents"])
        self.assertEqual(self.db.product_receipts(self.key)["net"], 2000)
        self.assertIn("SIMULACIÓN", director.command(self.db, "finance"))

    def test_rejects_mismatches_and_reused_evidence_atomically(self):
        self.stage()
        for bad in ("s1 1000 10 0 990 a b", "s1 1200 10 0 100 a b",
                    "absent 1200 10 0 1190 a b", "s1 1200 10 0 1190 a a"):
            with self.assertRaises(Refused):
                self.cmd(f"settle {bad} CONFIRMO")
        with self.assertRaises(Refused):
            self.cmd("settle s1 1200 10 0 1190 a b")
        with self.assertRaises(Refused):
            self.cmd(f"sample {self.key} - marketing p1 s1 EUR 1200")
        with patch.object(Memory, "_post_receipt", side_effect=Refused("rollback")):
            with self.assertRaises(Refused):
                self.cmd("settle s1 1200 10 0 1190 a b CONFIRMO")
        self.assertEqual(self.db.report()["income_cents"], 0)
        self.cmd("settle s1 1200 10 0 1190 a b CONFIRMO")
        self.stage("s2")
        for proof in ("a c", "c b", "c a"):
            with self.assertRaises(Refused):
                self.cmd(f"settle s2 1200 10 0 1190 {proof} CONFIRMO")
        self.assertEqual(self.cmd("report")["company"]["payouts"], 1)

    def test_refund_before_and_after_settlement(self):
        self.stage()
        self.cmd("refund s1 0 cancel CONFIRMO")
        self.assertFalse(self.cmd("report")["company"]["pending_minor"])
        with self.assertRaises(Refused):
            self.cmd("settle s1 1200 50 0 1150 one two CONFIRMO")
        self.stage("s2")
        self.cmd("settle s2 1200 50 0 1150 one two CONFIRMO")
        for amount in (1201, 0):
            with self.assertRaises(Refused):
                self.cmd(f"refund s2 {amount} debit CONFIRMO")
        self.cmd("refund s2 1200 debit CONFIRMO")
        with self.assertRaises(Refused):
            self.cmd("refund s2 1200 again CONFIRMO")
        reopened = Memory(self.db.mode, self.db.location)
        self.assertEqual(reopened.report()["profit_cents"], -50)
        self.assertEqual(reopened.product_receipts(self.key)["net"], -50)
        self.assertEqual(finance.report(reopened)["company"]["profit_cents"], -50)
        self.assertEqual(reopened.report()["available_cents"], 10000)

    def test_inventory_cost_rounding_and_concurrency(self):
        lot = self.purchase("inventory", 1000, "inv", units=3)
        self.assertEqual(self.cmd(f"use {lot} 1 sale1 CONFIRMO")["value_cents"], 666)
        with self.assertRaises(Refused):
            self.cmd(f"use {lot} 1 sale1 CONFIRMO")
        def attempt(i):
            try:
                return self.cmd(f"use {lot} 2 shipment{i} CONFIRMO")["remaining"]
            except Refused:
                return -1
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(2))), [-1,0])
        self.assertEqual(self.cmd("inventory")["inventory"][lot]["value_cents"], 0)
        self.assertEqual(self.cmd("report")["company"]["profit_cents"], -1000)

    def test_expense_requires_decision_and_claim(self):
        row = self.cmd(f"propose {self.key} studio manufacturing 500 0 | Proof")
        cost = f"cost {row['id']} 480 bill CONFIRMO"
        with self.assertRaises(Refused):
            self.cmd(cost)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertEqual(self.cmd("report")["budget"]["approved_cents"], 500)
        with self.assertRaises(Refused):
            self.cmd(cost)
        self.db.claim(row["id"], {"expense"})
        self.assertEqual(self.cmd("report")["budget"]["claimed_cents"], 500)
        with self.assertRaises(Refused):
            self.cmd(cost.replace("480","501"))
        self.cmd(cost)
        with self.assertRaises(Refused):
            self.cmd(cost)
        self.assertEqual(self.cmd("report")["budget"]["available_cents"], 9520)
        with self.assertRaises(Refused):
            self.purchase("manufacturing", 9521, "over")

    def test_live_cli_and_unverified_legacy_routes_closed(self):
        live = Memory("live","unused")
        for instruction in ("sample x - studio p s EUR 50", "settle s 50 0 0 50 a b CONFIRMO",
                            "propose - studio other 50 0 | Test"):
            with self.assertRaises(Refused):
                cli.execute(cli.parser().parse_args(["finance", instruction]), live, None)
        with self.assertRaises(Refused):
            live.income(123, "unverified")
        with self.assertRaises(Refused):
            live.record_product_receipt("x", 123, 0, "unverified", "telegram:42")
        with self.assertRaises(Refused):
            settlements.observe(live, "x", "-", "studio", "p", "s",
                                actor="telegram:42", sample=("EUR",123))

    def test_private_messages_and_stop(self):
        telegram = Mock(operator=42)
        message = {"chat": {"type":"private", "id":42}, "from":{"id":42, "is_bot":False},
                   "text":"/finance report"}
        supervisor.on_message(self.db, telegram, {**message, "forward_origin":{}})
        telegram.send.assert_not_called()
        supervisor.on_message(self.db, telegram, message)
        self.assertIn("SIMULACIÓN",telegram.send.call_args.args[0])
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.stage()
        self.assertTrue(self.cmd("report")["stopped"])

    @patch.dict(os.environ, GUMROAD_ACCESS_TOKEN="fake")
    def test_provider_recheck_and_no_buyer_data(self):
        # Exercise the live adapter with an isolated SQLite backend and fake HTTP only.
        db = Mock(mode="live", wraps=self.db)
        http = Mock()
        item = dict(id="s", product_id="p", price=1200, currency="eur", test=False,
                    refunded=False, disputed=False, chargebacked=False, email="private@example.invalid")
        http.request.return_value = {"success":True,"sale":item}
        cmd = lambda text: finance.command(db, text, "telegram:42", http)
        for field in ("test","refunded","disputed","chargebacked","partially_refunded"):
            http.request.return_value["sale"] = dict(item, **{field:True})
            with self.assertRaises(Refused):
                cmd(f"observe {self.key} - studio p s")
        http.request.return_value["sale"] = item
        with self.assertRaises(Refused):
            cmd(f"observe {self.key} - studio other s")
        cmd(f"observe {self.key} - studio p s")
        item["price"] = 1000
        with self.assertRaises(Refused):
            cmd("settle s 1200 100 0 1100 line bank CONFIRMO")
        self.assertEqual(self.db.report()["income_cents"], 0)
        item["price"] = 1200
        cmd("settle s 1200 100 0 1100 line bank CONFIRMO")
        with self.assertRaises(Refused):
            cmd("refund s 1200 debit CONFIRMO")
        item["refunded"] = True
        cmd("refund s 1200 debit CONFIRMO")
        self.assertNotIn("private@", str(self.db.events()))

    def test_invoice_cannot_be_charged_twice_or_forge_a_lot(self):
        self.db.hosting_cost(700, "cloud1", "simulation")
        with self.assertRaises(Refused):
            self.purchase("infrastructure", 700, "cloud1")
        self.assertEqual(self.cmd("report")["company"]["expenses_cents"], 700)
        self.assertEqual(self.cmd("report")["budget"]["claimed_cents"], 700)
        with self.assertRaises(Refused):
            self.cmd("propose - studio inventory 800 2 | missing dossier")
        with self.assertRaises(Refused):
            self.cmd(f"propose {self.key} studio manufacturing 800 2 | wrong type")
        with self.assertRaises(Refused):
            self.cmd("use unknown 2 reference CONFIRMO")

    def test_expired_budget_and_reconciliation_after_interruption(self):
        row = self.cmd("propose - finance infrastructure 10000 0 | Existing provider")
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertEqual(self.cmd("report")["budget"]["available_cents"], 0)
        with self.db.transaction() as query:
            query("update approvals set expires_at='2000-01-01' where id=?", row["id"])
        self.assertEqual(self.cmd("report")["budget"]["available_cents"], 10000)
        with self.assertRaises(Refused):
            self.db.claim(row["id"], {"expense"})
        self.purchase("infrastructure", 500, "invoice1")
        self.assertEqual(self.cmd("department studio")["infrastructure_cents"], 500)
        self.assertEqual(self.cmd("report")["budget"]["available_cents"], 9500)

    def test_existing_offline_demo_without_site_packages(self):
        env = dict(os.environ, BODIVE_MODE="simulation", BODIVE_STATE_PATH=str(self.db.location))
        for args in (["plan", "Client onboarding"], ["report"], ["finance", "report"]):
            subprocess.run([sys.executable, "-S", "-m", "bodive.cli", *args], env=env,
                           stdout=subprocess.DEVNULL, check=True, timeout=10)
