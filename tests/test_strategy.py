"""Private multi-project simulations. No network or provider execution."""
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bodive import campaigns, company, director, finance, research, strategy, studio, tasks
from bodive.memory import Memory, now, Refused
from test_company import study, attest, drain


def project(db, name, price, cost, fixed=0):
    key = director.plan(db, name, price, cost, fixed)
    research.command(db, f"brief {key} digital low {price} {cost} {fixed} "
                     "| Practice | Students | Website | Test | Example")
    for n, kind in enumerate(("need", "need", "intent", "offer", "offer")):
        offer = "EUR 2500 lacks" if kind == "offer" else ""
        research.command(db, f"source {key} {kind} {now().date()} https://site{n}.example/item {offer} | Synthetic")
    return key


class StrategyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")

    def cmd(self, text):
        return company.command(self.db, text)

    def test_economics_beats_price_then_next_day_reallocation(self):
        expensive = project(self.db, "Retail practice workbook", 3000, 2450)
        lean = project(self.db, "Small practice workbook", 2000, 250, 50)
        third = study(self.db)
        self.assertEqual([p["dossier_id"] for p in self.cmd("portfolio")["projects"]],
                         [lean, third, expensive])
        item = self.cmd("portfolio "+lean)
        self.assertEqual((item["scenarios"]["base_cents"], item["impact_cents"]), (1700, 1300))
        decisions = drain(self.db)
        self.assertEqual([d["subject"] for d in decisions if d["action"] == "build"], [lean])
        self.assertIn("aplazado", self.cmd("board"))
        with patch("bodive.company.now", return_value=now()+timedelta(days=1)):
            next_build = company.run(self.db)["decisions"][0]
        self.assertEqual((next_build["action"], next_build["subject"]), ("build", third))
        self.assertEqual(len(studio.catalog(self.db)), 2)
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_private_cancel_reopen_preserve_history_and_reject_replay(self):
        key = study(self.db)
        job = director.command(self.db, "research "+key)
        cancel = f"cancel {key} 0 CONFIRMO"
        with self.assertRaises(Refused):
            company.command(self.db, cancel, "studio")
        with self.assertRaises(Refused):
            self.cmd("cancel "+key+" 0")
        self.assertTrue(self.cmd(cancel)["cancelled"])
        self.assertFalse(tasks.claim(self.db))
        self.assertTrue(tasks.report(self.db, job["id"])["project_cancelled"])
        self.db = Memory("simulation", self.db.location)
        self.assertFalse(self.cmd("reopen "+key+" 1 CONFIRMO")["cancelled"])
        with self.assertRaises(Refused):
            self.cmd(cancel)
        self.assertEqual(tasks.claim(self.db)["id"], job["id"])
        with self.assertRaises(Refused):
            self.cmd(f"cancel {key} 2 CONFIRMO")

    def test_cancel_keeps_review_reconciliation_and_approvals(self):
        key = study(self.db)
        company.run(self.db)
        task = studio.catalog(self.db)[0]["review_id"]
        attest(self.db, task)
        proposal = self.db.propose("expense", {}, 300)
        self.cmd("cancel "+key+" 0 CONFIRMO")
        finance.command(self.db, f"sample {key} 1 studio p1 s1 EUR 1000")
        actions = {i["action"] for i in drain(self.db)}
        self.assertEqual(actions, {"evaluate", "reconcile"})
        self.assertFalse(campaigns.command(self.db, "list"))
        with self.assertRaises(Refused):
            campaigns.command(self.db, f"plan {task} website example")
        self.assertEqual(self.cmd("pending")[0]["id"], proposal["id"])
        self.cmd("reopen "+key+" 1 CONFIRMO")
        self.assertIn("draft", {i["action"] for i in drain(self.db)})

    def test_evidence_overrides_lucrative_estimate(self):
        weak = director.plan(self.db, "Empty practice", 1000000, 0, 0)
        research.command(self.db, f"brief {weak} digital low 1000000 0 0 | Gap | Team | Store | Why | How")
        strong = study(self.db)
        self.assertEqual([d["subject"] for d in drain(self.db) if d["action"] == "build"], [strong])
        self.assertTrue(self.cmd("portfolio "+weak)["risks"])

    def test_risk_and_investment_scenarios_cannot_book_cash(self):
        key = study(self.db)
        drain(self.db)
        attest(self.db, studio.catalog(self.db)[0]["review_id"])
        drain(self.db)
        proposal = f"invest {key} 100 2"
        self.assertEqual(self.cmd(proposal)["recommendation"], "hold")
        finance.command(self.db, f"sample {key} 1 studio p1 s1 EUR 1200")
        self.assertIsNone(self.cmd("portfolio "+key)["variance_cents"])
        finance.command(self.db, "settle s1 1200 100 0 1100 statement01 bankline01 CONFIRMO")
        drain(self.db)
        item = self.cmd("portfolio "+key)
        self.assertEqual((item["ledger_cents"], item["expected_cents"], item["variance_cents"]), (1100, 800, 300))
        before = self.db.report()
        decision = self.cmd(proposal)
        self.assertEqual(decision["recommendation"], "owner_review")
        self.assertEqual(decision["scenarios"]["stress_cents"], 1100)
        self.assertFalse(decision["authorized"] or decision["committed"])
        self.assertEqual(self.cmd(f"invest {key} 1101 10")["recommendation"], "hold")
        self.assertEqual(self.cmd(f"invest {key} 600 1")["recommendation"], "hold")
        self.assertFalse(self.cmd("pending"))
        self.assertEqual(before, self.db.report())
        finance.command(self.db, "refund s1 1200 refund01 CONFIRMO")
        self.assertTrue(self.cmd("portfolio "+key)["hold"])
        self.assertEqual(self.cmd(proposal)["recommendation"], "hold")
        self.assertIn("neto -1.00 EUR", self.cmd("board"))
        for values in ("0 2", "10001 1", "99 1001", "-1 100", "100 1 CONFIRMO"):
            with self.assertRaises(Refused):
                self.cmd(f"invest {key} "+values)

    def test_stopped_empty_and_legacy_no_implicit_sales(self):
        key = director.plan(self.db, "Old workbook", 1000, 500, 0)
        with self.db.transaction() as q:
            self.db.audit(q, "store_watch_snapshot", snapshot=dict(rows=[
                dict(id="store", name="Legacy", price=dict(currency="USD", minor=1200), published=True,
                     sales_count=5)], limited=False))
        self.db.stop("simulation")
        self.assertIn("DETENIDO", self.cmd("board"))
        self.assertIn("neto 0.00", self.cmd("board"))
        self.assertIn("brief", self.cmd("portfolio "+key)["next_step"])
        self.assertEqual(self.cmd("portfolio")["gumroad_cache"][0]["sales_count"], 5)
        with self.assertRaises(Refused):
            self.cmd("cancel "+key+" 0 CONFIRMO")

    def test_no_new_growth_when_ceiling_reserved(self):
        study(self.db)
        row = self.db.propose("expense", {}, 10000)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertFalse(drain(self.db))
        self.assertIn("presupuesto agotado", self.cmd("board"))
        self.assertFalse(studio.catalog(self.db))
        self.assertEqual(self.db.get(row["id"])["status"], "approved")

    def test_sparse_traffic_does_not_trigger_portfolio_hold(self):
        key = study(self.db)
        def check(clicks):
            pilots = [dict(action="retire", mature=True, metrics=dict(clicks=clicks)) for _ in range(2)]
            with self.db.transaction() as q:
                db = company._bound(self.db, q)
                return strategy.project(q, finance.report(db), research._build(db, key, q),
                                        None, None, {}, pilots, 7)["hold"]
        self.assertIsNone(check(3))
        self.assertIn("dos pruebas", check(100))

    def test_same_strategy_saved_once_and_private_summary(self):
        study(self.db)
        drain(self.db)
        with self.db.transaction() as q:
            prior = finance._events(q, "strategy_plan")
        self.assertTrue(prior)
        self.cmd("alerts on")
        drain(self.db)
        text = self.cmd("board")
        for department in tasks.DEPARTMENTS:
            self.assertIn(department, text)
        self.assertEqual(text, self.cmd("board"))
        with self.db.transaction() as q:
            self.assertEqual(prior, finance._events(q, "strategy_plan"))
