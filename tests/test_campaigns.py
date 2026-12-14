from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import unittest
from unittest.mock import Mock, patch

import test_review
from bodive import campaigns, cli, finance, marketing, organic, shop, supervisor
from bodive.store import metadata
from bodive.memory import Memory, now, Refused


class CampaignTests(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = test_review.ReviewTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.m = fixture.db
        self.day = now().date().isoformat()
        self.dest = "https://example.gumroad.com/l/demo"

    def cmd(self, instruction):
        return campaigns.command(self.m, instruction)

    def approved(self):
        f = self.fixture
        f.strong()
        f.build()
        f.attest()
        self.assertTrue(f.audit()["approved"])
        self.plan = "plan " + f.task + " linkedin example"

    def prepare(self):
        self.approved()
        self.key = self.cmd(self.plan)["id"]
        self.row = self.cmd("show " + self.key)
        product = dict(id="store", published=True, name="Test", price=dict(minor=1000, currency="USD"),
                       destination=self.dest, files=dict(count=1, fingerprint="a"*64))
        with self.m.transaction() as q:
            self.m.audit(q, "store_watch_outcome", status="correcto")
            self.m.audit(q, "store_watch_snapshot", snapshot=dict(rows=[product], limited=False))
        self.link = self.cmd(f"link {self.key} {self.dest}")["proposed"]
        self.request = f"request {self.key} store {self.link} ref-source01 CONFIRMO"
        self.check(self.row["sha256"])

    def check(self, digest):
        shop.dashboard(self.m, "file", "store", digest + " 500 CONFIRMO")

    def approve(self):
        self.approval = self.cmd(self.request)["approval"]
        row = self.m.get(self.approval)
        self.m.decide(self.approval, row["digest"], True, "simulation")

    def start(self):
        self.prepare()
        self.approve()
        self.assertFalse(self.cmd("handoff " + self.key)["published"])
        self.cmd(f"posted {self.key} ref-post001 CONFIRMO")

    def test_denied_unapproved_and_stale_review(self):
        self.assertIsNone(self.cmd("pilot")["product"])
        self.assertEqual(self.cmd("eligible"), [])
        self.fixture.build()
        plan = "plan " + self.fixture.task + " linkedin question"
        with self.assertRaises(Refused):
            self.cmd(plan)
        self.assertFalse(self.fixture.audit()["approved"])
        with self.assertRaises(Refused):
            self.cmd(plan)
        self.assertEqual(self.cmd("list"), [])
        with patch.object(self.m, "mode", "live"):
            with self.assertRaises(Refused):
                marketing.campaign(Mock(mode="live"), self.fixture.key, "es", self.day)
            with self.assertRaises(Refused):
                self.cmd(plan)

    def test_exact_research_and_concurrent_dedup(self):
        self.approved()
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(self.cmd, [self.plan]*2)
        self.assertEqual(one, two)
        self.assertEqual(len(self.cmd("list")), 1)
        self.m = Memory("simulation", self.m.location)
        row = self.cmd("show " + one["id"])
        self.assertEqual(row["audience"], "Freelancers")
        self.assertIn("$36/hour", row["copy"])
        self.assertIn("Excel", row["seo"]["title"])
        self.assertEqual(row["cost_cents"], 0)
        self.assertIsNone(row["metrics"])
        with self.assertRaises(Refused):
            self.cmd(self.plan.replace("linkedin", "website"))
        with self.assertRaises(Refused):
            self.cmd(self.plan.replace("linkedin", "bulk"))

    def test_verified_destination_and_approval_scope(self):
        self.prepare()
        self.assertIn("utm_campaign=bd_"+self.key, self.link)
        for url in (self.dest+"?abc=1", "https://user@example.gumroad.com/l/foo", "https://other.invalid/l/foo"):
            with self.assertRaises(Refused):
                self.cmd(f"link {self.key} {url}")
        for wrong in ("wrong", "linkedin", "example.gumroad"):
            with self.assertRaises(Refused):
                self.cmd(self.request.replace(wrong, "another") if wrong != "wrong" else self.request+" now")
        self.check("1"*64)
        with self.assertRaises(Refused):
            self.cmd(self.request)
        self.check(self.row["sha256"])
        self.approve()
        with self.assertRaises(Refused):
            self.m.claim(self.approval, {"publish"})
        with self.assertRaises(Refused):
            self.cmd(self.request)
        self.fixture.source("denied", 8)
        self.assertTrue(self.cmd("show "+self.key)["blocked"])
        with self.assertRaises(Refused):
            self.cmd("handoff " + self.key)
        self.cmd("close "+self.key)
        self.assertEqual(self.m.get(self.approval)["status"], "cancelled")

    def test_one_handoff_no_sending_stop_and_expiry(self):
        self.prepare()
        self.approve()
        with patch("bodive.campaigns.now", return_value=now()+timedelta(days=2)):
            with self.assertRaises(Refused):
                self.cmd("handoff "+self.key)
        self.assertIn(self.link, self.cmd("handoff "+self.key)["text"])
        with self.assertRaises(Refused):
            self.cmd("handoff "+self.key)
        with self.assertRaises(Refused):
            self.m.finish(self.approval, 0, "https://example.invalid")
        self.m.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd(f"posted {self.key} ref-placed1 CONFIRMO")
        self.assertEqual(self.m.report()["committed_cents"], 0)

    def test_cumulative_no_duplicate_and_no_assumed_views(self):
        self.start()
        partial = f"metrics {self.key} {self.day} 2 - - 0 0 ref-sample01 CONFIRMO"
        self.assertEqual(self.cmd(partial), self.cmd(partial))
        with self.m.transaction() as q:
            self.assertEqual(len(finance._events(q, "marketing_measurement")), 1)
        self.assertIsNone(self.cmd(partial)["metrics"]["views"])
        for bad in ("1 - - 0 0", "3 2 0 2 0", "3 2 - 1 2", "3 2 - -1 0"):
            with self.assertRaises(Refused):
                self.cmd(f"metrics {self.key} {self.day} {bad} ref-sample02 CONFIRMO")
        with self.assertRaises(Refused):
            self.cmd(partial.replace("2 -", "4 -"))
        later = now()+timedelta(days=14)
        with patch("bodive.campaigns.now", return_value=later):
            row = self.cmd(f"metrics {self.key} {later.date()} 100 - 0 0 0 ref-sample03 CONFIRMO")
        self.assertEqual(row["action"], "retire")
        self.assertIn("ficha", row["advice"])
        self.assertEqual(self.cmd("compare "+self.fixture.task)["campaigns"][0]["metrics"]["clicks"], 100)
        self.assertEqual(self.m.report()["income_cents"], 0)

    def test_finance_exact_match_and_refunds_without_double_booking(self):
        self.start()
        self.cmd(f"metrics {self.key} {self.day} 3 - - 1 0 ref-count01 CONFIRMO")
        match = f"match {self.key} order1 ref-matched CONFIRMO"
        with self.assertRaises(Refused):
            self.cmd(match)
        finance.command(self.m, f"sample {self.fixture.key} 1 studio store order1 USD 1000")
        with self.assertRaises(Refused):
            self.cmd(match)
        finance.command(self.m, "settle order1 900 50 0 850 transfer bank1 USD 1000 CONFIRMO")
        before = self.m.report()["income_cents"]
        matched = self.cmd(match)
        self.assertEqual(matched["matched_retained"], 1)
        self.assertEqual(matched["version_cash"]["net_receipts_cents"], 850)
        self.assertEqual(self.m.report()["income_cents"], before)
        with self.assertRaises(Refused):
            self.cmd(match)
        finance.command(self.m, "refund order1 850 debit1 CONFIRMO")
        result = self.cmd("compare " + self.fixture.task)["campaigns"][0]
        self.assertEqual(result["action"], "pause")
        self.assertEqual(result["matched_retained"], 0)
        self.assertFalse(result["booked"])

    def test_shared_target_requires_attribution_and_reverse_on_refund(self):
        from bodive import company
        self.start()
        self.cmd(f"metrics {self.key} {self.day} 3 - - 1 0 ref-count01 CONFIRMO")
        finance.command(self.m, f"sample {self.fixture.key} 1 studio store order1 USD 1000")
        finance.command(self.m, "settle order1 900 50 0 850 transfer bank1 USD 1000 CONFIRMO")
        self.assertFalse(company.command(self.m, "team")["target_met"])
        self.cmd(f"match {self.key} order1 ref-matched CONFIRMO")
        self.assertTrue(company.command(self.m, "team")["target_met"])
        finance.command(self.m, "refund order1 850 debit1 CONFIRMO")
        self.assertFalse(company.command(self.m, "team")["target_met"])

    def test_intelligence_uses_latest_channel_measurement(self):
        from bodive import research
        self.start()
        self.cmd(f"metrics {self.key} {self.day} 20 18 2 1 0 ref-count01 CONFIRMO")
        self.cmd(f"metrics {self.key} {self.day} 25 22 4 2 0 ref-count02 CONFIRMO")
        data = research.command(self.m, "intel "+self.fixture.key)
        self.assertEqual(len(data["behavior"]), 1)
        item = data["behavior"][0]
        self.assertEqual((item["funnel"]["clicks"], item["funnel"]["orders"]), (25, 2))
        self.assertEqual((item["matched_retained"], data["finance"]["payouts"]), (0, 0))

    def test_cancelled_project_cannot_consume_existing_approval(self):
        from bodive import company
        self.prepare()
        self.approve()
        company.command(self.m, "cancel "+self.fixture.key+" 0 CONFIRMO")
        with self.assertRaises(Refused):
            self.cmd("handoff "+self.key)
        self.assertEqual(self.m.get(self.approval)["status"], "approved")
        company.command(self.m, "reopen "+self.fixture.key+" 1 CONFIRMO")
        self.assertFalse(self.cmd("handoff "+self.key)["published"])

    def test_strategy_monthly_goal_needs_attribution_and_reverses(self):
        from bodive import company
        self.start()
        self.cmd(f"metrics {self.key} {self.day} 3 - - 1 0 ref-count01 CONFIRMO")
        finance.command(self.m, f"sample {self.fixture.key} 1 studio store order1 USD 1000")
        finance.command(self.m, "settle order1 900 50 0 850 transfer bank1 USD 1000 CONFIRMO")
        self.assertIn("meta pendiente", company.command(self.m, "board"))
        self.cmd(f"match {self.key} order1 ref-matched CONFIRMO")
        self.assertIn("meta cumplida", company.command(self.m, "board"))
        finance.command(self.m, "refund order1 850 debit1 CONFIRMO")
        self.assertIn("meta pendiente", company.command(self.m, "board"))

    def test_channel_comparisons_require_single_variable_and_evidence(self):
        left = dict(id="a", channel="linkedin", strategy="example", audience="Teachers", listing="one",
                    mature=True, metrics=organic.measure(100, None, None, 2, 1), action="goal_met")
        right = dict(left, id="b", strategy="question", metrics=organic.measure(100, None, None, 0, 0))
        pair = organic.compare([left, right])["comparisons"][0]
        self.assertEqual(pair["difference_pp"], 1)
        for bad in (dict(right, channel="website"), dict(right, mature=False), dict(right, listing="two"),
                    dict(right, action="reconcile"), dict(right, metrics=organic.measure(1,None,None,0,0))):
            self.assertFalse(organic.compare([left, bad])["comparisons"])
        self.assertIsNone(organic.measure(0, None, None, 0, 0)["conversion"])

    def test_history_used_for_channel_discovery_only(self):
        self.approved()
        with self.m.transaction() as q:
            self.m.audit(q, "shop_dashboard", kind="utm_history", channel="linkedin", clicks=8)
        options = self.cmd("channels " + self.fixture.task)
        self.assertTrue(options[0]["historical_click_signal"])
        self.assertEqual(options[0]["successful_tests"], 0)
        self.assertEqual(self.cmd("compare " + self.fixture.task)["campaigns"], [])

    def test_no_handoff_after_file_or_listing_change(self):
        self.prepare()
        self.approve()
        self.check("f"*64)
        with self.assertRaises(Refused):
            self.cmd("handoff "+self.key)
        self.assertEqual(self.m.get(self.approval)["status"], "approved")

    def test_no_handoff_before_approval_or_double_placement(self):
        self.prepare()
        approval = self.cmd(self.request)["approval"]
        with self.assertRaises(Refused):
            self.cmd("handoff "+self.key)
        row = self.m.get(approval)
        self.m.decide(approval, row["digest"], True, "simulation")
        with ThreadPoolExecutor(2) as pool:
            def claim(_):
                try:
                    self.cmd("handoff "+self.key)
                    return 1
                except Refused:
                    return 0
            self.assertEqual(sum(pool.map(claim, range(2))), 1)

    def test_public_destination_allowlist_and_draft_recovery(self):
        self.assertEqual(metadata({"short_url": self.dest})["destination"], self.dest)
        for link in (self.dest+"?token=abc", "https://example.invalid/l/demo", "https://gumroad.com/l/id"):
            self.assertNotIn("destination", metadata({"short_url": link}))
        self.prepare()
        self.approve()
        self.cmd("close "+self.key)
        second = self.cmd(self.plan)
        self.assertEqual(second["state"], "draft")
        self.assertNotIn("approval", self.cmd("show "+second["id"]))

    def test_mature_attributed_signal_and_retirement(self):
        counts = organic.measure(110, None, 4, 1, 0)
        self.assertEqual(organic.diagnosis(counts, False, 1)[0], "observe")
        self.assertEqual(organic.diagnosis(counts, True, 0)[0], "reconcile")
        self.assertEqual(organic.diagnosis(counts, True, 1)[0], "goal_met")
        self.assertEqual(organic.diagnosis(organic.measure(3, None, None, 0, 0), True, 0)[0], "retire")
        self.assertEqual(organic.diagnosis(organic.measure(3, None, None, 1, 1), True, 0)[0], "pause")
        stopped = [{"channel":"linkedin", "action":"retire"}]*2
        opts = organic.channels({"hypotheses":{"channels":"LinkedIn"}}, stopped, [])
        self.assertEqual(opts[-1]["priority"], 0)

    def test_private_control_without_external_http(self):
        bot = Mock(operator=33)
        message = {"chat": {"type": "private", "id": 33}, "from": {"id": 33, "is_bot": False},
                   "text": "/marketing eligible"}
        supervisor.on_message(self.m, bot, dict(message, forward_origin={}))
        bot.send.assert_not_called()
        supervisor.on_message(self.m, bot, message)
        bot.send.assert_called_once_with("[]")
        bot.http.request.assert_not_called()
        self.assertEqual(cli.execute(cli.parser().parse_args(["marketing","pilot"]),self.m,None)["cost_cents"],0)
