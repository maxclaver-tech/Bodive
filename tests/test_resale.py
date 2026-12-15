"""One-unit offline scenarios. All vendor records are synthetic."""
from concurrent.futures import ThreadPoolExecutor
import unittest

import test_trading
from bodive import company, finance, resale, tasks, trading
from bodive.memory import Memory, Refused


class AdvancedResaleTests(unittest.TestCase):
    def setUp(self):
        f = self.f = test_trading.TradingTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.cmd = f.cmd
        self.db = f.db

    def approved(self, instruction):
        row = self.cmd(instruction)
        self.assertTrue(test_trading.audit(self.db, row["review_task"])["approved"])
        return row["id"]

    def test_domain_benchmark_no_simulated_position(self):
        self.assertEqual(len(self.cmd("categories")), 7)
        for key in self.cmd("categories"):
            self.assertFalse(self.cmd("guide "+key)["verified_supplier"])
        data = self.cmd("benchmark")
        self.assertEqual([r["net_cents"] for r in data["rows"]], [851,-578,1701,272])
        self.assertTrue(data["blocked"])
        self.assertIsNone(data["demand"])
        self.assertEqual(self.cmd("list"), [])
        self.assertEqual(self.cmd("portfolio")["remaining_cents"], 10000)

    def test_asking_prices_and_turnover_are_hypothetical(self):
        key = self.cmd(self.f.instruction)["id"]
        view = self.cmd("analyze "+key)
        self.assertFalse(view["simulation_eligible"])
        self.assertFalse(view["executable_arbitrage"])
        self.assertEqual(view["estimated_days"], 150)
        self.assertEqual(view["break_even_cents"], 756)
        self.assertEqual(view["markets"][0]["spread_cents"], 700)
        self.assertEqual(view["markets"][0]["hypothetical_net_cents"], 490)
        unknown = self.cmd(self.f.instruction.replace("4 20", "- -"))
        self.assertIsNone(self.cmd("analyze "+unknown["id"])["estimated_days"])
        self.assertIsNone(self.cmd("show "+key)["current_approval"])

    def test_restricted_channels_and_peer_intent_veto(self):
        with self.assertRaises(Refused):
            self.cmd(self.f.instruction.replace("licensed portal", "Steam account"))
        for scope in ("Gumroad", "Adobe educational"):
            _, instruction = test_trading.fixture(self.db)
            row = self.cmd(instruction.replace("licensed portal",scope))
            self.assertIn("risk", row["blocks"])
            self.assertFalse(test_trading.audit(self.db,row["review_task"])["approved"])
            with self.assertRaises(Refused):
                trading.propose(self.db,row["id"])
        for url in ("peer.example/review", "news.seller.example/test"):
            _, instruction = test_trading.fixture(self.db,intent=url, product="Domain test "+url.split(".")[0])
            self.assertIn("demand",self.cmd(instruction)["blocks"])

    def test_reservations_compete_without_real_money(self):
        ids = []
        for label in ("One","Two"):
            _, instruction = test_trading.fixture(self.db, cost=5200, price=10000, product=label)
            ids.append(self.approved(instruction))

        def propose(key):
            try:
                return trading.propose(self.db,key)["id"]
            except Refused:
                return None

        with ThreadPoolExecutor(2) as pool:
            jobs = list(filter(bool,pool.map(propose,ids)))
        self.assertEqual(len(jobs),1)
        self.assertEqual(self.cmd("portfolio")["reserved_cents"],5250)
        self.assertEqual(self.cmd("portfolio")["remaining_cents"],4750)
        tasks.manage(self.db,jobs[0],"cancel")
        self.assertEqual(self.cmd("portfolio")["committed_cents"],0)
        self.assertEqual(finance.report(self.db)["company"]["profit_cents"],0)

    def test_trace_learning_after_writeoff_and_reload(self):
        f = self.f
        f.ready()
        self.assertEqual(self.cmd("portfolio")["reserved_cents"],650)
        self.cmd(f.entry)
        summary = self.cmd("portfolio")
        self.assertEqual((summary["open_cents"],summary["reserved_cents"]),(650,0))
        self.cmd("writeoff "+f.id+" 40")
        f.db = Memory("simulation",self.db.location)
        trace = self.cmd("trace "+f.id)
        self.assertEqual(trace["lot"]["quote_digest"],trace["quote"]["digest"])
        self.assertEqual(trace["lot"]["status"],"written_off")
        result = self.cmd("portfolio")
        self.assertEqual(result["remaining_cents"],9350)
        self.assertEqual(result["history"]["supplier"]["seller.example"]["penalty"],2)
        self.assertEqual(result["history"]["category"]["resource"]["net_cents"],-650)
        self.assertEqual(self.db.report()["committed_cents"],0)

    def test_rank_only_reviewed_and_distinct_alternatives(self):
        first = self.approved(self.f.instruction)
        _, instruction = test_trading.fixture(self.db,product="Second resource")
        second = self.approved(instruction.replace("resource https","graphics https"))
        comparison = self.cmd(f"compare {first} {second}")
        self.assertIn(comparison["first"],[first,second])
        self.assertIsNone(comparison["diversify"])
        from bodive import research
        from bodive.memory import now
        other, extra = test_trading.fixture(self.db, product="Another supplier")
        for kind, path, cost in (("offer","item","EUR 600 covers"), ("supplier","team",""), ("rights","terms","")):
            research.command(self.db, f"source {other} {kind} {now().date()} https://third.example/{path} {cost} | Fixture")
        third = self.approved(extra.replace("resource https","education https").replace("seller.example","third.example"))
        pair = self.cmd(f"compare {first} {third}")
        self.assertEqual({pair["first"],pair["diversify"]},{first,third})
        company.command(self.db, "cancel "+self.f.key+" 0 CONFIRMO")
        self.assertEqual(self.cmd(f"compare {first} {second}")["first"],second)
        with self.assertRaises(Refused):
            self.cmd(f"compare {first} {first}")
        with self.assertRaises(Refused):
            trading.propose(self.db,first)
        with self.assertRaises(Refused):
            self.cmd("buy "+second)

    def test_break_even_matches_finance_minimum_and_rounding(self):
        for bps,flat,minimum in ((0,0,500),(1,3,100),(1500,25,30),(2500,0,0),(9970,0,0)):
            schedule = dict(bps=bps,flat=flat,minimum=minimum)
            target = resale.break_even(849,schedule)
            self.assertGreaterEqual(finance.trade_estimate(target,849,0,**schedule)["net_cents"],0)
            self.assertLess(finance.trade_estimate(target-1,849,0,**schedule)["net_cents"],0)
        self.assertIsNone(resale.break_even(849, dict(bps=10000,flat=0,minimum=0)))
