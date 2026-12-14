"""Isolated commercial signals. Public library is a fixed, non-live reference."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

from test_company import attest, drain, study
from test_gaming import own
from test_trading import fixture

from bodive import (
    company,
    director,
    finance,
    gaming,
    intelligence,
    research,
    studio,
    trading,
)
from bodive.memory import Memory, Refused, now


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name) / "test.sqlite")
        self.key = director.plan(self.db, "Client profitability", 1200, 350, 50)
        self.cmd(f"brief {self.key} digital low 1200 350 50 | Time | Teams | Store | Yield | Revisions")
        self.today = now().date()

    def cmd(self, text):
        return research.command(self.db, text)

    def report(self):
        return self.cmd("intel " + self.key)

    def source(self, kind, site, days=0, fields=""):
        self.cmd(f"source {self.key} {kind} {self.today - timedelta(days=days)} https://{site} {fields} | Test")

    def signal(self, kind, site, days=0, region="US", name="freelance", value="-"):
        return self.cmd(
            f"signal {self.key} {kind} {self.today - timedelta(days=days)} {region} "
            f"{name} {value} https://{site} | Test"
        )

    def test_source_controls_and_stop(self):
        for kind, value in [
            ("segment", "-"),
            ("unknown", "-"),
            ("population", "0"),
            ("technology", "-"),
            ("monthly", "NaN"),
            ("channel", "x"),
        ]:
            with self.assertRaises(Refused):
                self.signal(kind, "a.example", value=value)
        for link in ("a.example/?token=foo", "a.internal", "127.0.0.1"):
            with self.assertRaises(Refused):
                self.signal("channel", link)
        for days in (-1, 0):
            with self.assertRaises(Refused):
                self.signal("monthly", "a.example", days, value="2")
        key = director.plan(self.db, "Other", 100, 0, 0)
        with self.assertRaises(Refused):
            self.cmd(f"signal {key} barrier {self.today} US depth - https://x.example | Empty")
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.signal("barrier", "x.example")

    def test_emergence_requires_baseline_and_independent_intent(self):
        for i in range(4):
            self.source("intent" if not i else "need", f"site{i}.example", i)
        self.assertNotIn("emerging", self.report()["market"]["alerts"])
        for i in (100, 135):
            self.source("need", f"old{i}.example", i)
        row = self.report()
        self.assertTrue(row["market"]["emerging"])
        self.assertEqual(row["market"]["trend"]["sample_direction"], "up")
        self.source("offer", "site0.example/store", fields="EUR 900 covers")
        self.assertFalse(self.report()["market"]["emerging"])

    def test_prices_currencies_expiry_and_alert_dedup(self):
        self.source("offer", "first.example", 10, "EUR 1000 covers")
        self.source("offer", "first.example", 2, "EUR 850 covers")
        self.source("offer", "second.example", 10, "GBP 1000 covers")
        self.source("offer", "second.example", 0, "USD 1250 covers")
        self.source("offer", "third.example", 0, "EUR 1800 covers")
        self.source("offer", "old.example", 31, "EUR 10 unknown")
        market = self.report()["market"]
        self.assertEqual(market["prices"], {"EUR": [850, 1800], "USD": [1250]})
        self.assertTrue(market["saturation_risk"])
        self.assertEqual(len(market["price_changes"]), 1)
        self.assertEqual(len(market["refresh"]), 1)
        self.assertEqual(set(market["alerts"]), {"price", "overlap"})
        self.assertEqual(company.command(self.db, "portfolio " + self.key)["market"]["shift"], -2)
        drain(self.db)
        self.source("need", "new.example")
        drain(self.db)
        cases = company.command(self.db, "cases")
        self.assertEqual(len([r for r in cases if r["source"] == "market_alert"]), 1)
        self.assertIn("/research intel", cases[0]["reason"])
        self.assertFalse(company.command(self.db, "pending"))

    def test_segment_and_size_are_hypotheses(self):
        for kind, site in [("intent", "a.example"), ("need", "b.example")]:
            self.source(kind, site)
            self.signal("segment", site)
        with self.assertRaises(Refused):
            self.signal("segment", "a.example", region="ES")
        self.signal("population", "stats.example", value="11900000")
        self.signal("channel", "store.example", name="store")
        self.signal("barrier", "portal.example", name="license")
        row = self.report()
        market = row["market"]
        self.assertTrue(market["segments"][0]["geographic_lead"])
        self.assertEqual(market["sizes"][0]["hypothetical_reachable"], [1190, 11900])
        self.assertEqual(market["channels"], ["store"])
        self.assertTrue(market["barriers"])
        self.assertEqual(row["finance"]["payouts"], 0)
        self.assertEqual(row["confidence"], "low")
        self.assertIn("Hipótesis", research.format_response(row))

    def test_seasonality_requires_two_complete_periods(self):
        for offset in range(1, 25):
            year, month = divmod(self.today.year * 12 + self.today.month - 1 - offset, 12)
            day = date(year, month + 1, 1)
            if offset == 24:
                self.assertFalse(self.report()["market"]["seasonality"][0]["complete"])
            self.signal("monthly", "stats.example", (self.today - day).days, value="80" if month == 9 else "10")
        self.assertEqual(self.report()["market"]["seasonality"][0]["recurring_peaks"], [10])
        with self.assertRaises(Refused):
            self.signal("monthly", "other.example", (self.today - day).days, value="9")

    def test_version_history_idempotent_archive_no_network(self):
        self.signal("technology", "tool.example", 4, value="2.1")
        previous = self.report()
        self.signal("technology", "tool.example", value="2.2")
        self.assertIn("ya registrada", self.signal("technology", "tool.example", value="2.2"))
        self.db = Memory("simulation", self.db.location)
        client = Mock()
        item = research.command(self.db, "intel " + self.key, client)
        self.assertIn("technology", item["market"]["alerts"])
        self.assertFalse(client.mock_calls)
        self.assertEqual(self.cmd("archive " + previous["fingerprint"]), previous)
        self.assertEqual(item, self.report())
        with self.db.transaction() as q:
            self.assertEqual(len(finance._events(q, "research_intel")), 2)
        self.assertFalse(self.db.report()["committed_cents"])

    def test_three_routes_rank_and_resale_restrictions(self):
        studio_id = study(self.db)
        trade, instruction = fixture(self.db)
        trading.command(self.db, instruction)
        game, check = own(self.db)
        gaming.command(self.db, check)
        self.assertTrue(self.cmd("intel " + trade)["suppliers"])
        self.cmd(f"source {trade} denied {self.today} https://seller.example/block | Restricted")
        keys = " ".join([studio_id, trade, game])
        items = self.cmd("compare " + keys)["opportunities"]
        self.assertEqual({i["department"] for i in items}, {"studio", "trading", "gaming"})
        self.assertEqual((items[-1]["priority"], items[-1]["dossier_id"]), (0, trade))
        self.assertFalse(studio.catalog(self.db))
        for selection in (trade, trade + " " + trade, keys + " " + keys):
            with self.assertRaises(Refused):
                self.cmd("compare " + selection)

    def test_funnel_and_cash_not_confused(self):
        key = study(self.db)
        drain(self.db)
        attest(self.db, studio.catalog(self.db)[0]["review_id"])
        drain(self.db)
        row = self.cmd("intel " + key)
        self.assertEqual(row["behavior"][0]["channel"], "website")
        self.assertIsNone(row["behavior"][0]["funnel"])
        finance.command(self.db, f"sample {key} 1 studio p1 s1 EUR 1200")
        self.assertEqual(self.cmd("intel " + key)["finance"]["payouts"], 0)
        finance.command(self.db, "settle s1 1200 100 0 1100 statement01 bankline01 CONFIRMO")
        item = self.cmd("intel " + key)
        self.assertEqual(item["finance"]["ledger_cents"], 1100)
        self.assertNotEqual(item["niche"], "positive_ledger_sample")
        self.assertFalse(item["behavior"][0]["matched_retained"])

    def test_pulse_reuses_older_topic_and_rejects_repeated_urls(self):
        def batch(days, topic, urls):
            row = dict(
                topic=topic,
                justification="Known pain",
                status="sampled",
                recurring=True,
                potential_problems={"scope": urls},
                signals=[dict(url=u) for u in urls],
            )
            self.db.record_discovery(
                dict(collected_at=(now() - timedelta(days=days)).isoformat(), candidates=[row])
            )

        batch(3, "Margin", ["a"])
        batch(2, "Other", ["b", "c"])
        batch(0, "Margin", ["b", "c", "a"])
        data = self.cmd("pulse")
        self.assertEqual(data["leads"][0]["urls"], ["b", "c"])
        self.assertEqual(len([r for r in drain(self.db) if r["action"] == "market_alert"]), 1)
        batch(0, "Margin", ["a", "b", "c"])
        self.assertFalse(self.cmd("pulse")["leads"])
        self.assertFalse(drain(self.db))

    def test_archive_pagination_and_private_access(self):
        from bodive import supervisor

        row = self.report()
        instruction = "archive " + row["fingerprint"]
        one = self.cmd(instruction + " 1")
        self.assertLess(len(one), 1500)
        self.assertIn(instruction + " 2", one)
        with self.assertRaises(Refused):
            self.cmd(instruction + " 900")
        bot = Mock(operator=42)
        message = {
            "text": "/research " + instruction,
            "chat": {"type": "private", "id": 42},
            "from": {"id": 42, "is_bot": False},
        }
        supervisor.on_message(self.db, bot, dict(message, forward_origin={}))
        bot.send.assert_not_called()
        supervisor.on_message(self.db, bot, message)
        bot.send.assert_called_once_with(one)

    def test_fixed_public_pilot_and_age(self):
        cutoff = date(2026, 12, 14)

        def run(team, day=cutoff):
            data = self.cmd("library " + team)
            return intelligence.reference_card(
                {
                    k: v
                    for k, v in data.items()
                    if k
                    in (
                        "product",
                        "checked",
                        "sources",
                        "confidence",
                        "decision",
                        "relevance",
                        "limitations",
                        "hypothesis",
                    )
                },
                team,
                day,
            )

        self.assertEqual(run("studio")["prices"], {"$": [999, 1900]})
        self.assertEqual(run("trading")["supplier_screen"], "restricted")
        self.assertEqual(run("gaming")["prices"], {"USD": [1200], "EUR": [700]})
        self.assertFalse(run("studio", cutoff + timedelta(days=31))["prices"])
        self.assertEqual(len(run("studio", cutoff + timedelta(days=31))["refresh"]), 2)

    def test_library_read_only(self):
        self.assertEqual(set(self.cmd("library")["research"]), {"studio", "trading", "gaming"})
        for group in ("studio", "trading", "gaming"):
            item = self.cmd("library " + group)
            self.assertTrue(item["confidence"] and item["decision"] and item["limitations"])
            for source in item["sources"]:
                research._url(source["url"])
                self.assertLessEqual(source["observed"], item["checked"])
        self.assertFalse(company.command(self.db, "pending"))
        self.assertFalse(studio.catalog(self.db))
