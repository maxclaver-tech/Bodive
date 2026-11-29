import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import store_watch
from bodive.memory import Memory, Refused
from bodive.store import Store


class StoreWatchTests(unittest.TestCase):
    def test_catalog_changes_and_partial_results(self):
        item = {"id": "abc", "name": "Tracker", "published": True,
                "price": {"minor": 1200, "currency": "USD"}}
        old = {"rows": [item], "limited": False}
        new = {"rows": [{**item, "published": False,
                         "price": {"minor": 1500, "currency": "USD"}}], "limited": False}
        self.assertEqual(len(store_watch.changes(old, new)), 2)
        self.assertEqual(store_watch.changes(new, new), [])
        self.assertEqual(store_watch.changes(old, {"rows": [], "limited": True}), [])
        self.assertIn("Ya no figura", store_watch.changes(old, {"rows": [], "limited": False})[0])

    def test_daily_claim_pause_and_emergency_stop(self):
        with tempfile.TemporaryDirectory() as work:
            memory = Memory("simulation", Path(work) / "store.sqlite")
            self.assertTrue(store_watch.setting(memory)["enabled"])
            store_watch.setting(memory, False)
            self.assertFalse(store_watch.claim(memory))
            store_watch.setting(memory, True)
            self.assertTrue(store_watch.claim(memory))
            self.assertFalse(store_watch.claim(memory))
            memory.stop("operator")
            self.assertFalse(store_watch.claim(memory))
            with self.assertRaises(Refused):
                store_watch.setting(memory, True)

    def test_catalog_includes_only_public_product_metrics(self):
        http = Mock()
        http.request.return_value = {"success": True, "products": [
            {"id": "abc", "name": "Tracker", "published": True, "price": 1200,
             "currency": "usd", "buyer_email": "private@example.invalid"},
        ], "next_page_key": "cursor"}
        with patch.dict("os.environ", {"GUMROAD_ACCESS_TOKEN": "fake-token"}):
            data = Store(http).products(include_price=True)
        self.assertTrue(data["limited"])
        self.assertEqual(data["rows"], [{"id": "abc", "name": "Tracker", "published": True,
                                         "price": {"minor": 1200, "currency": "USD"}}])
        self.assertNotIn("method", http.request.call_args.kwargs)
