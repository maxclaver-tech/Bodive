"""One private business cycle. Synthetic evidence, no network/credentials."""
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bodive import campaigns, company, director, exchange, gaming, review, studio, supervisor, tasks, trading
from bodive.memory import Memory, now, Refused
from test_company import study, attest, drain
from test_gaming import scenario, audit


def pilot(db, actor="simulation"):
    # Two lines competing for the same resources and working towards one goal.
    key, conditions, offer = scenario(db)
    gaming.command(db, conditions, actor)
    quote = trading.command(db, offer, actor)
    audit(db, key, actor)
    study(db)
    drain(db)
    task = studio.catalog(db)[0]["review_id"]
    attest(db, task, actor)
    drain(db)
    trade = tasks.claim(db, "trading")
    trading.command(db, f"enter {quote['id']} {trade['claim_id']}", actor)
    trading.command(db, f"sell {quote['id']} 1100 5", actor)
    drain(db)
    return task


class CooperationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")

    def cmd(self, instruction):
        return company.command(self.db, instruction)

    def test_eight_teams_conflict_and_no_replay(self):
        pilot(self.db)
        for team in exchange.TEAMS:
            self.assertTrue(self.cmd("inbox "+team), team)
        row = self.cmd("inbox director")[0]
        self.assertEqual(row["topic"], "arbitrate")
        decision = row["answer"]
        self.assertEqual([r["veto"] for r in decision["rounds"]], ["no_evidence", None])
        self.assertEqual(decision["selected"], "website")
        self.assertTrue(decision["conflict"])
        drafts = campaigns.command(self.db, "list")
        self.assertEqual([(r["channel"], r["state"]) for r in drafts], [("website", "draft")])
        self.assertIn("game_simulation", {r["topic"] for r in self.cmd("inbox trading")})
        self.assertIn("refresh", {r["topic"] for r in self.cmd("inbox research")})
        first = self.cmd("team")
        self.assertFalse(first["target_met"])
        self.assertEqual(first["net_ledger_cents"], 0)
        self.assertEqual(first["requests"], first["replies"])
        self.assertFalse(self.cmd("pending"))
        self.db = Memory("simulation", self.db.location)
        self.assertFalse(drain(self.db))
        self.assertEqual(first, self.cmd("team"))
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_veto_and_resource_reallocation(self):
        rows = [dict(channel=ch, priority=3, cost_cents=0, in_research=True, paused=False,
                     historical_click_signal=False) for ch in ("website", "linkedin")]
        self.assertEqual(exchange.resolve(rows, 1, True, set())["selected"], "linkedin")
        self.assertEqual(exchange.resolve(rows, 1, True, {"linkedin"})["selected"], "website")
        for profit, approved in ((0, True), (1000, False), (-10, True)):
            self.assertIsNone(exchange.resolve(rows, profit, approved, set())["selected"])
        rows[0]["cost_cents"] = 1
        rows[1]["paused"] = True
        vote = exchange.resolve(rows*50, 900, True, set())
        self.assertIsNone(vote["selected"])
        self.assertEqual(len(vote["rounds"]), 2)

    def test_acknowledgement_is_private_and_never_approves(self):
        study(self.db)
        drain(self.db)
        case = self.cmd("cases")[0]
        self.assertIn("/research show", case["reason"])
        command = "seen "+case["id"]
        telegram = Mock(operator=42)
        message = {"text": "/company "+command, "chat": {"type": "private", "id": 42},
                   "from": {"id": 42, "is_bot": False}}
        supervisor.on_message(self.db, telegram, dict(message, forward_origin={}))
        self.assertEqual(self.cmd("team")["unread"], 1)
        supervisor.on_message(self.db, telegram, message)
        self.assertFalse(self.cmd(command)["external_action"])
        self.assertFalse(self.cmd("cases"))
        self.assertEqual(self.cmd("team")["unread"], 0)
        self.assertFalse(self.cmd("pending"))
        self.assertFalse(campaigns.command(self.db, "list"))
        for attempt in ("seen unknown", "inbox owner", "approve "+case["id"], "delegate spend"):
            with self.assertRaises(Refused):
                self.cmd(attempt)
        with self.assertRaises(Refused):
            with self.db.transaction() as q:
                exchange._request(q, "approve", "id", "target")
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd(command)

    def test_correction_is_requested_without_forging_new_version(self):
        study(self.db)
        company.run(self.db)
        task = studio.catalog(self.db)[0]["review_id"]
        review.record(self.db, task, "defect", "ref-defect01", "Incomplete guide")
        drain(self.db)
        self.assertEqual(self.cmd("inbox studio")[0]["answer"]["state"], "generator_required")
        self.assertEqual(len(studio.catalog(self.db)), 1)
        with patch.object(studio, "_fingerprint", return_value="b"*64):
            self.cmd("alerts on")
            drain(self.db)
            orders = [r for r in self.cmd("inbox studio") if r["topic"] == "revise"]
            self.assertEqual(len(orders), 1)
            self.assertIn(task, orders[0]["dependencies"])
            self.assertIsNone(orders[0]["answer"])
        self.assertFalse(self.cmd("pending"))
        self.assertEqual(len(studio.catalog(self.db)), 1)

    def test_same_message_after_expiry_rejects_old_turn(self):
        key = study(self.db)
        job = director.command(self.db, "research "+key)
        old = tasks.claim(self.db, "research")
        with self.db.transaction() as q:
            row = tasks._tasks(q)[job["id"]]
            row["lease_until"] = (now()-timedelta(seconds=10)).isoformat()
            tasks._save(self.db, q, row)
        self.db = Memory("simulation", self.db.location)
        self.assertEqual(company.run(self.db)["recovered"], 1)
        new = tasks.claim(self.db, "research")
        self.assertEqual(new["dispatch"], old["dispatch"])
        with self.assertRaises(Refused):
            tasks.update(self.db, old["id"], old["claim_id"], "done", "stale")
        tasks.update(self.db, new["id"], new["claim_id"], "done", "private evidence")
        self.assertEqual(self.cmd("team")["requests"], 1)
        self.assertEqual(self.cmd("team")["replies"], 1)
        self.assertNotIn("private evidence", json.dumps(self.cmd("inbox research")))

    def test_rollback_of_failed_dispatch(self):
        study(self.db)
        with patch("bodive.studio.build", side_effect=RuntimeError("private")):
            self.assertEqual(company.run(self.db)["decisions"][0]["outcome"], "retry")
        self.assertEqual(self.cmd("team")["requests"], 0)
        with patch("bodive.company.now", return_value=now()+timedelta(minutes=6)):
            self.assertEqual(company.run(self.db)["processed"], 1)
        self.assertEqual(self.cmd("team")["open_requests"], 1)
        drain(self.db)
        self.assertEqual(self.cmd("team")["open_requests"], 0)
        self.assertEqual(len(studio.catalog(self.db)), 1)

    def test_bad_route_conflict_and_cancellation(self):
        key = study(self.db)
        job = director.command(self.db, "research "+key)
        with self.assertRaises(Refused):
            with self.db.transaction() as q:
                exchange._request(q, "investigate", job["id"], "another dossier")
        with self.assertRaises(Refused):
            tasks.add(self.db, "forged", "marketing", "Override", 8, "approve",
                      binding={"role": "studio"})
        proposal = self.db.propose("expense", {}, 55)
        with self.assertRaises(Refused):
            tasks.add(self.db, "forged", "studio", "Override", 8, "approve",
                      approval=proposal["id"], binding={"role": "studio"})
        tasks.manage(self.db, job["id"], "cancel")
        self.assertEqual(self.cmd("team")["open_requests"], 0)
        self.assertEqual(self.cmd("inbox research")[0]["answer"]["state"], "cancelled")
        self.assertEqual(self.db.get(proposal["id"])["status"], "pending")
        self.assertIsNone(tasks.claim(self.db))

    def test_busy_recipient_yields_one_slot(self):
        tasks.add(self.db, "first", "research", "Investigate", 7, "Sources")
        tasks.claim(self.db, "research")
        agenda = [company._action("research", "hold", "competing", 8, "review", "r"),
                  company._action("finance", "hold", "available", 7, "review", "f")]
        with patch("bodive.company._plan", return_value=(agenda, {})), patch.object(company, "STEP_LIMIT", 1):
            result = company.run(self.db)
        self.assertEqual(result["decisions"][0]["subject"], "available")
        self.assertEqual(tasks.report(self.db, "first")["state"], "claimed")

    def test_no_viable_channel_escalates_once(self):
        study(self.db)
        drain(self.db)
        task = studio.catalog(self.db)[0]["review_id"]
        attest(self.db, task)
        with patch.object(campaigns, "_channels", return_value=[]):
            drain(self.db)
            self.assertFalse(drain(self.db))
        self.assertFalse(campaigns.command(self.db, "list"))
        self.assertFalse(self.cmd("pending"))
        self.assertEqual(sum(r["source"] == "draft" for r in self.cmd("cases")), 1)
        self.assertIsNone(self.cmd("inbox director")[0]["answer"]["selected"])
        with patch("bodive.company.now", return_value=now()+timedelta(days=1)):
            self.assertEqual(self.cmd("report day")["exchanges"]["team_case"], 2)
