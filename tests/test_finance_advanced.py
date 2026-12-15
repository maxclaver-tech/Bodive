"""Finance 18. Isolated records only. No platform, cash transfer or model execution."""
from datetime import datetime, UTC
import json
import unittest
from unittest.mock import patch

import test_campaigns
import test_finance
from bodive import (company, company_reports, finance, research, tasks)
from bodive.memory import Memory, Refused, canonical


class FinanceControlTests(unittest.TestCase):
    def setUp(self):
        f = test_finance.FinanceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.db = f.db
        self.cmd = f.cmd
        self.key = f.key

    def settle(self):
        self.f.stage()
        self.cmd("settle s1 1200 100 50 1050 fee-line bank-one CONFIRMO")

    def test_scenarios_rounding_break_even_and_no_writes(self):
        before = self.db.events()
        forecast = self.cmd("forecast 999 5 1000 1000 399")
        self.assertEqual(forecast["basis"], "forecast")
        self.assertFalse(forecast["booked"] or forecast["authorized"])
        self.assertEqual(forecast["fee_per_sale_cents"], 100)
        self.assertEqual(forecast["break_even_units"], 2)
        cases = forecast["scenarios"]
        for label, units, profit in (("adverse",2,0), ("central",5,1500), ("optimistic",8,3000)):
            self.assertEqual(cases[label]["units"], units)
            self.assertEqual(cases[label]["hypothetical_profit_cents"], profit)
        self.assertIsNone(self.cmd("forecast 100 3 10000 20 1")["break_even_units"])
        self.assertIsNone(self.cmd("forecast 100 0 0 0 0")["scenarios"]["central"]["roi_bps"])
        self.assertEqual(self.db.events(), before)

    def test_cash_months_use_refund_date_and_ignore_foreign_pending(self):
        self.f.stage()
        with patch("bodive.settlements.now", return_value=datetime(2026,1,31,23,59,tzinfo=UTC)):
            self.cmd("settle s1 1200 100 50 1050 fee-line bank-one CONFIRMO")
        with patch("bodive.settlements.now", return_value=datetime(2026,2,1,tzinfo=UTC)):
            self.cmd("refund s1 1200 debit CONFIRMO")
        self.f.stage("s2", "USD")
        result = self.cmd("report")
        self.assertEqual([r["month_utc"] for r in result["cash_flow"]], ["2026-01","2026-02"])
        self.assertEqual([r["change_cents"] for r in result["cash_flow"]], [1050,-1200])
        self.assertEqual(result["cash_flow"][-1]["cumulative_cents"], -150)
        self.assertEqual(result["company"]["pending_minor"], {"USD":1200})
        self.assertEqual(result["company"]["refund_bps"], 10000)
        self.assertIsNone(result["bank_balance_cents"])
        self.assertEqual(result["free_surplus_cents"], 0)
        self.assertIn("pending_not_cash", result["alerts"])
        self.assertEqual(self.cmd("flow")["cash_flow"], result["cash_flow"])

    def test_real_actor_only_and_unchanged_policy_is_idempotent(self):
        live = Memory("live", "unused")
        for cmd in ("limit studio 60 CONFIRMO", "reserve 100 CONFIRMO"):
            for actor in ("simulation", "director:rules", "telegram:abc"):
                with self.assertRaises(Refused):
                    finance.command(live, cmd, actor)
        for cmd in ("limit other 10 CONFIRMO","limit studio -1 CONFIRMO","reserve 10001 CONFIRMO",
                    "reserve 500", "limit studio 500", "limit bogus 1 CONFIRMO"):
            with self.assertRaises(Refused):
                self.cmd(cmd)
        self.cmd("limit studio 500 CONFIRMO")
        self.cmd("limit studio 500 CONFIRMO")
        self.assertEqual(self.cmd("limits")["budget"]["revision"], 1)
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd("reserve 200 CONFIRMO")

    def test_reserved_claim_cannot_be_released_by_expiry_or_profit(self):
        self.cmd("reserve 1200 CONFIRMO")
        self.cmd("limit studio 500 CONFIRMO")
        row = self.db.propose("claude", {"dossier_id":self.key}, 500)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.db.claim(row["id"], {"claude"})
        with self.db.transaction() as q:
            q("update approvals set expires_at='2001-01-01' where id=?", row["id"])
        self.settle()
        cash = self.cmd("report")
        self.assertEqual(cash["company"]["ai_held_cents"], 500)
        self.assertEqual(cash["company"]["ai_cents"], 0)
        self.assertEqual(cash["budget"]["available_cents"], 8300)
        self.assertEqual(cash["free_surplus_cents"], 0)
        self.assertIn("studio.exhausted", cash["alerts"])
        for cmd in ("reserve 9501 CONFIRMO", "limit studio 499 CONFIRMO"):
            with self.assertRaises(Refused):
                self.cmd(cmd)
        self.db.finish(row["id"], 350, "model", actor="simulation")
        data = self.cmd("report")
        self.assertEqual(data["company"]["ai_cents"], 350)
        self.assertEqual(data["company"]["expenses_cents"], 350)
        self.assertEqual(data["company"]["ai_held_cents"], 0)
        self.assertEqual(data["departments"]["studio"]["headroom_cents"], 150)
        self.assertEqual(data["budget"]["available_cents"], 8450)
        self.assertEqual(tasks.report(self.db)["available_cents"], 8450)

    def test_assignment_after_approval_cannot_bypass_limits(self):
        self.cmd("limit studio 100 CONFIRMO")
        row = self.db.propose("expense", {}, 200)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        with self.assertRaises(Refused):
            tasks.add(self.db, "assign", "studio", "Expense", 1, "Invoice", approval=row["id"])
        self.assertEqual(tasks.report(self.db)["active"], [])
        row = self.cmd("propose - studio other 150 0 | Supplies")
        with self.assertRaises(Refused):
            tasks.add(self.db, "move", "marketing", "Expense", 1, "Invoice", approval=row["id"])
        with self.assertRaises(Refused):
            self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertEqual(self.db.get(row["id"])["status"], "pending")

    def test_invoice_and_payout_proofs_cannot_cross(self):
        self.db.hosting_cost(50, "server", "simulation")
        self.f.stage()
        with self.assertRaises(Refused):
            self.cmd("settle s1 1200 100 0 1100 statement server CONFIRMO")
        self.cmd("settle s1 1200 100 0 1100 statement payout CONFIRMO")
        with self.assertRaises(Refused):
            self.db.hosting_cost(50, "statement", "simulation")
        self.assertEqual(self.cmd("report")["company"]["profit_cents"], 1050)

    def test_reject_ledger_proof_mode_and_split_corruption(self):
        self.settle()
        with self.db.transaction() as q:
            row = q("select id,detail from events where name='finance_settled'").fetchone()
        for change in (dict(mode="live"), dict(fees=30), dict(fees=0,other=0,net=1200), dict(statement="unknown")):
            with self.db.transaction() as q:
                q("update events set detail=? where id=?", canonical(dict(json.loads(row["detail"]), **change)), row["id"])
            with self.assertRaises(Refused):
                self.cmd("report")
        with self.db.transaction() as q:
            q("update events set detail=? where id=?", row["detail"], row["id"])
            q("update ledger set cents=100")
        with self.assertRaises(Refused):
            self.cmd("report")

    def test_reinvestment_limited_by_cash_protection_and_team(self):
        c = test_campaigns.CampaignTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.approved()
        f = c.fixture
        cmd = lambda x: finance.command(c.m, x)
        cmd(f"sample {f.key} 1 studio p1 sold EUR 1200")
        cmd("settle sold 1200 100 0 1100 stmt bank CONFIRMO")
        self.assertTrue(f.audit()["approved"])
        cmd("reserve 400 CONFIRMO")
        self.assertEqual(cmd("reinvest "+f.key)["ceiling_cents"], 700)
        cmd("limit studio 200 CONFIRMO")
        before = c.m.events()
        proposed = cmd("reinvest "+f.key)
        self.assertEqual(proposed["ceiling_cents"], 200)
        self.assertFalse(proposed["committed"] or proposed["authorized"])
        self.assertEqual(c.m.events(), before)
        with c.m.transaction() as q:
            c.m.audit(q, "store_sales_sync", state="complete", through="2026-01-01")
        self.assertEqual(cmd("reconcile")["platform"]["discrepancies"], {"missing_on_platform":1})
        self.assertEqual(cmd("reinvest "+f.key)["ceiling_cents"], 0)

    def test_channel_costs_match_once_and_reverse_on_refund(self):
        c = test_campaigns.CampaignTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.start()
        cmd = lambda x: finance.command(c.m, x)
        row = cmd(f"propose {c.fixture.key} marketing other 200 0 linkedin | Isolated test")
        c.m.decide(row["id"], row["digest"], True, "simulation")
        c.m.claim(row["id"], {"expense"})
        cmd(f"cost {row['id']} 200 bill CONFIRMO")
        self.assertIn("channels.linkedin.cost_without_payout", cmd("alerts")["alerts"])
        c.cmd(f"metrics {c.key} {c.day} 3 - - 1 0 ref-count01 CONFIRMO")
        cmd(f"sample {c.fixture.key} 1 studio store order1 USD 1000")
        cmd("settle order1 900 50 0 850 transfer bank1 USD 1000 CONFIRMO")
        self.assertEqual(cmd("channel unattributed")["payouts"], 1)
        c.cmd(f"match {c.key} order1 ref-matched CONFIRMO")
        self.assertEqual(cmd("channel linkedin")["profit_cents"], 650)
        self.assertEqual(cmd("channel linkedin")["roi_bps"], 32500)
        self.assertEqual(cmd("line digital")["profit_cents"], 650)
        cmd("refund order1 850 debit1 CONFIRMO")
        self.assertEqual(cmd("channel linkedin")["profit_cents"], -200)
        self.assertIn("channels.linkedin.negative_cash", cmd("alerts")["alerts"])

    def test_lines_and_unattributed_totals_no_stock_profit(self):
        import test_gaming
        from bodive import gaming
        g, check, _ = test_gaming.scenario(self.db)
        gaming.command(self.db, check)
        research.command(self.db, f"brief {self.key} resale low 1000 200 300 "
                         "| Example | Buyers | Market | Demand | Offer")
        self.f.purchase("inventory", 100, "lot", 2)
        self.db.hosting_cost(50, "server", "simulation")
        self.cmd(f"sample {g} - gaming store sale EUR 1000")
        self.cmd("settle sale 1000 100 0 900 stmt paid CONFIRMO")
        data = self.cmd("report")
        self.assertEqual(data["lines"]["gaming"]["profit_cents"], 900)
        self.assertEqual(data["lines"]["resale"]["inventory_cents"], 100)
        self.assertEqual(data["lines"]["shared"]["infrastructure_cents"], 50)
        self.assertEqual(data["company"]["profit_cents"], 750)
        for group in ("channels","lines","products","departments"):
            self.assertEqual(sum(r["profit_cents"] for r in data[group].values()), 750)

    def test_alert_dedup_and_recovery(self):
        company.command(self.db, "alerts on")
        self.cmd("limit studio 500 CONFIRMO")
        row = self.cmd("propose - studio other 400 0 | test")
        self.db.decide(row["id"], row["digest"], True, "simulation")
        def notice():
            budget = self.cmd("limits")["budget"]
            with self.db.transaction() as q:
                return company_reports.notice(q, [], [], budget)
        self.assertIn("studio.near_limit", notice())
        self.assertIsNone(notice())
        self.db.claim(row["id"], {"expense"})
        self.assertIn("reconcile_claims", notice())
        self.db.finish(row["id"], 0, "unused")
        self.assertIsNone(notice())
        self.cmd("reserve 8500 CONFIRMO")
        self.assertIn("company.near_limit", notice())
