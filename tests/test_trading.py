"""Simulated resale only. All evidence belongs to reserved example domains."""
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bodive import cli, director, finance, research, review, review_policy, supervisor, tasks, trading
from bodive.memory import Memory, now, Refused


def fixture(db, model="resale", cost=600, price=1200, intent="c.example/request",
            product="Transferable drawing resource"):
    key = director.plan(db, product, price, cost, 50)
    research.command(db, f"brief {key} {model} low {price} {cost} 50 "
                     "| Export files | Designers | Licensed portal | Demand check | Editable sample")
    date = now().date()-timedelta(days=1)
    for kind, link, terms in [
        ("supplier", "seller.example/team", ""), ("rights", "seller.example/terms", ""),
        ("offer", "seller.example/item", f"EUR {cost} covers"),
        ("offer", "peer.example/file", f"EUR {price+100} lacks"),
        ("offer", "second.example/file", f"EUR {price+300} lacks"),
        ("need", "a.example/job", ""), ("need", "b.example/job", ""),
        ("intent", intent, "")]:
        research.command(db, f"source {key} {kind} {date} https://{link} {terms} | Synthetic {kind}")
    return key, (f"assess {key} resource https://seller.example/team https://seller.example/terms "
                 "https://seller.example/item 1000 30 0 low medium explicit 4 20 ref-sample01 "
                 "| One transfer in EU on licensed portal")


def audit(db, task, actor="simulation", notes=True):
    job = tasks.claim(db, "review")
    if notes:
        for kind in sorted(review_policy.ATTESTATIONS | review_policy.DOMAIN["trading"]):
            review.record(db, task, kind, "ref-fixture-"+kind, "Isolated fixture "+kind, actor=actor)
    return review.run(db, task, job["claim_id"] if job else None, actor=actor)


class TradingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"trading.db")
        self.key, self.instruction = fixture(self.db)

    def cmd(self, text):
        return trading.command(self.db, text)

    def ready(self):
        self.item = self.cmd(self.instruction)
        self.id = self.item["id"]
        self.assertTrue(audit(self.db, self.item["review_task"])["approved"])
        self.job = director.command(self.db, "trading "+self.id)
        self.turn = tasks.claim(self.db, "trading")["claim_id"]
        self.entry = f"enter {self.id} {self.turn}"

    def test_scoped_research_finance_pricing(self):
        sources = self.cmd("sources "+self.key)
        self.assertFalse(sources["candidates"][0]["verified"])
        row = self.cmd(self.instruction)
        self.assertEqual(row, self.cmd(self.instruction))
        self.assertEqual(len(row["comparables"]), 2)
        self.assertEqual(row["comparison"]["below_low_cents"], 100)
        self.assertEqual(row["liquidity"]["sell_through_bps"], 2000)
        self.assertEqual(row["finance"]["fee_cents"], 150)
        self.assertEqual(row["finance"]["net_cents"], 400)
        self.assertEqual(row["finance"]["margin_bps"], 3333)
        self.assertEqual(row["stress_minus_20_cents"], 184)
        self.assertFalse(row["booked"])
        self.assertEqual(len(self.cmd("list")), 1)
        with self.assertRaises(Refused):
            director.command(self.db, "trading "+row["id"])
        result = audit(self.db, row["review_task"], notes=False)
        self.assertFalse(result["approved"])
        self.assertIn("transfer", result["missing_domain_checks"])
        self.assertEqual(result["trading"]["quote"], row["id"])

    def test_bad_evidence_and_unpriced_markets(self):
        for other in ("https://missing.example/item", "https://bad.example/private?token=fake"):
            with self.assertRaises(Refused):
                self.cmd(self.instruction.replace("https://seller.example/item", other))
        _, digital = fixture(self.db, "digital")
        with self.assertRaises(Refused):
            self.cmd(digital)
        for src, dst in (("4 20", "21 20"), ("1000 30", "10001 30"), ("resource https", "coin https")):
            with self.assertRaises(Refused):
                self.cmd(self.instruction.replace(src, dst))
        research.command(self.db, f"source {self.key} rights {now().date()} https://peer.example/rights | Wrong site")
        with self.assertRaises(Refused):
            self.cmd(self.instruction.replace("seller.example/terms", "peer.example/rights"))

    def test_vendor_cannot_supply_purchase_intent(self):
        _, instruction = fixture(self.db, intent="seller.example/claims")
        row = self.cmd(instruction)
        self.assertIn("demand", row["blocks"])
        self.assertFalse(audit(self.db, row["review_task"])["approved"])

    def test_vetoes_even_with_positive_notes(self):
        cases = [("explicit", "unknown", "rights"), ("explicit", "denied", "rights"),
                 ("low medium", "high low", "risk"), ("low medium", "low unknown", "risk"),
                 ("4 20", "- -", "demand"), ("4 20", "0 30", "demand"),
                 ("1000 30 0", "1000 30 800", "profit")]
        for src, dst, reason in cases:
            _, initial = fixture(self.db)
            row = self.cmd(initial.replace(src, dst))
            self.assertIn(reason, row["blocks"])
            verdict = audit(self.db, row["review_task"])
            self.assertFalse(verdict["approved"])
            self.assertIn(reason, verdict["blocks"])
            with self.assertRaises(Refused):
                trading.propose(self.db,row["id"])

    def test_change_in_fees_invalidates_prior_verdict_and_turn(self):
        self.ready()
        revised = self.cmd(self.instruction.replace("1000 30","1010 30"))
        self.assertNotEqual(revised["id"], self.id)
        self.assertIsNone(self.cmd("show "+self.id)["current_approval"])
        with self.assertRaises(Refused):
            self.cmd(self.entry)
        new = review.run(self.db, revised["review_task"])
        self.assertFalse(new["approved"])
        self.assertIn("transfer", new["missing_domain_checks"])

    def test_entry_sale_history_no_real_cash_or_credentials(self):
        self.ready()
        before = finance.report(self.db)
        self.assertEqual(self.job["authorized_cents"], 0)
        with self.assertRaises(Refused):
            tasks.update(self.db, self.job["id"], self.turn, "done", self.id)
        with self.assertRaises(Refused):
            self.cmd(f"enter {self.id} badturn")
        self.assertFalse(self.cmd("inventory")["inventory"])
        self.cmd(self.entry)
        with self.assertRaises(Refused):
            self.cmd(self.entry)
        self.db = Memory("simulation",self.db.location)
        self.assertEqual(self.cmd("inventory")["inventory"][0]["quantity"], 1)
        result = self.cmd("sell "+self.id+" 1100 9")
        self.assertEqual(result["net_cents"], 310)
        self.assertEqual(result["variance_cents"], -90)
        self.assertEqual(self.cmd("results")["mean_days_to_sell"], 9)
        self.assertFalse(self.cmd("inventory")["inventory"])
        with self.assertRaises(Refused):
            self.cmd("sell "+self.id+" 1100 10")
        after = finance.report(self.db)
        for key in ("inventory", "company","budget","pending_sales"):
            self.assertEqual(before[key], after[key])
        with self.db.transaction() as q:
            self.assertEqual(q("select count(*) as n from approvals").fetchone()["n"], 0)
            self.assertEqual(q("select count(*) as n from ledger").fetchone()["n"], 0)

    def test_price_watch_blocks_stale_entry(self):
        self.ready()
        research.command(self.db, f"source {self.key} offer {now().date()} https://seller.example/item EUR 700 covers | Updated")
        self.assertEqual(self.cmd("prices "+self.key)[-1]["change_cents"],100)
        with self.assertRaises(Refused):
            self.cmd(self.entry)
        self.assertIn("stale", self.cmd("list")[0]["blocks"])
        revised = self.cmd(self.instruction)
        self.assertEqual(revised["finance"]["net_cents"],300)
        self.assertIsNone(self.cmd("show "+revised["id"])["current_approval"])

    def test_open_lot_and_cumulative_limit_after_sale(self):
        self.ready()
        self.cmd(self.entry)
        _, instruction = fixture(self.db, cost=9301, price=14000)  # Keep the capacity test viable at −20%.
        second = self.cmd(instruction)
        self.assertTrue(audit(self.db, second["review_task"])["approved"])
        with self.assertRaisesRegex(Refused, "abierto"):
            trading.propose(self.db, second["id"])
        self.cmd("sell "+self.id+" 1100 9")
        with self.assertRaisesRegex(Refused, "acumulado"):
            trading.propose(self.db, second["id"])
        self.assertEqual(self.cmd("results")["used_cents"], 650)

    def test_loss_exit_still_available_after_rights_revoke(self):
        self.ready()
        self.cmd(self.entry)
        research.command(self.db, f"source {self.key} denied {now().date()} https://seller.example/stop | Transfer revoked")
        with self.assertRaises(Refused):
            self.cmd("sell "+self.id+" 900 10")
        self.cmd("writeoff "+self.id+" 30")
        totals = self.cmd("results")
        self.assertEqual(totals["net_cents"],-650)
        self.assertEqual(totals["sales"],0)
        self.assertEqual(totals["writeoffs"],1)
        self.assertIsNone(totals["mean_days_to_sell"])

    def test_no_order_routes_and_emergency_stop(self):
        self.ready()
        for verb in ("buy", "pay", "publish", "send"):
            with self.assertRaises(Refused):
                self.cmd(verb+" "+self.id)
        with patch("bodive.research.now", return_value=now()+timedelta(days=31)):
            with self.assertRaises(Refused):
                self.cmd(self.entry)
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd(self.entry)
        self.assertFalse(self.cmd("inventory")["inventory"])

    def test_fee_floor_rounding_and_ceiling(self):
        self.assertEqual(finance.trade_estimate(1001,500,0,1,1,0)["fee_cents"],2)
        self.assertEqual(finance.trade_estimate(1000,500,0,1000,50,175)["fee_cents"],175)
        self.assertFalse(finance.trade_estimate(20000,10000,1,100,0,0)["within_ceiling"])
        with self.assertRaises(Refused):
            finance.trade_estimate(True,100,0,0,0,0)

    def test_supervisor_private_and_cli(self):
        telegram = Mock(operator=33)
        message = {"chat": {"type": "private", "id": 33}, "from": {"id": 33, "is_bot": False},
                   "text": "/trading inventory"}
        supervisor.on_message(self.db,telegram,dict(message,forward_origin={}))
        telegram.send.assert_not_called()
        supervisor.on_message(self.db,telegram,message)
        self.assertIn("SIMULACIÓN",telegram.send.call_args.args[0])
        telegram.http.request.assert_not_called()
        args = cli.parser().parse_args(["trading","results"])
        self.assertEqual(cli.execute(args,self.db,None)["used_cents"],0)
        with patch.object(self.db, "mode", "live"):
            with self.assertRaises(Refused):
                cli.execute(args,self.db,None)
            with self.assertRaises(Refused):
                self.cmd("results")
