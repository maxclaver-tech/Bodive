"""Private, offline audit fixtures. No production writes or platform calls."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import test_campaigns
import test_gaming
import test_review
import test_trading
from bodive import (campaigns, director, finance, gaming, research, review, review_audit,
                    review_checks, review_operations, review_policy, studio, studio_tools, trading)
from bodive.memory import Refused


class AuditTests(unittest.TestCase):
    def fixture(self, cls=test_review.ReviewTests):
        f = cls()
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def test_independent_repeat_and_veto_after_corruption(self):
        f = self.fixture()
        f.strong()
        f.build()
        f.attest()
        with (patch.object(studio, "lookup", side_effect=AssertionError),
              patch.object(studio, "_versions", side_effect=AssertionError),
              patch.object(studio, "build", side_effect=AssertionError)):
            first = f.audit()
            self.assertTrue(first["approved"])
            with (patch.object(review_checks, "inspect", side_effect=AssertionError),
                  patch.object(review_policy, "evaluate", side_effect=AssertionError)):
                self.assertEqual(first, f.audit())
            with patch.object(review, "_archive", return_value=b"changed"):
                with f.db.transaction() as q:
                    self.assertFalse(review.current_approval(q, f.task))
                self.assertIn("critical", f.audit()["blocks"])
        self.assertEqual(review.command(f.db, "show "+first["id"]), first)

    def test_no_override_or_blanket_attestation(self):
        f = self.fixture()
        f.strong()
        f.build()
        for actor in ("director:rules", "studio"):
            with self.assertRaises(Refused):
                review.record(f.db, f.task, "rights", "ref-blanket", "Override", actor=actor)
            with self.assertRaises(Refused):
                review.run(f.db, f.task, f.turn, actor=actor)
        for kind in sorted(review_policy.ATTESTATIONS):
            review.record(f.db, f.task, kind, "ref-blanket", "Same source")
        result = f.audit()
        self.assertEqual(result["score"], 100)
        self.assertIn("sources", result["blocks"])
        self.assertFalse(result["approved"])
        with self.assertRaises(Refused):
            director.command(f.db, "approve "+f.task)
        with self.assertRaises(Refused):
            review.command(f.db, "controls disable")
        review.command(f.db, "controls")["vetoes"].clear()
        self.assertIn("critical", review.command(f.db, "controls")["vetoes"])

    def test_vendor_is_not_independent_intent(self):
        f = self.fixture()
        f.source("intent", 2)
        f.source("offer", 2, "EUR 1000 lacks")
        f.build()
        f.attest()
        v = f.audit()
        self.assertIn("demand", v["blocks"])
        self.assertFalse(v["audit"]["sources"]["independent_intent"])
        self.assertEqual(review_audit.publisher(dict(url="https://forum.brand.co.uk/x")), "brand.co.uk")

    def test_redundant_and_overpriced_before_and_after_build(self):
        f = self.fixture()
        f.build()
        f.source("intent", 2)
        for i in (3, 4):
            f.source("offer", i, "EUR 300 covers")
        f.attest()
        v = f.audit()
        self.assertTrue({"redundant", "profit"} <= set(v["blocks"]))
        self.assertTrue(v["audit"]["sources"]["price_outlier"])
        study = research.report(f.db, f.key)
        with self.assertRaisesRegex(Refused, "Review"):
            studio._eligible(study)
        study["estimates"]["scenarios_cents"]["25"] += 1
        self.assertFalse(review_audit.economics(study, {}, [])["consistent"])

    def test_zip_and_obfuscated_pdf_even_if_studio_passes(self):
        buf = BytesIO()
        with ZipFile(buf, "w") as archive:
            link = ZipInfo("safe.txt")
            link.external_attr = 0o120777 << 16
            archive.writestr(link, b"outside")
        with self.assertRaises(ValueError):
            review_checks._members(buf.getvalue())
        f = self.fixture()
        generate = studio_tools.generate

        def changed(spec):
            files = generate(spec)
            files["guide.pdf"] = files["guide.pdf"].replace(b"%%EOF", b"/Open#41ction %%EOF")
            return files

        with patch.object(studio_tools, "generate", changed), patch.object(studio_tools, "verify", return_value=[]):
            f.build()
        v = f.audit()
        self.assertIn("critical", v["blocks"])
        self.assertIn("adjuntos PDF", str(v["technical"]["defects"]))

    def test_trading_downside_blocks_positive_estimate(self):
        db = self.fixture().db
        key, instruction = test_trading.fixture(db, cost=9301, price=12000)
        row = trading.command(db, instruction)
        v = test_trading.audit(db, row["review_task"])
        money = v["audit"]["economics"]
        self.assertGreater(money["unit_margin_cents"], 0)
        self.assertLess(money["stress_unit_cents"], 0)
        self.assertIn("profit", v["blocks"])
        study = research.report(db, key)
        scope = dict(v["trading"], stress_minus_20_cents=50000)
        self.assertFalse(review_audit.economics(study, {"trading": scope}, [])["consistent"])
        with self.assertRaises(Refused):
            trading.propose(db, row["id"])

    def test_gaming_needs_license_even_with_distribution(self):
        db = self.fixture().db
        key, check, quote = test_gaming.scenario(db)
        gaming.command(db, check)
        trading.command(db, quote)
        v = test_gaming.audit(db, key, omit={"license"})
        self.assertIn("rights", v["blocks"])
        with self.assertRaises(Refused):
            director.command(db, "gaming "+key)

    def test_calibration_exact_version_live_only_can_tighten(self):
        f = self.fixture()
        receipts = [dict(review_id="sample", mode="live", sale=str(i), gross=1000, net=210)
                    for i in range(10)]
        others = [dict(receipts[0], sale="other", review_id="earlier"),
                  dict(receipts[0], sale="sample", mode="simulation")]
        returns = [dict(mode="live", sale="0", cents=200), dict(mode="simulation", sale="1", cents=500)]
        with patch.object(finance, "_events", side_effect=[receipts[:9]+others, returns, receipts+others, returns]):
            self.assertFalse(review_audit.calibration(None, "sample")["applied"])
            result = review_audit.calibration(None, "sample")
        self.assertEqual(result["deduction_bps"], 8100)
        study = research.report(f.db, f.key)
        self.assertFalse(review_audit.economics(study, {}, [])["insufficient"])
        cash = dict(source="finance", calibration=result)
        self.assertTrue(review_audit.economics(study, {}, [cash])["insufficient"])

    def test_campaign_tampering_after_owner_approval(self):
        c = self.fixture(test_campaigns.CampaignTests)
        c.prepare()
        c.approve()
        cmd = "campaign "+c.key
        a = review.command(c.m, cmd)
        self.assertEqual(a, review.command(c.m, cmd))
        self.assertEqual(a["blocks"], [])
        with c.m.transaction() as q:
            row = campaigns._records(q)[c.key]
            row["copy"] = "Guaranteed profit"
            campaigns._save(c.m, q, row)
        self.assertIn("misleading", review.command(c.m, cmd)["blocks"])
        with self.assertRaises(Refused):
            c.cmd("handoff "+c.key)
        self.assertEqual(c.m.get(c.approval)["status"], "approved")

    def test_postmarket_pause_and_team_snapshot(self):
        c = self.fixture(test_campaigns.CampaignTests)
        c.start()
        c.cmd(f"metrics {c.key} {c.day} 20 - - 5 1 ref-review01 CONFIRMO")
        self.assertIn("pause", review.command(c.m, "campaign "+c.key)["blocks"])
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(lambda _: review.command(c.m, "departments"), range(2))
        self.assertEqual(a, b)
        self.assertEqual(len(a["activity"]), 8)
        with c.m.transaction() as q:
            self.assertEqual(len(finance._events(q, "review_departments")), 1)

    def test_bound_store_price_claim_and_file_vetoes(self):
        c = self.fixture(test_campaigns.CampaignTests)
        c.prepare()
        with c.m.transaction() as q:
            for scope in [dict(operation="price", before={"currency": "EUR"}, amount=210),
                          dict(operation="discount", baseline={"price": {"currency": "EUR", "minor": 1000}},
                               percent=75),
                          dict(operation="update", title="Ingresos garantizados"),
                          dict(operation="file", sha256="f"*64)]:
                with self.assertRaises(Refused):
                    review_operations.guard_store(q, dict(scope, target="store"))
            review_operations.guard_store(q, dict(target="store", published=False))
            review_operations.guard_store(q, dict(operation="refund", target="store"))
            with self.assertRaises(Refused):
                review.check_handoff(q, dict(dossier_id=c.fixture.key, sha256="a"*64))
