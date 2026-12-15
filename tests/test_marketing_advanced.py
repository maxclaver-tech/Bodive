"""Private simulated cohorts. No HTTP, real traffic, or production writes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import unittest
from unittest.mock import patch

import test_campaigns
from bodive import company, experiments, finance, organic, research, studio, tasks
from bodive.memory import Memory, now, Refused


class MarketingTests(unittest.TestCase):
    def setUp(self):
        f = self.f = test_campaigns.CampaignTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.cmd = f.cmd

    def mature(self, counts="100 - 8 0 0"):
        later = now()+timedelta(days=14)
        with patch("bodive.campaigns.now", return_value=later):
            return self.cmd(f"metrics {self.f.key} {later.date()} {counts} ref-mature01 CONFIRMO")

    def evidence(self, reason, ref):
        return self.cmd(f"evidence {self.f.key} {reason} ref-{ref} CONFIRMO")

    def settle(self):
        f = self.f
        finance.command(f.m, f"sample {f.fixture.key} 1 studio store order1 USD 1000")
        finance.command(f.m, "settle order1 900 50 0 850 transfer bank1 USD 1000 CONFIRMO")
        self.cmd(f"match {f.key} order1 ref-matched CONFIRMO")

    def test_brief_uses_independent_sites_and_excludes_commercial_and_stale(self):
        f = self.f
        key = f.fixture.key
        for site in ("reddit.com/r/Example/post", "one.example/two"):
            url = "https://"+site
            research.command(f.m, f"source {key} need {f.day} {url} | Client revisions")
            research.command(f.m, f"signal {key} segment {f.day} US consultant - {url} | Fixture")
        f.approved()
        brief = self.cmd("brief "+f.fixture.task)
        self.assertEqual(brief["buyer"]["audience"], "Freelancers")
        self.assertEqual(brief["leads"]["terms"][0], dict(term="client revisions", sites=2))
        self.assertEqual(brief["leads"]["segments"][0]["sites"], 2)
        self.assertEqual(brief["leads"]["communities"][0]["name"], "r/Example")
        self.assertIsNone(brief["leads"]["search_volume"])
        self.assertIsNone(brief["hypothetical_price"]["asking_range"])
        self.assertFalse(brief["launch"]["authorization"])
        self.assertIn("Excel", brief["listing_draft"]["title"])
        self.assertEqual(self.cmd("list"), [])
        f.fixture.source("denied", 8)
        with self.assertRaises(Refused):
            self.cmd("brief "+f.fixture.task)
        sample = dict(kind="need", note="Single mention", url="https://a.example/t",
                      observed=f.day, current=True, origin="a.example")
        mixed = [sample, dict(sample, url="https://a.example/new"),
                 dict(sample, origin="b.example", current=False), dict(sample, origin="c.example"),
                 dict(sample, kind="offer", origin="c.example")]
        self.assertEqual(experiments.discovery(dict(evidence=mixed, segments=[]))["terms"], [])

    def test_snapshot_price_only_same_currency_and_draft_has_no_data(self):
        f = self.f
        f.prepare()
        result = self.cmd("experiment "+f.key)
        self.assertIsNone(result["funnel"])
        self.assertIsNone(result["attributed"]["net_eur_cents"])
        self.assertEqual(self.cmd("history "+f.key)["total"], 1)
        with self.assertRaises(Refused):
            self.evidence("usability", "first01")
        f.approve()
        report = self.cmd("price "+f.key)
        self.assertEqual((report["currency"], report["minor"], report["position"]), ("USD", 1000, "above"))
        self.assertFalse(report["automatic_change"])
        self.assertEqual(f.m.get(f.approval)["status"], "approved")

    def test_feedback_and_loss_dispatch_one_private_investigation_after_restart(self):
        f = self.f
        f.start()
        self.assertFalse(self.evidence("compatibility", "proof01")["studio"])
        self.assertFalse(self.evidence("compatibility", "proof02")["studio"])
        self.mature()
        f.m = Memory("simulation", f.m.location)
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(self.cmd, ["experiment "+f.key]*2)
        self.assertEqual(one, two)
        self.assertEqual(one["mode"], "simulation")
        self.assertEqual(one["funnel"]["abandoned"], 8)
        self.assertEqual(one["funnel"]["before_checkout"], 92)
        self.assertEqual(one["funnel"]["retained_conversion"], 0)
        self.assertIn("Studio", one["lesson"])
        requests = [r for r in company.command(f.m, "inbox studio") if r["topic"] == "conversion"]
        self.assertEqual(len(requests), 1)
        self.assertEqual((requests[0]["sender"], requests[0]["authorized_cents"]), ("marketing", 0))
        job = tasks.claim(f.m, "studio")
        self.assertEqual(job["id"], one["studio"])
        with self.assertRaises(Refused):
            studio.prototype(f.m, job["id"], job["claim_id"])
        self.cmd("close "+f.key)
        with self.assertRaises(Refused):
            self.cmd(f.plan.replace("example", "question"))
        tasks.update(f.m, job["id"], job["claim_id"], "done", "Isolated triage, no defect reproduced")
        self.assertEqual(self.cmd("experiment "+f.key)["studio_state"], "completed")
        self.assertEqual(len(studio.catalog(f.m)), 1)
        self.assertEqual(f.m.report()["committed_cents"], 0)

    def test_abandonment_alone_or_price_reports_do_not_assign_fault(self):
        f = self.f
        f.start()
        self.mature()
        self.assertIsNone(self.cmd("experiment "+f.key)["studio"])
        for i in range(2):
            result = self.evidence("checkout", "reason0"+str(i))
            self.assertIsNone(result["studio"])
        self.assertIn("paso a pago", result["lesson"])
        self.assertEqual(result, self.evidence("checkout", "reason01"))
        for ref in ("REASON01", "post001", "mature01", "not@allowed"):
            with self.assertRaises(Refused):
                self.evidence("usability", ref)
        self.assertIsNone(self.evidence("usability", "reason02")["studio"])
        self.assertIsNone(self.evidence("missing_feature", "reason03")["studio"])
        self.cmd("close "+f.key)
        options = self.cmd("channels "+f.fixture.task)
        self.assertEqual(next(c for c in options if c["channel"] == "linkedin")["next_strategy"], "question")
        with self.assertRaises(Refused):
            self.cmd(f.plan)
        self.assertEqual(self.cmd(f.plan.replace("example","question"))["state"], "draft")

    def test_insufficient_or_immature_cut_and_unknown_starts(self):
        f = self.f
        f.start()
        self.cmd(f"metrics {f.key} {f.day} 99 - - 0 0 ref-short01 CONFIRMO")
        self.evidence("usability", "proof01")
        self.evidence("usability", "proof02")
        self.mature("99 - - 0 0")
        result = self.cmd("experiment "+f.key)
        self.assertIsNone(result["funnel"]["abandoned"])
        self.assertIsNone(result["studio"])
        f.m.stop("simulation")
        with self.assertRaises(Refused):
            self.evidence("usability", "proof03")

    def test_late_cash_and_refund_change_learning_without_reopening(self):
        f = self.f
        f.start()
        self.mature("100 - 4 1 0")
        result = self.cmd("experiment "+f.key)
        self.assertEqual(result["action"], "reconcile")
        self.assertIsNone(result["funnel"]["retained_conversion"])
        self.cmd("close "+f.key)
        self.settle()
        result = self.cmd("experiment "+f.key)
        self.assertEqual(result["action"], "goal_met")
        self.assertEqual(result["attributed"]["net_eur_cents"], 850)
        self.assertEqual(result["funnel"]["retained_conversion"], .01)
        self.assertEqual(result["state"], "closed")
        self.evidence("compatibility", "proof01")
        self.assertIsNone(self.evidence("compatibility", "proof02")["studio"])
        finance.command(f.m, "refund order1 900 debit1 CONFIRMO")
        company.command(f.m, "run")
        latest = self.cmd("history "+f.key)["latest"][-1]
        self.assertEqual((latest["action"],latest["attributed"]["net_eur_cents"]), ("pause",-50))
        result = self.cmd("experiment "+f.key)
        self.assertIsNotNone(result["studio"])
        self.assertIsNone(result["funnel"]["retained_conversion"])
        self.assertEqual(self.cmd("list")[0]["state"], "closed")
        self.assertTrue(self.cmd("show "+f.key)["blocked"])

    def test_bundle_requires_approved_complementary_products(self):
        self.f.approved()
        task = self.f.fixture.task
        for second in (task, "missing"):
            with self.assertRaises(Refused):
                self.cmd(f"offers {task} {second}")
        first = self.f.fixture.item
        other = dict(first, product_id="other", recipe="practice", product="Guide", review_id="test")
        study = research.show(self.f.m, first["report_id"])
        proposal = experiments.offers(first, other, study, dict(study, hypotheses=dict(problem="Practice")))
        self.assertFalse(proposal["authorized"])
        self.assertIsNone(proposal["bundle"]["price"])
        self.assertEqual(proposal["cross_sell"]["suggest"], "Guide")

    def test_atomic_evidence_retry_and_ticket_reservation(self):
        f = self.f
        f.start()
        self.mature()
        with self.assertRaises(Refused):
            tasks.add(f.m, experiments.ticket(f.fixture.task), "studio", "Unrelated task", 1, "Done")
        self.evidence("usability", "first01")
        with patch("bodive.experiments.tasks.add", side_effect=Refused("queue full")):
            with self.assertRaises(Refused):
                self.evidence("usability", "second01")
        self.assertEqual(self.cmd("experiment "+f.key)["reasons"], {"usability": 1})
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: self.evidence("usability", "second01"), range(2)))
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[0]["reasons"], {"usability": 2})
        self.assertIsNotNone(outcomes[0]["studio"])

    def test_early_close_cannot_skip_observation_or_reuse_feedback_as_measurement(self):
        f = self.f
        f.start()
        self.evidence("price", "unique01")
        with self.assertRaises(Refused):
            self.cmd(f"metrics {f.key} {f.day} 20 - - 0 0 ref-unique01 CONFIRMO")
        self.cmd("close "+f.key)
        with self.assertRaises(Refused):
            self.cmd(f.plan.replace("example", "question"))
        self.mature()
        self.assertIn("precio", self.cmd("experiment "+f.key)["lesson"])
        self.assertEqual(self.cmd("list")[0]["state"], "closed")

    def test_compare_matches_duration_and_net_receipts(self):
        left = dict(id="one", audience="test", channel="website", listing="one", strategy="example", days=14,
                    action="goal_met", mature=True, metrics=organic.measure(100, None, None, 1, 0),
                    attribution=dict(net_eur_cents=850))
        right = dict(left, id="two", strategy="question", action="retire", attribution=dict(net_eur_cents=None),
                     metrics=organic.measure(200, None, None, 0, 0))
        self.assertFalse(organic.compare([left, dict(right, days=30)])["comparisons"])
        pair = organic.compare([left, right])["comparisons"][0]
        self.assertEqual((pair["difference_pp"], pair["net_cents_per_click_delta"]), (1, 8.5))
