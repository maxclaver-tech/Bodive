import os
import json
import sys
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import cli, director, discovery, research, supervisor, tasks
from bodive.memory import Memory, Refused, now


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"state.db")
        self.key = director.plan(self.db, "Client profitability", 1200, 400, 0)
        self.today = now().date()

    def brief(self, model="digital", cost=350):
        return research.command(self.db, f"brief {self.key} {model} low 1000 {cost} 1301 "
                                "| Tiempo no facturado | Autónomos | Tienda | Reutilizar hoja | Medir revisiones")

    def source(self, kind, site, days=0, suffix="", note="Ejemplo de referencia"):
        date = self.today - timedelta(days=days)
        return research.command(self.db, f"source {self.key} {kind} {date} https://{site} {suffix} | {note}")

    def test_validation_idempotency_expiry_and_forecast(self):
        with self.assertRaises(Refused):
            self.source("need", "a.example")
        self.brief()
        self.brief()
        self.source("need", "a.example/pain")
        self.source("need", "a.example/pain/")
        self.source("intent", "a.example/pain")
        self.source("need", "b.example", 366)
        self.source("offer", "c.example", 31, "USD 1999 unknown")
        first = research.report(self.db, self.key)
        self.assertEqual(first["demand"]["distinct_links"], 1)
        self.assertFalse(first["demand"]["payment_verified"])
        self.assertEqual(first["estimates"]["break_even_units"], 3)
        self.assertEqual(first["estimates"]["scenarios_cents"]["5"], 1949)
        self.assertEqual(first["factors"]["price_comparison"], 0)
        self.assertEqual(len(first["reported_sources"]), 4)
        self.assertEqual(research.report(self.db, self.key), first)
        reopened = Memory("simulation", self.db.location)
        self.assertEqual(research.show(reopened, first["report_id"]), first)
        self.assertEqual(sum(r["name"] == "research_report" for r in reopened.events()), 1)
        self.assertIn("histórica", research.format_response(first))
        with self.assertRaises(Refused):
            self.brief("resale")

    def test_no_notes_from_future_or_untrusted_urls(self):
        self.brief()
        for value in ["localhost", "127.0.0.1", "demo.example:80", "x:y@demo.example",
                      "a.example/path?token=abcd", "example.org/#tag", "test.local"]:
            with self.subTest(value=value), self.assertRaises(Refused):
                self.source("need", value)
        with self.assertRaises(Refused):
            self.source("need", "demo.example", -1)
        for suffix in ["USD -1 unknown", "JPY 10 lacks", "USD 10", "EUR 100 false"]:
            with self.assertRaises(Refused):
                self.source("offer", "demo.example", suffix=suffix)
        with self.assertRaises(Refused):
            research.command(self.db, f"brief {self.key} digital low 200 3 2 | x | y | z | | v")

    def test_recurrence_trend_gap_and_director_priorities(self):
        self.brief()
        for i, age in enumerate([4, 5, 6, 90, 179]):
            self.source("need" if i else "intent", f"site{i}.example", age)
        self.source("offer", "one.example", suffix="USD 999 lacks")
        self.source("offer", "two.example", suffix="EUR 2500 lacks")
        r = research.report(self.db, self.key)
        self.assertTrue(r["underserved_hypothesis"])
        self.assertEqual(r["priority"], 9)
        self.assertEqual(r["confidence"], "medium")
        self.assertEqual(r["demand"]["trend"]["sample_direction"], "up")
        self.assertEqual(r["estimates"]["price_cents"], 1000)
        self.source("offer", "new.example", suffix="USD 500 covers")
        self.assertFalse(research.rank(self.db))
        r = research.report(self.db, self.key)
        self.assertFalse(r["underserved_hypothesis"])
        job = director.command(self.db, "research " + self.key)
        self.assertEqual(job["priority"], 8)
        self.assertEqual(job["department"], "research")
        self.assertEqual(job, director.command(self.db, "research " + self.key))
        self.assertIn(r["report_id"], job["expected"])
        self.assertEqual(job["authorized_cents"], 0)
        self.key = director.plan(self.db, "Negative margin", 1200, 400, 0)
        self.brief(cost=1000)
        self.source("need", "a.example")
        with self.assertRaises(Refused):
            director.command(self.db, "research " + self.key)
        self.assertEqual([x["priority"] for x in research.rank(self.db)], [8, 0])
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_resale_requires_supplier_and_terms_on_same_domain(self):
        self.brief("resale")
        self.source("need", "one.example")
        self.source("supplier", "vendor.example/about")
        self.source("rights", "reseller.example/terms")
        self.assertEqual(research.report(self.db, self.key)["priority"], 0)
        self.source("rights", "www.vendor.example/terms")
        r = research.report(self.db, self.key)
        self.assertEqual(r["supplier_screen"], "manual_verification_required")
        self.source("denied", "vendor.example/licence", 45)
        r = research.report(self.db, self.key)
        self.assertEqual(r["supplier_screen"], "restricted")
        self.assertEqual(r["priority"], 0)
        with self.assertRaises(Refused):
            director.command(self.db, "research " + self.key)

    def test_existing_signals_are_indirect_and_reusable(self):
        self.brief()
        rows = [dict(title=title, url=f"https://news.ycombinator.com/item?id={i}",
                     published_at=now().isoformat(), comments=1)
                for i, title in enumerate(["Ask HN: How do you track profitability?",
                                           "How to calculate hourly rate?", "Show HN: pricing calculator"])]
        self.db.record_community(self.key, dict(source="HN", query="profitability",
                                               collected_at=now().isoformat(), observations=rows))
        self.db.record_competition(self.key, dict(source="books", query="guide", collected_at=now().isoformat(),
                                                 observations=[dict(title="Guide", url="https://books.example",
                                                                    price_cents=450)]))
        self.db.market_observation(self.key, "purchase", "https://store.example", "claimed", "test")
        r = research.report(self.db, self.key)
        self.assertEqual(len(r["observed"]["discussions"]["clusters"]["margin"]), 2)
        self.assertTrue(r["demand"]["recurring_discussion_hint"])
        self.assertEqual(r["priority"], 1)
        self.assertEqual(r["confidence"], "low")
        self.assertFalse(r["demand"]["payment_verified"])
        self.assertIn("4.50 EUR", research.format_response(r))

    def test_quota_adjustments_stop_and_partial_daily(self):
        self.db.research_slot("market", 2)
        director.command(self.db, "limits 1 0 2")
        self.assertEqual(self.db.research_status()["market"]["remaining"], 0)
        with self.assertRaises(Refused):
            self.db.research_slot("catalog")
        with patch("bodive.community.search", return_value={"observations": []}) as search:
            snap = discovery.discover(self.db, Mock(), "daily")
            self.assertEqual(search.call_count, 2)
            self.assertEqual(len(snap["candidates"]), 2)
        for text in ["31 0 0", "0 21 0", "0 0 5", "-1 2 3"]:
            with self.assertRaises(Refused):
                director.command(self.db, "limits " + text)
        self.db.daily_setting(True)
        director.command(self.db, "limits 0 0 0")
        self.assertFalse(self.db.claim_daily_discovery())
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            director.command(self.db, "limits 30 20 4")
        with self.assertRaises(Refused):
            self.brief()

    def test_discovery_cache_and_owner_only(self):
        with patch("bodive.community.search", return_value={"observations": []}) as search:
            first = discovery.manual(self.db, Mock())
            self.assertEqual(discovery.manual(self.db, Mock()), first)
            self.assertEqual(search.call_count, 4)
        telegram = Mock(operator=42)
        message = {"text": "/director limits 1 1 1", "chat": {"type": "private", "id": 42},
                   "from": {"id": 41, "is_bot": False}}
        supervisor.on_message(self.db, telegram, message)
        telegram.send.assert_not_called()
        self.assertEqual(self.db.research_status()["market"]["limit"], 30)
        message["from"]["id"] = 42
        supervisor.on_message(self.db, telegram, message)
        self.assertEqual(self.db.research_status()["market"]["limit"], 1)
        self.brief()
        supervisor.on_message(self.db, telegram, {**message, "text": "/research report " + self.key})
        self.assertIn("sin autorización", telegram.send.call_args.args[0])
        telegram.http.request.assert_not_called()

    def test_cli_reports_and_live_guard(self):
        self.brief()
        env = dict(os.environ, BODIVE_MODE="simulation", BODIVE_STATE_PATH=str(self.db.location))
        data = subprocess.check_output([sys.executable, "-m", "bodive.cli", "research", "report", self.key], env=env)
        self.assertEqual(json.loads(data)["priority"], 0)
        args = cli.parser().parse_args(["research", "brief"])
        with self.assertRaises(Refused):
            cli.execute(args, Memory("live", "unused"), None)
