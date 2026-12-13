import json
from datetime import timedelta
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import director, shop, settlements, store_sync, store_watch, supervisor
from bodive.memory import Memory, now, Refused
from bodive.store import Store, sale_state
from bodive.store_tasks import StoreTasks

SALE = dict(id="secret-sale", product_id="p", price=1200, currency="usd", test=False,
            refunded=False, disputed=False, chargedback=False, email="private@example.invalid")
PRODUCT = dict(id="p", name=store_sync.TRACKER, published=True, price=1200, currency="usd",
               sales_usd_cents=0, sales_count=0, description="original")


class ShopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.m = Memory("simulation", Path(tmp.name) / "state.sqlite")
        self.http = Mock()
        with patch.object(self.m, "mode", "live"), patch.dict(
                "os.environ", {"GUMROAD_ACCESS_TOKEN": "fixture"}):
            self.tasks = StoreTasks(self.m, self.http)
            self.client = Store(self.http)
        self.today = now().date().isoformat()

    def approve(self, row):
        self.m.decide(row["id"], row["digest"], True, "telegram:42")
        return row["id"]

    def sales(self, *pages):
        self.http.request.side_effect = pages
        return store_sync.sync_sales(self.m, self.client)

    def test_incremental_replay_finance_and_reversals(self):
        page = dict(success=True, sales=[SALE, SALE])
        self.assertTrue(self.sales(page))
        self.assertFalse(self.sales(page))
        self.assertIn("after=", self.http.request.call_args.args[1])
        self.assertNotIn("secret-sale", str(self.m.events()))
        self.assertNotIn("private@", str(self.m.events()))
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"unmatched": 1})
        self.assertEqual(self.m.report()["income_cents"], 0)
        dossier = director.plan(self.m, "Test", 1200, 0, 0)
        settlements.observe(self.m, dossier, "-", "studio", "p", SALE["id"],
                            sample=("USD", 1200), actor="simulation")
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"pending": 1})
        settlements.settle(self.m, SALE["id"], 1100, 100, 0, 1000, "ref1", "ref2",
                           actor="simulation", original=("USD", 1200))
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"settled": 1})
        self.sales(dict(success=True, sales=[dict(SALE, price=1100)]))
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"mismatch": 1})
        self.sales(dict(success=True, sales=[dict(SALE, refunded=True)]))
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"review_refund": 1})
        settlements.refund(self.m, SALE["id"], 1000, "ref3", actor="simulation")
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"reversed": 1})

    def test_resume_bounded_pages_and_weekly_recheck(self):
        self.sales(dict(success=True, sales=[SALE], next_page_key="x"),
                   dict(success=True, sales=[], next_page_key="z"))
        summary = shop.report(self.m)
        self.assertIsNone(summary["through"])
        self.assertEqual(summary["sales_status"], "partial")
        self.sales(Refused("provider"))
        self.assertEqual(shop.report(self.m)["sales_status"], "unavailable")
        self.sales(dict(success=True, sales=[]))
        self.assertIn("page_key=z", self.http.request.call_args.args[1])
        self.assertEqual(shop.report(self.m)["sales"]["gross_minor"], {"USD": 1200})
        with patch("bodive.store_sync.now", return_value=now()+timedelta(days=8)):
            self.sales(dict(success=True, sales=[]))
        self.assertNotIn("after=", self.http.request.call_args.args[1])
        self.assertEqual(shop.report(self.m)["sales"]["finance"], {"missing_on_platform": 1})
        self.assertEqual(shop.report(self.m)["sales"]["gross_minor"], {})

    def test_no_follow_no_false_zero(self):
        for page in [dict(success=True, sales=[], next_page_url="https://invalid.example"),
                     dict(success=True, sales=[{}]), dict(success=False)]:
            self.sales(page)
            result = shop.report(self.m)
            self.assertEqual(result["sales_status"], "unavailable")
            self.assertIsNone(result["sales"])
        self.assertEqual(self.http.request.call_count, 3)

    def test_contradictions_do_not_enter_gross(self):
        rows = [dict(SALE, id=str(i), **changes) for i, changes in enumerate([
            {"test": None}, {"is_test": True}, {"chargedback": True, "chargebacked": False},
            {"refunded_cents": 20}, {"partially_refunded": True}, {"disputed": True}])]
        self.sales(dict(success=True, sales=rows))
        self.assertEqual(shop.report(self.m)["sales"]["gross_minor"], {})
        self.assertEqual(sale_state(SALE), "sale")
        self.assertEqual(sale_state(dict(SALE, chargebacked=True)), "disputed_or_partial")

    def snapshot(self):
        files = [dict(name="file.xlsx", id="opaque", size=123, url="https://secret.invalid")]
        self.http.request.side_effect = [dict(success=True, products=[PRODUCT]),
                                         dict(success=True, product=dict(PRODUCT, files=files))]
        data = store_sync.catalog(self.m, self.client)
        with self.m.transaction() as q:
            self.m.audit(q, "store_watch_snapshot", snapshot=data)
        return data

    def test_file_fingerprint_and_price_alerts(self):
        data = self.snapshot()
        self.assertNotIn("secret", str(data))
        self.assertEqual(store_sync.issues(data), [])
        changed = json.loads(json.dumps(data))
        row = changed["rows"][0]
        row.update(price=dict(currency="USD", minor=1100), files=None)
        self.assertEqual(len(store_sync.issues(changed)), 2)
        self.assertEqual(len(store_watch.changes(data, changed)), 2)
        self.assertNotEqual(shop.fingerprint(row), shop.fingerprint(data["rows"][0]))

    def test_supervised_evidence_and_low_traffic(self):
        self.snapshot()
        proof = "a"*64 + " 123 CONFIRMO"
        self.assertEqual(shop.dashboard(self.m, "inspect", "p", ""), shop.dashboard(self.m, "inspect", "p", ""))
        shop.dashboard(self.m, "file", "p", proof)
        for views, signal in [(3, "insuficiente"), (100, "bajo rendimiento")]:
            shop.dashboard(self.m, "metrics", "p", f"{self.today} {self.today} {views} 0 CONFIRMO")
            row = shop.report(self.m)["products"][0]
            self.assertIn(signal, row["performance"])
            self.assertEqual(row["checked_file"]["bytes"], 123)
        with self.assertRaises(Refused):
            shop.dashboard(self.m, "metrics", "p", "2026-02-31 2026-03-01 1 1 CONFIRMO")
        self.assertEqual(self.m.report()["income_cents"], 0)

    def test_discount_and_copy_require_individual_approval(self):
        self.http.request.return_value = dict(success=True, product=PRODUCT)
        end = (now().date()+timedelta(days=5)).isoformat()
        for instruction in ["discount p 10 SAVE "+end, "update p | Updated | Details"]:
            row = self.tasks.prepare(instruction)
            with self.assertRaises(Refused):
                self.tasks.handoff(row["id"])
            key = self.approve(row)
            self.assertIn(row["digest"], self.tasks.handoff(key))
            with self.assertRaises(Refused):
                self.m.finish(key, 0, "https://example.invalid")
            with self.assertRaises(Refused):
                self.tasks.verify(key, "0"*64)
            self.assertIn("operador", self.tasks.verify(key, row["digest"]))
        self.assertTrue(all("method" not in c.kwargs for c in self.http.request.call_args_list))

    def test_stale_baseline_and_invalid_proposals(self):
        self.http.request.return_value = dict(success=True, product=PRODUCT)
        key = self.approve(self.tasks.prepare("update p | New | Copy"))
        self.http.request.return_value = dict(success=True, product=dict(PRODUCT, description="changed"))
        with self.assertRaises(Refused):
            self.tasks.handoff(key)
        for invalid in ("discount p 100 CODE 2020-01-01", "update p | title", "draft x 1 USD 1 | A | B"):
            with self.assertRaises(Refused):
                self.tasks.prepare(invalid)

    def test_refund_needs_stable_verified_sale(self):
        self.http.request.return_value = dict(success=True, sale=dict(SALE, chargedback=True))
        with self.assertRaises(Refused):
            self.tasks.propose("refund", SALE["id"], ())
        self.http.request.return_value = dict(success=True, sale=SALE)
        key = self.approve(self.tasks.propose("refund", SALE["id"], ()))
        self.tasks.handoff(key)
        with self.assertRaises(Refused):
            self.tasks.verify(key)
        self.http.request.return_value = dict(success=True, sale=dict(SALE, refunded=True))
        self.assertIn("confirma", self.tasks.verify(key))
        self.assertEqual(self.m.report()["income_cents"], 0)

    def test_private_report_never_requests_provider(self):
        telegram = Mock(operator=42)
        message = {"text": "/shop", "from": {"id": 42, "is_bot": False},
                   "chat": {"type": "private", "id": 42}}
        supervisor.on_message(self.m, telegram, dict(message, forward_origin={}))
        telegram.send.assert_not_called()
        supervisor.on_message(self.m, telegram, message)
        telegram.send.assert_called_once()
        telegram.http.request.assert_not_called()
