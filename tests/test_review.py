import tempfile
import unittest
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from bodive import (cli, director, publication_review, research, review, review_checks,
                    review_policy as policy, studio, studio_tools, supervisor, tasks)
from bodive.memory import Memory, Refused, now


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")
        self.key = director.plan(self.db, "Monthly Client Profitability Tracker", 1000, 200, 500)
        research.command(self.db, f"brief {self.key} digital low 1000 200 500 "
                         "| Extra hours | Freelancers | Store | Existing workbook | Revision costs")
        for i in range(2):
            self.source("need", i)

    def source(self, kind, i, price=""):
        research.command(self.db, f"source {self.key} {kind} {now().date()} "
                         f"https://site{i}.example/test {price} | Evidence {i}")

    def strong(self):
        self.source("intent", 2)
        for i in (3, 4):
            self.source("offer", i, "USD 900 lacks")

    def build(self):
        director.command(self.db, "research " + self.key)
        task = tasks.claim(self.db, "research")
        tasks.update(self.db, task["id"], task["claim_id"], "done", "References checked")
        studio.order(self.db, self.key)
        job = tasks.claim(self.db, "studio")
        args = (self.db, job["id"], job["claim_id"])
        studio.prototype(*args)
        self.item = studio.build(*args)
        self.claim()

    def claim(self):
        job = tasks.claim(self.db, "review")
        self.task, self.turn = job["id"], job["claim_id"]

    def attest(self, kinds=policy.ATTESTATIONS):
        for kind in sorted(kinds):
            review.command(self.db, f"note {self.task} {kind} ref-check-{kind} | Verified fixture {kind}")

    def audit(self):
        return review.run(self.db, self.task, self.turn)

    def test_exact_boundaries_and_absolute_vetoes(self):
        for target, decision in [(0,"rejected"), (49,"rejected"), (50,"research"), (64,"research"),
                                 (65,"improve"), (79,"improve"), (80,"approved"), (89,"approved"),
                                 (90,"priority"), (100,"priority")]:
            left, points = target, {}
            for k, maximum in policy.WEIGHTS.items():
                points[k] = min(left, maximum)
                left -= points[k]
            result = policy.classify(points, set())
            self.assertEqual((result["decision"], result["approved"]), (decision, target >= 80))
        for veto in ("rights","critical","misleading","risk","demand","profit"):
            blocked = policy.classify(policy.WEIGHTS, {veto})
            self.assertFalse(blocked["approved"])
            self.assertEqual(blocked["decision"], "blocked")
        with self.assertRaises(Refused):
            policy.classify(dict(policy.WEIGHTS, quality=21), set())

    def test_unilateral_decision_wrong_turn_and_recovery(self):
        self.build()
        with self.assertRaises(Refused):
            tasks.update(self.db, self.task, self.turn, "done", "approved")
        with self.assertRaises(Refused):
            review.run(self.db, self.task, "bad")
        with self.assertRaises(Refused):
            review.run(self.db, self.task, self.turn, actor="studio")
        with self.assertRaises(Refused):
            review.command(self.db, f"note {self.task} rights yes | self")
        with self.assertRaises(Refused):
            review.run(self.db, self.item["task"])
        with self.assertRaises(Refused):
            tasks.manage(self.db, self.task, "cancel")
        with patch("bodive.tasks.now", return_value=now()+timedelta(hours=3)):
            with self.assertRaises(Refused):
                self.audit()
        tasks.update(self.db, self.task, self.turn, "fail", "Interrupted")
        with self.assertRaises(Refused):
            studio.order(self.db, self.key, revise=True)
        tasks.manage(self.db, self.task, "retry")
        self.claim()
        with patch("bodive.tasks.update", side_effect=Refused("rollback")):
            with self.assertRaises(Refused):
                self.audit()
        self.assertEqual(review.command(self.db, "history " + self.task), [])
        result = self.audit()
        self.assertEqual(result["decision"], "rejected")
        self.assertFalse(result["request_correction"])
        self.assertIn("demand", result["blocks"])
        self.assertIn("profit", result["blocks"])
        self.assertIn("rights", result["blocks"])

    def test_lazy_refresh_and_immutable_reports(self):
        self.strong()
        self.build()
        self.attest()
        first = self.audit()
        self.assertEqual(first["score"], 100)
        self.assertTrue(first["approved"])
        self.assertFalse(first["publication_authorized"])
        with patch.object(review_checks, "inspect", side_effect=AssertionError("Unnecessary recheck")):
            with patch("bodive.research.now", return_value=now()+timedelta(days=1)):
                self.assertEqual(first, review.command(self.db, "run " + self.task))
            self.source("denied", 5)
            second = self.audit()
            self.assertIn("rights", second["blocks"])
            self.assertFalse(second["approved"])
            self.assertEqual(second["revision"], 2)
            self.assertFalse(any(n["applicable"] for n in second["operator_evidence"]))
            self.attest()
            self.assertFalse(self.audit()["approved"])
            self.assertEqual(review.command(self.db, "show " + first["id"]), first)
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_expiring_offers_trigger_only_commercial_review(self):
        self.strong()
        self.build()
        self.attest()
        first = self.audit()
        self.assertEqual(len(first["comparison"]["offers"]), 2)
        with patch("bodive.research.now", return_value=now()+timedelta(days=31)):
            latest = self.audit()
            self.assertFalse(latest["approved"])
            self.assertFalse(latest["comparison"]["offers"])
            self.assertEqual(first["technical"], latest["technical"])

    def test_technical_defect_even_if_studio_passes(self):
        generate = studio_tools.generate

        def broken(spec):
            return dict(generate(spec), **{"revision-impact.html": b"altered"})

        with patch.object(studio_tools, "generate", broken), patch.object(studio_tools, "verify", return_value=[]):
            self.build()
        result = self.audit()
        self.assertIn("critical", result["blocks"])
        self.assertTrue(result["technical"]["defects"])
        self.assertTrue(result["request_correction"])

    def test_two_corrections_only_and_no_carry_over(self):
        self.build()
        original = studio_tools.README
        for version in (1, 2, 3):
            self.attest({"defect"})
            verdict = self.audit()
            self.assertEqual(verdict["version"], version)
            self.assertEqual(verdict["escalate"], version == 3)
            self.assertEqual(verdict["request_correction"], version < 3)
            with patch.object(studio, "_fingerprint", return_value=str(version)*64), patch.object(
                    studio_tools, "README", original + str(version)):
                if version == 3:
                    with self.assertRaises(Refused):
                        studio.order(self.db, self.key, revise=True)
                    break
                job = studio.order(self.db, self.key, revise=True)
                self.assertEqual(job["binding"]["defect"], verdict["id"])
                task = tasks.claim(self.db, "studio")
                args = (self.db, task["id"], task["claim_id"])
                studio.prototype(*args)
                studio.build(*args)
                self.claim()
                self.assertFalse(review.command(self.db, "history " + self.task))

    def test_domains_need_specific_evidence(self):
        self.strong()
        for domain in ("trading", "gaming"):
            job = director.command(self.db, f"audit {domain} {self.key}")
            self.claim()
            self.attest()
            result = self.audit()
            self.assertIn("risk", result["blocks"])
            self.assertEqual(set(result["missing_domain_checks"]), policy.DOMAIN[domain])
            self.attest(policy.DOMAIN[domain])
            latest = self.audit()
            self.assertTrue(latest["approved"])
            self.assertFalse(latest["publication_authorized"])
            self.assertIsNone(latest["product_id"])
            self.assertEqual(review.order(self.db, domain, self.key)["id"], job["id"])
        self.assertFalse(studio.catalog(self.db))

    def test_manual_handoff_is_independent_and_stale_reviews_fail_closed(self):
        self.strong()
        self.build()
        archive = studio.lookup(self.db, self.item["product_id"], 1, download=True)
        with ZipFile(BytesIO(archive)) as z:
            candidate = z.read("candidate.zip")
        args = (self.key, "candidate.zip", candidate)
        row = publication_review.request_review(self.db, *args)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        with self.assertRaises(Refused):
            publication_review.handoff(self.db, row["id"], *args)
        self.attest()
        self.assertTrue(self.audit()["approved"])
        with self.assertRaises(Refused):
            publication_review.handoff(self.db, "missing", *args)
        self.attest({"misleading"})
        with self.assertRaises(Refused):
            publication_review.handoff(self.db, row["id"], *args)
        self.assertEqual(self.db.get(row["id"])["status"], "approved")
        self.assertIn("misleading", self.audit()["blocks"])

    def test_sales_cohorts_and_adverse_reassessment(self):
        self.strong()
        self.build()
        self.attest()
        self.assertTrue(self.audit()["approved"])
        line = f"outcomes {self.task} owned 100 10 5 4000 4500 ref-snapshot1"
        a = review.command(self.db, line)
        self.assertEqual(a, review.command(self.db, line))
        self.assertEqual((a["result_cents"], a["retained_conversion"]), (-500, 0.05))
        with self.assertRaises(Refused):
            review.command(self.db, line.replace("4500", "0"))
        with self.assertRaises(Refused):
            review.command(self.db, line.replace("10 5", "10 11"))
        bad = self.audit()
        self.assertIn("postmarket", bad["blocks"])
        self.assertFalse(bad["approved"])
        review.command(self.db, f"outcomes {self.task} owned 500 50 5 40000 6000 ref-snapshot2")
        good = self.audit()
        self.assertEqual(len(good["outcomes"]), 1)
        self.assertTrue(good["approved"])
        self.assertFalse(good["outcomes"][0]["booked"])
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_private_commands_stop_and_live_cli(self):
        self.build()
        telegram = Mock(operator=42)
        message = {"chat": {"type":"private", "id":42}, "from":{"id":42, "is_bot":False},
                   "text":f"/audit run {self.task} {self.turn}"}
        supervisor.on_message(self.db, telegram, {**message, "via_bot":{}})
        telegram.send.assert_not_called()
        supervisor.on_message(self.db, telegram, message)
        telegram.send.assert_called_once()
        self.assertIn("Rechazado", telegram.send.call_args.args[0])
        with self.assertRaises(Refused):
            cli.execute(cli.parser().parse_args(["audit", "run", self.task]), Memory("live","unused"), None)
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.audit()

    def test_passing_review_does_not_consume_authorization(self):
        self.strong()
        self.build()
        self.attest()
        self.assertTrue(self.audit()["approved"])
        with ZipFile(BytesIO(studio.lookup(self.db, self.item["product_id"], 1, download=True))) as z:
            args = (self.key, "candidate.zip", z.read("candidate.zip"))
        row = publication_review.request_review(self.db, *args)
        with self.assertRaises(Refused):
            publication_review.handoff(self.db, row["id"], *args)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertFalse(publication_review.handoff(self.db, row["id"], *args)["published"])

    def test_negative_margin_and_explicit_risk_override_attestations(self):
        self.key = director.plan(self.db, "Gaming", 500, 700, 500)
        research.command(self.db, f"brief {self.key} digital low 500 700 500 "
                         "| Access | Players | Store | Game | Map")
        self.strong()
        self.source("need", 6)
        self.source("risk", 7)
        review.order(self.db, "gaming", self.key)
        self.claim()
        self.attest(policy.ATTESTATIONS | policy.DOMAIN["gaming"])
        result = self.audit()
        self.assertEqual(set(result["blocks"]), {"risk", "profit"})
        self.assertFalse(result["approved"])

    def test_no_correction_from_stale_verdict(self):
        self.build()
        self.attest({"defect"})
        self.audit()
        with patch.object(studio, "_fingerprint", return_value="b"*64):
            studio.order(self.db, self.key, revise=True)
            task = tasks.claim(self.db, "studio")
            args = (self.db, task["id"], task["claim_id"])
            studio.prototype(*args)
            self.attest({"critical"})
            self.audit()
            with self.assertRaisesRegex(Refused, "solicitud"):
                studio.build(*args)
        self.assertEqual(len(studio.catalog(self.db)), 1)

    def test_finance_rechecks_only_cash_and_never_issues_spend(self):
        from bodive import finance
        self.strong()
        self.build()
        self.attest()
        first = self.audit()
        self.assertTrue(first["approved"])
        self.assertEqual(finance.reinvest(self.db, self.key)["ceiling_cents"], 0)
        with self.assertRaises(Refused):
            finance.command(self.db, f"sample {self.key} - studio p1 s1 EUR 1000")
        finance.command(self.db, f"sample {self.key} 1 studio p1 s1 EUR 1000")
        self.assertEqual(first, self.audit())
        finance.command(self.db, "settle s1 1000 100 0 900 line1 bank1 CONFIRMO")
        self.assertEqual(finance.reinvest(self.db, self.key)["ceiling_cents"], 0)
        with patch.object(review_checks, "inspect", side_effect=AssertionError("duplicate")):
            refreshed = self.audit()
            self.assertEqual(refreshed["outcomes"][0]["net_receipts_cents"], 900)
            proposal = finance.reinvest(self.db, self.key)
            self.assertEqual(proposal["ceiling_cents"], 900)
            self.assertFalse(proposal["authorized"])
            self.assertEqual(self.db.report()["committed_cents"], 0)
            finance.command(self.db, "refund s1 1000 debit CONFIRMO")
            self.assertEqual(finance.reinvest(self.db, self.key)["ceiling_cents"], 0)
            self.assertIn("postmarket", self.audit()["blocks"])
            self.assertEqual(review.command(self.db, "show " + first["id"]), first)
