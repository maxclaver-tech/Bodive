import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bodive.memory import Memory, Refused
from bodive.store_tasks import StoreTasks


class StoreTasksTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.memory = Memory("simulation", Path(tmp.name) / "state.sqlite")
        self.http = Mock()
        with patch.object(self.memory, "mode", "live"), patch.dict(
            "os.environ", {"GUMROAD_ACCESS_TOKEN": "example"},
        ):
            self.tasks = StoreTasks(self.memory, self.http)

    def approve(self, row):
        self.memory.decide(row["id"], row["digest"], True, "telegram:1")
        return row["id"]

    def product(self, price):
        self.http.request.return_value = {"success": True, "product": {
            "id": "item", "name": "Tracker", "published": True, "price": price, "currency": "usd",
        }}

    def test_price_approval_single_handoff_and_readback(self):
        self.product(1200)
        row = self.tasks.propose("price", "item", ("1500",))
        with self.assertRaises(Refused):
            self.tasks.handoff(row["id"])
        identifier = self.approve(row)
        with self.assertRaises(Refused):
            self.memory.claim(identifier, {"publish"})
        self.assertIn("1500", self.tasks.handoff(identifier))
        with self.assertRaises(Refused):
            self.tasks.handoff(identifier)
        with self.assertRaises(Refused):
            self.tasks.verify(identifier)
        self.product(1500)
        self.assertIn("precio aprobado", self.tasks.verify(identifier))
        self.assertTrue(all("method" not in call.kwargs for call in self.http.request.call_args_list))

    def test_file_attestation_requires_the_approved_hash(self):
        self.product(1200)
        digest = "a" * 64
        identifier = self.approve(self.tasks.propose("file", "item", (digest, "tracker.xlsx")))
        self.tasks.handoff(identifier)
        with self.assertRaises(Refused):
            self.tasks.verify(identifier, "b" * 64)
        self.assertIn("por el operador", self.tasks.verify(identifier, digest))
