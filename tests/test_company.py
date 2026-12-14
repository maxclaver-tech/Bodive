"""Isolated company scenarios. No real store, payments, model calls or Telegram."""
import json
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bodive import (campaigns, cli, daily, company, company_reports as reports, director, finance, gaming,
                    research, review, review_policy, studio, supervisor, tasks, trading)
from bodive.memory import Memory, now, Refused


def study(db, product="Weekly practice workbook", audience="Tutors"):
    key = director.plan(db, product, 1000, 200, 0)
    research.command(db, f"brief {key} digital low 1000 200 0 "
                     f"| Weekly practice | {audience} | Website | Try one change | Short drills")
    for n, kind in enumerate(("need", "need", "intent", "offer", "offer")):
        price = "EUR 1200 lacks" if kind == "offer" else ""
        research.command(db, f"source {key} {kind} {now().date()} https://site{n}.example/item {price} | Synthetic")
    return key


def attest(db, task, actor="simulation"):
    for kind in sorted(review_policy.ATTESTATIONS):
        review.record(db, task, kind, "ref-fixture-"+kind, "Isolated fixture", actor=actor)


def drain(db, limit=12):
    actions = []
    for _ in range(limit):
        result = company.run(db)
        actions.extend(result["decisions"])
        if not result["processed"]:
            return actions
    raise AssertionError("unbounded cycle")


