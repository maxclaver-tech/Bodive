"""Gaming uses synthetic evidence only, without credentials or network operations."""
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bodive import cli, director, gaming, research, review, review_policy, studio, supervisor, tasks, trading
from bodive.memory import Memory, now, Refused
from test_trading import fixture


def scenario(db, category="key"):
    topic = "Steam game key" if category == "key" else "Drawing for a game"
    key, instruction = fixture(db, product=topic)
    terms = "key steam" if category == "key" else category+" direct"
    origin = "publisher_retail" if category == "key" else "licensor"
    check = (f"check {key} {terms} {now().date()} EU {origin} https://seller.example/terms "
             "ref-publisher01 | One transfer in EU on licensed portal")
    return key, check, instruction.replace("resource https", gaming.CATEGORIES[category]+" https")


def own(db):
    key = director.plan(db, "Game credits practice workbook", 500, 100, 0)
    research.command(db, f"brief {key} digital low 500 100 0 "
                     "| Track attribution | Developers | itch.io | Credits workflow | Check sources locally")
    for site, kind in (("one", "need"), ("two", "need"), ("three", "intent"), ("four", "offer")):
        price = "EUR 700 unknown" if kind == "offer" else ""
        research.command(db, f"source {key} {kind} {now().date()} https://{site}.example/help {price} | Fixture")
    return key, f"check {key} dev itch {now().date()} EU original own ref-original01 | Original workbook"


def audit(db, key, actor="simulation", omit=()):
    task = "audit-gaming-"+key
    job = tasks.claim(db, "review")
    view = gaming.command(db, "show "+key, actor)
    checks = review_policy.ATTESTATIONS | review_policy.DOMAIN["gaming"] | set(view["gaming"]["checks"])
    for kind in sorted(checks-set(omit)):
        review.record(db, task, kind, "ref-fixture-"+kind, "Synthetic only "+kind, actor=actor)
    return review.run(db, task, job["claim_id"] if job else None, actor=actor)


def propose(db, key, actor="simulation"):
    director.command(db, "gaming "+key)
    claim = tasks.claim(db, "gaming")
    return gaming.command(db, "propose "+key+" "+claim["claim_id"], actor)


class GamingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"gaming.db")
        self.key, self.check, self.quote = scenario(self.db)

    def cmd(self, text):
        return gaming.command(self.db, text)

    def test_denied_categories_origins_channels_and_dates(self):
        for src, dst in (("key steam", "account steam"), ("key steam", "key itch"),
                         ("key steam", "art unknown"), ("publisher_retail", "unknown"),
                         ("publisher_retail", "broker"), ("seller.example", "other.example"),
                         ("One transfer", "Beta"), ("One transfer", "Press"),
                         ("One transfer", "Steam Playtest"), ("One transfer", "stolen"),
                         ("One transfer", "cuenta de Steam"), ("One transfer", "account"),
                         ("One transfer", "itch.io"), ("One transfer", "Xbox"), ("ref-publisher01", "missing"),
                         (str(now().date()), str(now().date()-timedelta(days=7))),
                         (str(now().date()), str(now().date()+timedelta(days=1)))):
            with self.subTest(dst=dst), self.assertRaises(Refused):
                self.cmd(self.check.replace(src, dst))
        with self.assertRaises(Refused):
            trading.command(self.db, self.quote)
        with self.assertRaises(Refused):
            trading.command(self.db, self.quote.replace("One transfer", "Steam account"))
        self.assertEqual(self.db.report()["committed_cents"], 0)

    def test_retail_requires_full_checks_matching_terms_and_director(self):
        profile = self.cmd(self.check)
        self.assertEqual(self.cmd(self.check), profile)
        for src, dst in (("license", "resource"), ("One transfer", "Multiple"), ("explicit", "unknown")):
            with self.assertRaises(Refused):
                trading.command(self.db, self.quote.replace(src, dst))
        row = trading.command(self.db, self.quote)
        self.assertEqual(row["gaming"], profile["id"])
        held = audit(self.db, self.key, omit={"retail", "provenance"})
        self.assertFalse(held["approved"])
        self.assertEqual(held["missing_domain_checks"], ["provenance", "retail"])
        with self.assertRaises(Refused):
            director.command(self.db, "gaming "+self.key)
        result = audit(self.db, self.key)
        self.assertTrue(result["approved"])
        self.assertIn("steam", review.summary(result))
        with self.assertRaises(Refused):
            trading.propose(self.db, row["id"])
        job = director.command(self.db, "gaming "+self.key)
        turn = tasks.claim(self.db, "gaming")["claim_id"]
        with self.assertRaises(Refused):
            tasks.update(self.db, job["id"], turn, "done", result["id"])
        with self.assertRaises(Refused):
            self.cmd("propose "+self.key+" invalid")
        self.assertIsNone(self.cmd("show "+self.key)["proposal"])
        proposal = self.cmd("propose "+self.key+" "+turn)
        self.assertEqual(proposal, self.cmd("propose "+self.key+" "+turn))
        self.assertEqual(proposal["economics"]["net_cents"], 400)
        self.assertFalse(proposal["publication_authorized"])
        self.assertIn("trend", proposal["demand"])
        self.assertEqual(proposal["next_step"], "trading")

    def test_fees_and_territory_invalidate_approval(self):
        self.cmd(self.check)
        quote = trading.command(self.db, self.quote)
        self.assertTrue(audit(self.db, self.key)["approved"])
        propose(self.db, self.key)
        trading.command(self.db, self.quote.replace("1000 30", "1200 30"))
        with self.assertRaises(Refused):
            trading.propose(self.db, quote["id"])
        self.assertFalse(self.cmd("show "+self.key)["approved"])
        self.cmd(self.check.replace(" EU ", " US "))
        self.assertIn("rights", review.run(self.db, quote["review_task"])["blocks"])

    def test_licensor_inventory_cannot_be_sold_after_revocation(self):
        key, check, instruction = scenario(self.db, category="audio")
        self.cmd(check)
        row = trading.command(self.db, instruction)
        self.assertTrue(audit(self.db, key)["approved"])
        propose(self.db, key)
        trading.propose(self.db, row["id"])
        turn = tasks.claim(self.db, "trading")["claim_id"]
        trading.command(self.db, f"enter {row['id']} {turn}")
        self.cmd(f"revoke {key} ref-revoke01 | Publisher withdrew permission")
        with self.assertRaises(Refused):
            self.cmd(check)
        with self.assertRaises(Refused):
            trading.command(self.db, f"sell {row['id']} 1100 5")
        loss = trading.command(self.db, f"writeoff {row['id']} 7")
        self.assertEqual(loss["net_cents"], -650)

    def test_own_to_studio_and_expiry(self):
        key, check = own(self.db)
        self.cmd(check)
        director.command(self.db, "research "+key)
        job = tasks.claim(self.db, "research")
        tasks.update(self.db, job["id"], job["claim_id"], "done", "Synthetic evidence")
        with self.assertRaises(Refused):
            studio.order(self.db, key)
        self.assertTrue(audit(self.db, key)["approved"])
        proposal = propose(self.db, key)
        self.assertEqual(proposal["comparison_cents"], {"EUR":[700]})
        self.assertEqual(proposal["next_step"], "studio")
        director.command(self.db, "studio "+key)
        job = tasks.claim(self.db, "studio")
        args = (self.db, job["id"], job["claim_id"])
        with patch("bodive.gaming.now", return_value=now()+timedelta(days=7)):
            with self.assertRaises(Refused):
                studio.prototype(*args)
        studio.prototype(*args)
        product = studio.build(*args)
        self.assertFalse(product["approved"])
        self.assertFalse(product["published"])
        final = tasks.claim(self.db, "review")
        for kind in sorted(review_policy.ATTESTATIONS):
            review.record(self.db, final["id"], kind, "ref-fixture-"+kind, "Synthetic only "+kind)
        self.assertTrue(review.run(self.db, final["id"], final["claim_id"])["approved"])
        with self.db.transaction() as q:
            self.assertTrue(review.current_approval(q, final["id"]))
        self.cmd(f"revoke {key} ref-revoke01 | Terms changed")
        with self.db.transaction() as q:
            self.assertFalse(review.current_approval(q, final["id"]))

    def test_platform_terms_or_new_risk_block_handoff(self):
        key, check = own(self.db)
        self.cmd(check)
        self.assertEqual(self.cmd("rank")[0]["dossier_id"], key)
        audit(self.db, key)
        with patch.dict(gaming.RULES, itch=["https://itch.io/new-terms"]):
            self.assertFalse(self.cmd("show "+key)["approved"])
            self.assertFalse(self.cmd("rank"))
        research.command(self.db, f"source {key} risk {now().date()} https://user.example/risk | Fraud alert")
        with self.assertRaises(Refused):
            self.cmd(check)
        with self.assertRaises(Refused):
            director.command(self.db, "gaming "+key)

    def test_redistribution_must_be_explicit(self):
        for kind in ("asset", "community", "dev", "player", "art"):
            key, check, instruction = scenario(self.db, kind)
            self.cmd(check)
            trading.command(self.db, instruction)
            result = audit(self.db, key, omit={"redistribution"})
            self.assertFalse(result["approved"])
            self.assertIn("redistribution", result["missing_domain_checks"])

    def test_private_cli_and_no_operations(self):
        for action in ("buy", "sell", "publish", "send"):
            with self.assertRaises(Refused):
                self.cmd(action+" "+self.key)
        telegram = Mock(operator=33)
        message = {"chat": {"type": "private", "id": 33}, "from": {"id": 33, "is_bot": False},
                   "text": "/gaming rules"}
        supervisor.on_message(self.db, telegram, dict(message, forward_origin={}))
        telegram.send.assert_not_called()
        supervisor.on_message(self.db, telegram, message)
        self.assertIn("SIMULACIÓN", telegram.send.call_args.args[0])
        telegram.http.request.assert_not_called()
        args = cli.parser().parse_args(["gaming", "rules"])
        self.assertIn("steam", cli.execute(args, self.db, None)["platforms"])
        with patch.object(self.db, "mode", "live"), self.assertRaises(Refused):
            cli.execute(args, self.db, None)
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd(self.check)
