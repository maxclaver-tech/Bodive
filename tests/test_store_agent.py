import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bodive.memory import Memory, Refused
from bodive.store_agent import StoreAgent


class StoreAgentTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.memory = Memory("simulation", Path(work.name) / "store.sqlite")
        self.http = Mock()
        self.http.request.return_value = self.product(True)
        with patch.object(self.memory, "mode", "live"), patch.dict(
            "os.environ", {"GUMROAD_ACCESS_TOKEN": "fake-token"},
        ):
            self.agent = StoreAgent(self.memory, self.http)

    @staticmethod
    def product(published):
        return {"success": True, "product": {
            "id": "abc==", "name": "Budget", "published": published,
        }}

    def test_changes_only_after_approval_and_verifies_once(self):
        row = self.agent.propose("abc==", False)
        identifier = row["id"]
        with self.assertRaises(Refused):
            self.agent.execute(identifier)
        self.memory.decide(identifier, row["digest"], True, "telegram:1")
        with self.assertRaises(Refused):
            self.memory.claim(identifier, {"publish"})
        self.http.request.side_effect = [
            self.product(True), {"success": True}, self.product(False),
        ]
        self.assertIn("no publicado", self.agent.execute(identifier))
        self.assertEqual(self.memory.get(identifier)["status"], "done")
        with self.assertRaises(Refused):
            self.agent.execute(identifier)
        writes = [call for call in self.http.request.call_args_list if call.kwargs.get("method")]
        self.assertEqual(len(writes), 1)
        self.assertTrue(writes[0].args[1].endswith("/abc==/disable"))

    def test_uncertain_write_can_be_verified_without_retrying(self):
        row = self.agent.propose("abc==", False)
        identifier = row["id"]
        self.memory.decide(identifier, row["digest"], True, "telegram:1")
        self.http.request.side_effect = [
            self.product(True), Refused("timeout"), self.product(True), self.product(False),
        ]
        with self.assertRaisesRegex(Refused, "/storeverify"):
            self.agent.execute(identifier)
        with self.assertRaises(Refused):
            self.agent.execute(identifier)
        self.assertIn("no publicado", self.agent.verify(identifier))
        self.assertEqual(sum(bool(call.kwargs.get("method"))
                             for call in self.http.request.call_args_list), 1)
