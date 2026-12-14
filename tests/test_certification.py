"""Offline release checks. No external API calls, tokens or live orders."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bodive import cli, company, discovery, studio, tasks, worker
from bodive.memory import Memory, Refused


class CertificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name) / "worker.sqlite")
        self.telegram = Mock()
        self.telegram.updates.return_value = []

    def serve(self, ticks):
        # Exercise the actual supervisor, worker and persisted Director loop.
        stop = Mock()
        stop.is_set.side_effect = [False] * (ticks * 2) + [True]
        with patch.object(worker.signal, "signal"), patch.object(worker.threading, "Event", return_value=stop), \
                self.assertLogs("bodive.worker", "INFO") as logs:
            worker.serve(self.db, self.telegram)
        return "\n".join(logs.output)

    def test_discovery_to_director_and_restart(self):
        hits = [{"title": "How to prevent scope creep?", "comments": 1,
                 "url": f"https://example.org/{i}"} for i in range(2)]
        with patch("bodive.community.search", side_effect=[{"observations": hits}]
                   + [{"observations": []}] * 3):
            snapshot = discovery.discover(self.db, Mock())
        self.db.record_discovery(snapshot)
        self.assertIn("telegram=ok director=ok decisions=1 reports=3", self.serve(2))
        self.db = Memory("simulation", self.db.location)
        self.assertIn("decisions=0 reports=0", self.serve(1))
        self.assertEqual(self.telegram.updates.call_count, 3)
        self.telegram.send.assert_not_called()
        self.assertEqual(len(tasks.report(self.db)["active"]), 1)
        self.assertEqual(tasks.claim(self.db)["department"], "research")
        self.assertFalse(studio.catalog(self.db))
        self.assertFalse(company.command(self.db, "pending"))
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_maintenance_failure_does_not_report_telegram_failure(self):
        with patch.object(worker.store_watch, "run", side_effect=Refused("PRIVATE")):
            logs = self.serve(1)
        self.assertIn("stage=gumroad", logs)
        self.assertNotIn("PRIVATE", logs)
        self.assertNotIn("stage=telegram_poll", logs)

    def test_no_success_on_failed_poll(self):
        self.telegram.updates.side_effect = Refused("PRIVATE")
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        with patch.object(worker.signal, "signal"), patch.object(worker.threading, "Event", return_value=stop), \
                self.assertLogs("bodive.worker", "INFO") as logs:
            worker.serve(self.db, self.telegram)
        output = "\n".join(logs.output)
        self.assertIn("stage=telegram_poll", output)
        self.assertNotIn("PRIVATE", output)
        self.assertNotIn("telegram=ok", output)
        stop.wait.assert_called_once_with(15)

    def test_summary_is_bounded_and_stop_is_visible(self):
        self.db.stop("simulation")
        with patch("time.monotonic", side_effect=lambda counter=iter(range(0, 100000, 61)): next(counter)):
            logs = self.serve(6)
        self.assertEqual(logs.count("Automatic check"), 1)
        self.assertIn("director=stopped decisions=0 reports=0", logs)

    def test_scheduled_poll_reports_lock_contention(self):
        args = cli.parser().parse_args(["poll"])
        with patch.object(cli, "telegram", return_value=self.telegram), \
                patch.object(cli.supervisor, "poll", side_effect=[False, True]):
            db = Mock(mode="live")
            for expected in ("lock_busy", "completed"):
                self.assertEqual(cli.execute(args, db, Mock()), {"ok": True, "poll": expected})