class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")

    def cmd(self, text):
        return company.command(self.db, text)

    def test_end_to_end_postmarket_feedback_and_isolation(self):
        key = study(self.db)
        steps = drain(self.db)
        self.assertEqual([s["action"] for s in steps], ["build", "evaluate", "hold"])
        task = studio.catalog(self.db)[0]["review_id"]
        with self.db.transaction() as q:
            self.assertFalse(review._latest(q, task)["approved"])
        self.assertFalse(campaigns.command(self.db, "list"))
        attest(self.db, task)
        steps = drain(self.db)
        self.assertEqual([a["action"] for a in steps], ["evaluate", "draft"])
        draft = campaigns.command(self.db, "list")[0]
        self.assertEqual((draft["state"], draft["channel"]), ("draft", "website"))
        self.assertFalse(self.cmd("pending"))
        finance.command(self.db, f"sample {key} 1 studio p1 s1 EUR 1200")
        self.assertEqual(drain(self.db)[0]["action"], "reconcile")
        self.assertEqual(self.cmd("status")["finance"]["payouts"], 0)
        finance.command(self.db, "settle s1 1200 100 0 1100 statement01 bankline01 CONFIRMO")
        self.assertIn("learn", [d["action"] for d in drain(self.db)])
        status = self.cmd("status")
        self.assertEqual(status["finance"]["profit_cents"], 1100)
        self.assertEqual(status["last_cycle"]["weights"]["tutors"], 2)
        finance.command(self.db, "refund s1 1200 refund01 CONFIRMO")
        drain(self.db)
        self.assertEqual(self.cmd("status")["last_cycle"]["weights"]["tutors"], -3)
        second = study(self.db, "Another practice workbook", "Writers")
        for dossier in (key, second):
            research.report(self.db, dossier)
        ranked = research.rank(self.db)
        self.assertEqual(ranked[0]["dossier_id"], second)
        self.assertEqual(ranked[1]["effective_priority"], ranked[1]["priority"] - 3)
        with self.db.transaction() as q:
            self.assertIn("postmarket", review._latest(q, task)["blocks"])
            self.assertFalse(review.current_approval(q, task))
        self.assertEqual(len(campaigns.command(self.db, "list")), 1)
        self.assertEqual(self.cmd("status")["finance"]["profit_cents"], -100)
        self.assertEqual(self.cmd("status")["budget"]["spent_cents"], 0)
        self.db = Memory("simulation", self.db.location)
        drain(self.db)
        self.assertTrue(self.cmd("memory research"))
        self.assertTrue(self.cmd("memory marketing"))
        self.assertFalse(self.cmd("memory gaming"))
        with self.db.transaction() as q:
            before = q("select count(*) as n from events").fetchone()["n"]
        self.assertFalse(drain(self.db))
        with self.db.transaction() as q:
            self.assertEqual(q("select count(*) as n from events").fetchone()["n"], before)

    def test_backoff_rollback_and_circuit_breaker(self):
        study(self.db)
        start = now()
        with patch("bodive.studio.build", side_effect=RuntimeError("secret.invalid")) as build:
            self.assertEqual(company.run(self.db)["decisions"][0]["outcome"], "retry")
            self.assertFalse(tasks.report(self.db)["active"])
            self.assertFalse(company.run(self.db)["processed"])
            for minutes in (6, 18, 30, 42):
                with patch("bodive.company.now", return_value=start+timedelta(minutes=minutes)):
                    company.run(self.db)
            self.assertEqual(build.call_count, 3)
        self.assertNotIn("secret.invalid", json.dumps(self.cmd("memory")))
        self.assertEqual(self.cmd("memory studio")[0]["outcome"], "paused")
        self.assertFalse(studio.catalog(self.db))

    def test_recover_leases_without_replaying_payments(self):
        row = self.db.propose("expense", {}, 200)
        tasks.add(self.db, "money", "finance", "Receipt", 8, "Line", approval=row["id"])
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.assertIsNotNone(tasks.claim(self.db))
        self.db.claim(row["id"], {"expense"})
        self.db.operation_failed(row["id"], "Timeout")
        company.run(self.db)
        with patch("bodive.company.now", return_value=now()+timedelta(hours=3)):
            self.assertEqual(company.run(self.db)["recovered"], 1)
        self.assertEqual(self.db.get(row["id"])["status"], "claimed")
        # A new Director turn can reconcile this operation but cannot spend it twice.
        self.assertEqual(tasks.claim(self.db)["authorization"], "claimed")
        with self.assertRaises(Refused):
            self.db.claim(row["id"], {"expense"})
        self.assertEqual(self.cmd("status")["budget"]["claimed_cents"], 200)

    def test_capacity_expired_lease_limit_and_stop(self):
        for i in range(4):
            tasks.add(self.db, str(i), "research", "Item "+str(i), 5, "proof")
        for _ in range(3):
            self.assertTrue(tasks.claim(self.db))
        self.assertIsNone(tasks.claim(self.db))
        start = now()
        for i in (3, 6, 9):
            with patch("bodive.tasks.now", return_value=start+timedelta(hours=i)):
                tasks.claim(self.db, target="0")
        self.assertEqual(tasks.report(self.db, "0")["state"], "failed")
        self.db.stop("simulation")
        self.assertTrue(company.run(self.db)["stopped"])
        with self.assertRaises(Refused):
            self.cmd("alerts on")

    def test_one_build_daily_priorities_and_step_budget(self):
        for n in range(3):
            study(self.db, f"Practice workbook {n}")
        self.assertEqual(len([s for s in drain(self.db) if s["action"] == "build"]), 1)
        self.assertEqual(len(studio.catalog(self.db)), 1)
        for n in range(6):
            key = director.plan(self.db, "Missing "+str(n), 100, 50, 0)
            research.command(self.db, f"brief {key} resale low 100 50 0 | Gap | Team | Store | Why | How")
        with patch.object(company, "DAILY_LIMIT", self.cmd("status")["daily_steps"]+2):
            self.assertEqual(company.run(self.db)["processed"], 2)
            self.assertEqual(company.run(self.db)["processed"], 0)

    def test_gaming_and_trading_prepare_only(self):
        from test_gaming import scenario, audit
        key, check, instruction = scenario(self.db)
        gaming.command(self.db, check)
        row = trading.command(self.db, instruction)
        audit(self.db, key)
        steps = drain(self.db)
        self.assertEqual([s["action"] for s in steps], ["gaming", "trade"])
        self.assertEqual(tasks.report(self.db, "trade-"+row["id"])["state"], "pending")
        self.assertFalse(trading.command(self.db, "inventory")["inventory"])
        self.assertFalse(self.cmd("pending"))
        self.assertEqual(self.cmd("status")["finance"]["payouts"], 0)

        job = tasks.claim(self.db, "trading")
        trading.command(self.db, f"enter {row['id']} {job['claim_id']}")
        trading.command(self.db, f"sell {row['id']} 1100 5")
        self.assertIn("simulation", [s["action"] for s in drain(self.db)])
        self.assertEqual(self.cmd("memory gaming")[0]["action"], "simulation")
        self.assertEqual(self.cmd("status")["finance"]["profit_cents"], 0)

    def test_unmodified_discovery_has_no_repeated_notice(self):
        db, telegram = Mock(mode="live"), Mock()
        snapshot = dict(candidates=[dict(topic="Existing", signals=[], status="sampled")])
        db.get_discovery.return_value = {"snapshot": snapshot}
        with patch("bodive.discovery.discover", return_value=snapshot):
            self.assertTrue(daily.run(db, telegram))
        telegram.send.assert_not_called()

    def test_claimed_studio_job_is_not_taken_over_until_expiry(self):
        key = study(self.db)
        director.command(self.db, "research "+key)
        job = tasks.claim(self.db, "research")
        tasks.update(self.db, job["id"], job["claim_id"], "done", "References checked")
        studio.order(self.db, key)
        job = tasks.claim(self.db, "studio")
        self.assertFalse(drain(self.db))
        with self.db.transaction() as q:
            current = tasks._tasks(q)[job["id"]]
            current["lease_until"] = (now()-timedelta(seconds=1)).isoformat()
            tasks._save(self.db, q, current)
        self.assertIn("build", [row["action"] for row in drain(self.db)])
        self.assertEqual(len(studio.catalog(self.db)),1)

    def test_calendar_cash_excludes_legacy_and_pending(self):
        self.assertEqual(reports.bounds(date(2026,1,1),"month"), (date(2025,12,1), date(2026,1,1)))
        self.assertEqual(reports.bounds(date(2026,1,1),"week"), (date(2025,12,22),date(2025,12,29)))
        key = director.plan(self.db, "Practice", 500, 60, 0)
        self.db.income(777, "legacy")
        finance.command(self.db, f"sample {key} - studio p1 s1 EUR 1200")
        finance.command(self.db, "settle s1 1200 100 0 1100 statement01 bankline01 CONFIRMO")
        self.db.hosting_cost(55, "hosting01", "simulation")
        with patch("bodive.company.now", return_value=now()+timedelta(days=1)):
            self.assertEqual(len(company.run(self.db)["reports"]), 3)
            report = self.cmd("report day")
            self.assertEqual(report["cash_cents"]["profit_cents"],1045)
            self.assertEqual(report, self.cmd("report day"))
        with self.db.transaction() as q:
            self.assertEqual(q("select count(*) as n from events where name='company_report'").fetchone()["n"], 3)

    def test_private_and_pending_alerts(self):
        row = self.db.propose("expense", {"secret":"pii"}, 200)
        self.assertNotIn("pii",json.dumps(self.cmd("pending")))
        self.assertEqual(len(self.cmd("pending")),1)
        self.cmd("alerts on")
        with self.db.transaction() as q:
            budget = {"available_cents":10000}
            self.assertIn(row["id"],reports.notice(q, [], [], budget))
            self.assertIsNone(reports.notice(q, [], [], budget))
        self.assertEqual(self.db.get(row["id"])["status"],"pending")
        telegram = Mock(operator=33)
        message = {"chat":{"id":33,"type":"private"},"from":{"id":33,"is_bot":False},"text":"/company status"}
        supervisor.on_message(self.db,telegram,dict(message,forward_origin={}))
        telegram.send.assert_not_called()
        supervisor.on_message(self.db,telegram,message)
        self.assertIn("daily_steps",telegram.send.call_args.args[0])
        with patch.object(self.db, "mode","live"):
            with self.assertRaises(Refused):
                cli.execute(cli.parser().parse_args(["company","run"]), self.db, None)
        with self.assertRaises(Refused):
            self.cmd("approve "+row["id"])

    def test_research_reuses_signals(self):
        for _ in range(2):
            self.db.record_discovery(dict(collected_at=now().isoformat(),
                candidates=[dict(status="sampled", recurring=True, topic="Existing topic")]))
            drain(self.db)
        self.assertEqual(len(tasks.report(self.db)["active"]), 1)
        self.assertFalse(self.cmd("status")["research"]["market"]["used"])
