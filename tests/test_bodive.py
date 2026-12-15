import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import cli, director, finance, supervisor, tasks
from bodive.connectors import Claude, GitHubResearch
from bodive.memory import Memory, Refused


class MemoryContract:
    def approve(self, row):
        self.memory.decide(row["id"], row["digest"], True, "telegram:42")

    def test_shop_read_only_sync(self):
        from bodive import shop, store_watch
        telegram = Mock()
        legacy = dict(id="p1", name="Test", published=True, price=dict(currency="USD", minor=1200))
        with self.memory.transaction() as query:
            self.memory.audit(query, "store_watch_snapshot",
                              snapshot=dict(limited=False, returned=1, rows=[legacy]))
        telegram.http.request.side_effect = [
            {"success": True, "products": [{"id": "p1", "name": "Test", "published": True,
                                           "currency": "USD", "price": 1200, "files": []}]},
            {"success": True, "sales": []}]
        with patch.dict(os.environ, GUMROAD_ACCESS_TOKEN="fixture"):
            result = store_watch.run(self.memory, telegram)
            self.assertEqual(result, self.memory.mode == "live")
            self.assertFalse(store_watch.run(self.memory, telegram, manual=True))
        if result:
            self.assertEqual(telegram.http.request.call_count, 2)
            summary = shop.report(self.memory)
            self.assertEqual(summary["sales_status"], "complete")
            self.assertEqual(summary["sales"]["observed"], 0)
            self.assertTrue(summary["alerts"])
            check = shop.command(self.memory, telegram, "checkrefund fixture-sale")
            self.assertEqual(check, shop.command(self.memory, telegram, "checkrefund fixture-sale"))
            self.assertNotIn("fixture-sale", check)
            self.assertTrue(all("method" not in c.kwargs for c in telegram.http.request.call_args_list))
        else:
            telegram.http.request.assert_not_called()

    def test_resume_sales_after_catalog_interruption(self):
        from bodive import shop, store_watch
        from bodive.memory import now
        from datetime import timedelta
        with self.memory.transaction() as query:
            self.memory.audit(query, "store_sync_attempt")
            self.memory.audit(query, "store_watch_outcome", status="correcto")
        with patch("bodive.store_watch.now", return_value=now()+timedelta(minutes=3)):
            store_watch.setting(self.memory, False)
            self.assertFalse(store_watch.claim(self.memory))
            store_watch.setting(self.memory, True)
            if self.memory.mode == "live":
                telegram = Mock()
                telegram.http.request.return_value = {"success": True, "sales": []}
                with patch.dict(os.environ, GUMROAD_ACCESS_TOKEN="fixture"):
                    self.assertTrue(store_watch.run(self.memory, telegram))
                telegram.http.request.assert_called_once()
                self.assertEqual(telegram.http.request.call_args.args[1], "https://api.gumroad.com/v2/sales")
                self.assertEqual(shop.report(self.memory)["sales_status"], "complete")
            else:
                self.assertEqual(store_watch.claim(self.memory), "sales")
            self.assertFalse(store_watch.claim(self.memory))

    def test_concurrent_delegation_has_one_delivery_and_one_reply(self):
        from bodive import company
        from test_company import study
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        key = study(self.memory)
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(lambda _: director.command(self.memory, "research "+key), range(2))
            self.assertEqual(one["dispatch"], two["dispatch"])
            claims = list(pool.map(lambda _: tasks.claim(self.memory, "research"), range(2)))
        self.assertEqual(sum(bool(v) for v in claims), 1)
        turn = next(v for v in claims if v)
        tasks.update(self.memory, turn["id"], turn["claim_id"], "done", "test")
        with self.assertRaises(Refused):
            tasks.update(self.memory, turn["id"], turn["claim_id"], "done", "repeat")
        summary = company.command(self.memory, "team", actor)
        self.assertEqual((summary["requests"], summary["replies"], summary["open_requests"]), (1, 1, 0))

    def test_shared_goal_across_both_business_lines(self):
        from bodive import company
        from test_exchange import pilot
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        pilot(self.memory, actor)
        metrics = company.command(self.memory, "team", actor)
        self.assertEqual(metrics["open_requests"], 0)
        self.assertFalse(metrics["target_met"])
        self.assertTrue(company.command(self.memory, "cases", actor))
        with self.memory.transaction() as q:
            self.assertEqual(q("select count(*) as n from approvals").fetchone()["n"], 0)
            self.assertEqual(q("select count(*) as n from ledger").fetchone()["n"], 0)

    def test_intelligence_single_snapshot_and_alert(self):
        from bodive import company, research
        from bodive.memory import now
        from test_company import study, drain
        key = study(self.memory)
        instruction = f"signal {key} barrier {now().date()} ZZ compliance - https://portal.example/terms | Review terms"
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: research.command(self.memory, instruction), range(2)))
            reports = list(pool.map(lambda _: research.command(self.memory, "intel "+key), range(2)))
        self.assertEqual(reports[0], reports[1])
        self.assertEqual(reports[0]["market"]["shift"], -2)
        drain(self.memory)
        with self.memory.transaction() as q:
            for name in ("research_intel", "research_signal"):
                self.assertEqual(len(finance._events(q, name)), 1)
            alerts = [r for r in finance._events(q, "team_case") if r["source"] == "market_alert"]
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]["authorized_cents"], 0)
            self.assertEqual(q("select count(*) as n from approvals").fetchone()["n"], 0)

    def test_strategy_competition_and_reassignment(self):
        from bodive import company, studio
        from test_strategy import project
        from test_company import study, drain
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        first = project(self.memory, "Practice A", 3000, 100)
        second = project(self.memory, "Practice B", 2000, 100)
        study(self.memory)
        def command(text):
            return company.command(self.memory, text, actor)
        self.assertEqual(command("portfolio")["projects"][0]["dossier_id"], first)
        command("cancel "+first+" 0 CONFIRMO")
        with ThreadPoolExecutor(2) as pool:
            batches = list(pool.map(lambda _: company.run(self.memory), range(2)))
        builds = [r for batch in batches for r in batch["decisions"] if r["action"] == "build"]
        self.assertEqual([r["subject"] for r in builds], [second])
        drain(self.memory)
        self.assertEqual(len(studio.catalog(self.memory)), 1)
        self.assertIn("aplazado", command("board"))
        self.assertFalse(command("pending"))
        self.assertEqual(self.memory.report()["committed_cents"], 0)

    def test_company_single_delivery_under_concurrent_cycles(self):
        from bodive import campaigns, company, studio
        from test_company import study, attest, drain
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        study(self.memory)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: company.run(self.memory), range(2)))
        drain(self.memory)
        catalog = studio.catalog(self.memory)
        self.assertEqual(len(catalog), 1)
        attest(self.memory, catalog[0]["review_id"], actor)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: company.run(self.memory), range(2)))
        drain(self.memory)
        drafts = campaigns.command(self.memory, "list", actor)
        self.assertEqual([r["state"] for r in drafts], ["draft"])
        self.assertEqual(self.memory.report()["committed_cents"], 0)
        with self.memory.transaction() as q:
            self.assertEqual(q("select count(*) as n from approvals").fetchone()["n"], 0)
            self.assertEqual(q("select count(*) as n from events where name='company_report'").fetchone()["n"], 3)
        alerts = Mock()
        company.command(self.memory, "alerts on", actor)
        approval = self.memory.propose("expense", {}, 200)
        company.run(self.memory, alerts)
        company.run(self.memory, alerts)
        if self.memory.mode == "live":
            alerts.send.assert_called_once()
            self.assertIn(approval["id"], alerts.send.call_args.args[0])
        else:
            alerts.send.assert_not_called()
        self.assertEqual(self.memory.get(approval["id"])["status"], "pending")

    def test_gaming_joint_review_single_proposal(self):
        from bodive import gaming, trading
        from test_gaming import scenario, audit
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        key, check, instruction = scenario(self.memory)

        def run(command):
            return gaming.command(self.memory, command, actor)

        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(run, [check]*2)
            self.assertEqual(one, two)
            row = trading.command(self.memory, instruction, actor)
            self.assertTrue(audit(self.memory, key, actor)["approved"])
            director.command(self.memory, "gaming "+key)
            turn = tasks.claim(self.memory, "gaming")["claim_id"]
            one, two = pool.map(run, [f"propose {key} {turn}"]*2)
            self.assertEqual(one, two)
        director.command(self.memory, "trading "+row["id"])
        turn = tasks.claim(self.memory, "trading")["claim_id"]
        trading.command(self.memory, f"enter {row['id']} {turn}", actor)
        result = trading.command(self.memory, f"sell {row['id']} 1000 3", actor)
        self.assertEqual(result["net_cents"], 220)
        self.assertFalse(result["booked"])
        self.assertEqual(self.memory.report()["committed_cents"], 0)
        with self.memory.transaction() as q:
            self.assertEqual(q("select count(*) as n from events where name='gaming_proposal'").fetchone()["n"], 1)
            self.assertEqual(q("select count(*) as n from ledger").fetchone()["n"], 0)

    def test_resale_atomic_and_isolated(self):
        from bodive import trading, review
        from test_trading import fixture, audit
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        _, instruction = fixture(self.memory)

        def attempt(command):
            try:
                return trading.command(self.memory, command, actor)
            except Refused:
                return None

        with ThreadPoolExecutor(2) as pool:
            row, duplicate = pool.map(attempt, [instruction]*2)
            self.assertEqual(row, duplicate)
            verdict = audit(self.memory, row["review_task"], actor=actor)
            self.assertTrue(verdict["approved"])
            self.assertIn(row["id"], review.summary(verdict))
            director.command(self.memory, "trading "+row["id"])
            job = tasks.claim(self.memory, "trading")
            for command in (f"enter {row['id']} {job['claim_id']}", f"sell {row['id']} 1100 9"):
                self.assertEqual(sum(bool(x) for x in pool.map(attempt, [command]*2)), 1)
        self.assertEqual(attempt("results")["net_cents"], 310)
        self.assertEqual(attempt("portfolio")["remaining_cents"], 9350)
        self.assertEqual(attempt("trace "+row["id"])["lot"]["quote_digest"], row["digest"])
        self.assertFalse(attempt("analyze "+row["id"])["simulation_eligible"])
        self.assertEqual(self.memory.report()["committed_cents"], 0)
        with self.memory.transaction() as q:
            self.assertEqual(q("select count(*) as n from approvals").fetchone()["n"], 0)
            self.assertEqual(q("select count(*) as n from ledger").fetchone()["n"], 0)

    def test_marketing_practice_pilot(self):
        from bodive import campaigns, research, review, review_policy, studio
        from bodive.memory import now
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        key = director.plan(self.memory, "Practice workbook", 900, 200, 0)
        research.command(self.memory, f"brief {key} digital low 900 200 500 "
                         "| Compare two methods | Tutors | Website | Test learning | Short drills")
        for site, kind in (("one","need"), ("two","need"), ("three","intent")):
            research.command(self.memory, f"source {key} {kind} {now().date()} https://{site}.example/help | Fixture")
        director.command(self.memory, "research " + key)
        r = tasks.claim(self.memory, "research")
        tasks.update(self.memory, r["id"], r["claim_id"], "done", "References checked")
        studio.order(self.memory, key)
        j = tasks.claim(self.memory, "studio")
        args = (self.memory, j["id"], j["claim_id"])
        studio.prototype(*args)
        studio.build(*args)
        job = tasks.claim(self.memory, "review")
        for kind in sorted(review_policy.ATTESTATIONS):
            review.record(self.memory, job["id"], kind, "ref-fixture-"+kind, "Isolated fixture", actor=actor)
        blocked = review.run(self.memory, job["id"], job["claim_id"], actor=actor)
        self.assertIn("sources", blocked["blocks"])
        self.assertFalse(blocked["approved"])
        research.command(self.memory, f"source {key} offer {now().date()} "
                         "https://four.example/offer EUR 900 lacks | Synthetic comparison")
        for kind in sorted(review_policy.ATTESTATIONS):
            review.record(self.memory, job["id"], kind, "ref-current-"+kind, "Updated fixture", actor=actor)
        self.assertTrue(review.run(self.memory, job["id"], job["claim_id"], actor=actor)["approved"])
        instruction = f"plan {job['id']} website example"
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(lambda _: campaigns.command(self.memory, instruction, actor), range(2))
        self.assertEqual(one, two)
        view = campaigns.command(self.memory, "show " + one["id"], actor)
        self.assertEqual(view["audience"], "Tutors")
        self.assertIn("Markdown", view["copy"])
        brief = campaigns.command(self.memory, "brief "+job["id"], actor)
        self.assertEqual(brief["hypothetical_price"]["position"], "within")
        self.assertFalse(brief["launch"]["authorization"])
        with ThreadPoolExecutor(2) as pool:
            journals = list(pool.map(lambda _: campaigns.command(self.memory, "experiment "+one["id"], actor), range(2)))
        self.assertEqual(journals[0], journals[1])
        self.assertIsNone(journals[0]["funnel"])
        self.assertEqual(campaigns.command(self.memory, "history "+one["id"], actor)["total"], 1)
        self.assertIsNone(view["metrics"])
        self.assertEqual(self.memory.report()["committed_cents"], 0)

    def test_studio_serial_commit_and_recovery(self):
        from bodive import research, studio
        from bodive.memory import now
        key = director.plan(self.memory, "Practice workbook", 900, 200, 0)
        research.command(self.memory, f"brief {key} digital low 900 200 500 "
                         "| Practice | Students | Store | Test learning | Short daily drills")
        for site in ("one", "two"):
            research.command(self.memory, f"source {key} need {now().date()} https://{site}.example/help | Practice")
        director.command(self.memory, "research " + key)
        r = tasks.claim(self.memory, "research")
        tasks.update(self.memory, r["id"], r["claim_id"], "done", "Sources evaluated")
        director.command(self.memory, "studio " + key)
        j = tasks.claim(self.memory, "studio")
        args = (self.memory, j["id"], j["claim_id"])
        studio.prototype(*args)
        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(lambda _: studio.build(*args), range(2))
        self.assertEqual(first, second)
        reopened = Memory(self.memory.mode, self.memory.location)
        self.assertEqual(len(studio.catalog(reopened)), 1)
        self.assertEqual(tasks.report(reopened)["departments"]["review"]["total"], 1)
        self.assertEqual(tasks.report(reopened, first["review_id"])["state"], "pending")
        self.assertTrue(studio.lookup(reopened, first["product_id"], 1, download=True).startswith(b"PK"))
        from bodive import review
        job = tasks.claim(reopened, "review")
        actor = "telegram:42" if reopened.mode == "live" else "simulation"
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(lambda _: review.run(reopened, job["id"], job["claim_id"], actor=actor), range(2))
        self.assertEqual(a, b)
        self.assertEqual(a["technical"]["defects"], [])
        self.assertIn("rights", a["blocks"])
        self.assertEqual(len(review.command(self.memory, "history " + job["id"])), 1)
        self.assertEqual(tasks.report(reopened, job["id"])["evidence"], a["id"])
        self.assertEqual(reopened.report()["committed_cents"], 0)
        if reopened.mode == "live":
            from bodive.store_tasks import StoreTasks
            with patch.dict(os.environ, GUMROAD_ACCESS_TOKEN="fixture"):
                store = StoreTasks(reopened, Mock())
                draft = store.prepare(f"draft {first['product_id']} 1 USD 1200 | Test | Example")
                self.approve(draft)
                with self.assertRaisesRegex(Refused, "dictamen"):
                    store.handoff(draft["id"])

    def test_research_report_and_director_on_shared_memory(self):
        from bodive import research
        from bodive.memory import now
        key = director.plan(self.memory, "Hourly costs", 1500, 400, 0)
        research.command(self.memory, f"brief {key} digital low 900 200 500 "
                         "| Costs | Freelancers | Store | Compare margin | Faster checks")
        research.command(self.memory, f"source {key} need {now().date()} https://a.example/help | Hours")
        with ThreadPoolExecutor(2) as pool:
            reports = list(pool.map(lambda _: research.report(self.memory, key), range(2)))
        self.assertEqual(*reports)
        self.assertEqual(research.show(self.memory, reports[0]["report_id"]), reports[0])
        self.assertEqual(sum(r["name"] == "research_report" for r in self.memory.events()), 1)
        self.assertEqual(research.rank(self.memory)[0]["priority"], 2)
        task = director.command(self.memory, "research " + key)
        self.assertEqual(task["priority"], 2)
        director.command(self.memory, "limits 0 0 0")
        with self.assertRaises(Refused):
            self.memory.research_slot()

    def test_director_serializes_assignments_and_dependencies(self):
        def create(_):
            return tasks.add(self.memory, "r1", "research", "Validate demand", 6, "Evidence")

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(create, range(2))
        self.assertEqual(first, second)
        tasks.add(self.memory, "s1", "studio", "Make draft", 9, "Draft", ["r1"])
        with ThreadPoolExecutor(2) as pool:
            claims = list(filter(None, pool.map(lambda _: tasks.claim(self.memory), range(2))))
        self.assertEqual([item["id"] for item in claims], ["r1"])
        tasks.update(self.memory, "r1", claims[0]["claim_id"], "done", "Evidence A")
        claim = tasks.claim(self.memory, message_id=12)
        self.assertEqual(claim["id"], "s1")
        self.assertEqual(tasks.claim(self.memory, message_id=12), claim)
        self.assertEqual(tasks.report(self.memory)["departments"]["research"]["completed"], 1)

    def test_director_single_use_expense_and_reconciliation(self):
        row = self.memory.propose("expense", {"vendor": "example"}, 6000)
        key = row["id"]
        tasks.add(self.memory, "f", "finance", "Assess cost", 9, "Receipt", approval=key)
        self.assertIsNone(tasks.claim(self.memory))
        self.assertEqual(tasks.report(self.memory, "f")["authorized_cents"], 0)
        self.approve(row)
        with self.assertRaises(Refused):
            self.approve(self.memory.propose("expense", {}, 4001))
        with self.assertRaises(Refused):
            self.memory.claim(key, {"expense"})
        with self.assertRaises(Refused):
            tasks.add(self.memory, "x", "studio", "Other", 4, "Proof", approval=key)
        turn = tasks.claim(self.memory)
        self.assertEqual(turn["authorized_cents"], 6000)
        self.assertEqual(tasks.report(self.memory)["available_cents"], 4000)
        self.memory.claim(key, {"expense"})
        with self.assertRaises(Refused):
            tasks.update(self.memory, "f", turn["claim_id"], "done", "Premature")
        tasks.update(self.memory, "f", turn["claim_id"], "fail", "Timeout")
        tasks.manage(self.memory, "f", "retry")
        turn = tasks.claim(self.memory)
        with self.assertRaises(Refused):
            self.memory.claim(key, {"expense"})
        with self.assertRaises(Refused):
            tasks.manage(self.memory, "f", "cancel")
        self.memory.finish(key, 5000, "test-receipt")
        tasks.update(self.memory, "f", turn["claim_id"], "done", "test-receipt")
        self.assertEqual(tasks.report(self.memory)["available_cents"], 5000)

    def test_department_and_protected_budget_race(self):
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        def cmd(instruction):
            return finance.command(self.memory, instruction, actor)
        cmd("reserve 2000 CONFIRMO")
        cmd("limit studio 1000 CONFIRMO")
        proposals = [cmd(f"propose - studio other 600 0 | Test {i}") for i in range(2)]

        def approve(item):
            try:
                self.approve(item)
                return item["id"]
            except Refused:
                return None

        with ThreadPoolExecutor(2) as pool:
            wins = list(filter(None, pool.map(approve, proposals)))
        self.assertEqual(len(wins), 1)
        self.assertEqual(cmd("department studio")["headroom_cents"], 400)
        self.assertEqual(cmd("limits")["budget"]["available_cents"], 7400)
        self.assertIsNone(approve(cmd("propose - finance other 7401 0 | Test reserve")))
        self.assertTrue(approve(cmd("propose - finance other 7400 0 | Test at limit")))
        self.assertEqual(self.memory.report()["available_cents"], 0)
        self.assertEqual(tasks.report(self.memory)["available_cents"], 0)
        self.assertEqual(cmd("report")["company"]["expenses_cents"], 0)
        self.assertIn("company.exhausted", cmd("alerts")["alerts"])

    def test_concurrent_budget_and_no_replenishment_from_income(self):
        rows = [self.memory.propose("expense", {"vendor": str(i)}, 6000) for i in range(2)]

        def attempt(row):
            try:
                self.approve(row)
                return row["id"]
            except Refused:
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [identifier for identifier in pool.map(attempt, rows) if identifier]
        self.assertEqual(len(winners), 1)
        self.memory.claim(winners[0], {"expense"})
        with self.assertRaises(Refused):
            self.memory.finish(winners[0], 6001, "receipt-1")
        self.memory.finish(winners[0], 5500, "receipt-1")
        with patch.dict(os.environ, GUMROAD_ACCESS_TOKEN="fixture"):
            key = director.plan(self.memory, "Pilot payout", 7000, 0, 0)
            actor = "telegram:42" if self.memory.mode == "live" else "simulation"
            http = Mock()
            http.request.return_value = {"success": True, "sale": {
                "id": "test1", "product_id": "p1", "price": 7000, "currency": "EUR",
                "test": False, "disputed": False, "chargebacked": False, "refunded": False}}
            if self.memory.mode == "live":
                with self.assertRaises(Refused):
                    self.memory.income(7000, "payout-1")
                finance.command(self.memory, f"observe {key} - studio p1 test1", actor, http)
            else:
                finance.command(self.memory, f"sample {key} - studio p1 test1 EUR 7000")
            self.assertEqual(self.memory.report()["income_cents"], 0)
            def settle():
                try:
                    finance.command(self.memory, "settle test1 7000 0 0 7000 line1 payout-1 CONFIRMO", actor, http)
                    return True
                except Refused:
                    return False
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(lambda _: settle(), range(2))), 1)
            self.assertEqual(self.memory.report()["income_cents"], 7000)
            data = finance.report(self.memory)
            self.assertEqual(data["company"]["profit_cents"], 1500)
            self.assertEqual(data["products"][key]["net_receipts_cents"], 7000)
            self.assertEqual(data["budget"]["available_cents"], 4500)
        self.assertEqual(self.memory.report()["available_cents"], 4500)
        self.assertEqual(self.memory.report()["profit_cents"], 1500)

    def test_stop_invalidates_claims_even_after_resume(self):
        active = self.memory.propose("expense", {"vendor": "x"}, 400)
        pending = self.memory.propose("publish", {}, 0)
        self.approve(active)
        self.memory.claim(active["id"], {"expense"})
        self.memory.stop("test")
        with self.assertRaises(Refused):
            self.memory.propose("publish", {}, 0)
        self.memory.resume()
        self.assertEqual(self.memory.get(pending["id"])["status"], "cancelled")
        with self.assertRaises(Refused):
            self.memory.check_claim(active["id"], {"expense"})
        self.assertEqual(self.memory.report()["committed_cents"], 400)
        self.memory.finish(active["id"], 0, "void:confirmed")
        self.assertEqual(self.memory.report()["committed_cents"], 0)

    def test_approval_digest_expiry_and_replay(self):
        row = self.memory.propose("publish", {"price": 1200}, 0)
        with self.assertRaises(Refused):
            self.memory.decide(row["id"], "0" * 64, True, "telegram:42")
        self.approve(row)
        with self.assertRaises(Refused):
            self.approve(row)
        with self.memory.transaction() as query:
            query("update approvals set expires_at=? where id=?", "2000-01-01", row["id"])
        with self.assertRaises(Refused):
            self.memory.claim(row["id"], {"publish"})

    def test_ai_hold_survives_until_documented_reconciliation(self):
        row = self.memory.propose("claude", {}, 200)
        self.approve(row)
        self.memory.claim(row["id"], {"claude"})
        if self.memory.mode == "live":
            with self.assertRaises(Refused):
                self.memory.finish(row["id"], 0, "void-unverified")
        self.assertEqual(finance.report(self.memory)["company"]["ai_held_cents"], 200)
        actor = "telegram:42" if self.memory.mode == "live" else "simulation"
        self.memory.finish(row["id"], 130, "synthetic-usage", actor=actor)
        report = finance.report(self.memory)
        self.assertEqual(report["company"]["ai_cents"], 130)
        self.assertEqual(report["budget"]["available_cents"], 9870)

    def test_api_attempts_consume_quota_and_keep_reservation(self):
        for _ in range(3):
            row = self.memory.propose("claude", {}, 200)
            self.approve(row)
            self.memory.claim(row["id"], {"claude"})
            self.memory.operation_failed(row["id"], "TimeoutError")
            with self.assertRaises(Refused):
                self.memory.claim(row["id"], {"claude"})
        row = self.memory.propose("claude", {}, 200)
        self.approve(row)
        with self.assertRaisesRegex(Refused, "quota"):
            self.memory.claim(row["id"], {"claude"})
        self.assertEqual(self.memory.report()["committed_cents"], 800)


class SQLiteTests(MemoryContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.memory = Memory("simulation", Path(directory.name) / "db.sqlite")

    def test_end_to_end_cli_offline(self):
        env = {**os.environ, "BODIVE_MODE": "simulation", "BODIVE_STATE_PATH": str(self.memory.location)}

        def run(*args):
            return json.loads(subprocess.check_output([sys.executable, "-m", "bodive.cli", *args], env=env))

        identifier = run("plan", "Client onboarding")["id"]
        dossier = run("show", identifier)
        self.assertEqual(dossier["evidence"]["observations"], [])
        self.assertIn("Unverified", dossier["analysis"]["demand"])
        self.assertIn("Client Onboarding", dossier["product_markdown"])
        draft = run("propose-claude", identifier)["id"]
        run("simulate-decision", draft, "approve")
        run("run-claude", draft)
        publication = run("propose-publish", identifier)["id"]
        run("simulate-decision", publication, "approve")
        self.assertEqual(run("claim", publication)["listing"]["price_cents"], 1200)
        run("complete", publication, "0", "https://example.invalid/product")
        self.assertEqual(run("report")["expenses_cents"], 0)

    def test_incomplete_draft_cannot_be_published(self):
        identifier = director.plan(self.memory, "onboarding", 1200, 400, 0, None)
        row = self.memory.propose("claude", {"dossier_id": identifier}, 208)
        self.approve(row)
        self.memory.claim(row["id"], {"claude"})
        self.memory.record_draft(row["id"], {"draft": "Partial", "stop_reason": "max_tokens"})
        self.memory.finish(row["id"], 1, "test-receipt")
        args = cli.parser().parse_args(["propose-publish", identifier, "--draft-id", row["id"]])
        with self.assertRaises(Refused):
            cli.proposal(args, self.memory)

    def test_telegram_filters_and_persists_offset(self):
        row = self.memory.propose("publish", {}, 0)
        telegram = Mock(operator=42)
        command = f"/approve {row['id']} {row['digest']}"
        base = {"text": command, "chat": {"type": "private", "id": 42}}
        telegram.updates.return_value = [
            {"update_id": 10, "message": {**base, "from": {"id": 41, "is_bot": False}}},
            {"update_id": 11, "message": {**base, "from": {"id": 42, "is_bot": False},
                                          "forward_origin": {}}},
        ]
        supervisor.poll(self.memory, telegram)
        self.assertEqual(self.memory.get(row["id"])["status"], "pending")
        telegram.send.assert_not_called()
        telegram.updates.return_value = [
            {"update_id": 12, "message": {**base, "from": {"id": 42, "is_bot": False}}},
        ]
        supervisor.poll(self.memory, telegram)
        telegram.updates.assert_called_with(12)
        self.assertEqual(self.memory.get(row["id"])["decided_by"], "telegram:42")
        self.assertEqual(self.memory.offset(), 13)

    def test_live_research_attribution_and_quota(self):
        http = Mock()
        http.request.return_value = {"items": [{"html_url": "https://github.com/test/repo",
                                               "full_name": "test/repo", "stargazers_count": 123,
                                               "updated_at": "2026-11-01T00:00:00Z"}],
                                     "incomplete_results": False}
        for _ in range(30):
            identifier = director.plan(self.memory, "onboarding", 1200, 400, 800, GitHubResearch(http))
        with self.assertRaises(Refused):
            director.plan(self.memory, "onboarding", 1200, 400, 800, GitHubResearch(http))
        dossier = self.memory.load(identifier)
        self.assertEqual(dossier["analysis"]["break_even_units"], 1)
        self.assertEqual(dossier["evidence"]["observations"][0]["stars"], 123)
        self.assertEqual(http.request.call_count, 30)

@unittest.skipUnless(os.environ.get("BODIVE_TEST_POSTGRES"), "requires disposable PostgreSQL")
class PostgresTests(MemoryContract, unittest.TestCase):
    def setUp(self):
        import psycopg

        dsn = os.environ["BODIVE_TEST_POSTGRES"]
        self.assertIn(psycopg.conninfo.conninfo_to_dict(dsn).get("host", ""),
                      ("localhost", "127.0.0.1", ""), "tests reset the local bodive schema")
        self.assertEqual(os.environ.get("BODIVE_TEST_POSTGRES_RESET"), "yes",
                         "explicitly allow resetting the disposable test schema")
        connect = psycopg.connect

        def connect_local(*args, **kwargs):
            return connect(*args, **{**kwargs, "sslmode": "disable"})

        with connect_local(dsn, autocommit=True) as connection:
            connection.execute("drop schema if exists bodive cascade")
            for role in ("anon", "authenticated", "service_role"):
                connection.execute(f"do $$ begin create role {role}; "
                                   "exception when duplicate_object then null; end $$")
            migration = Path("supabase/migrations/202611270001_bodive.sql").read_text()
            connection.execute(migration)
        self.memory = Memory("live", dsn)
        patcher = patch("psycopg.connect", side_effect=lambda *args, **kwargs:
                        connect_local(*args, **kwargs, options="-c role=bodive_runner"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_live_research_cache_and_justification(self):
        from bodive import research
        http = Mock()
        http.request.return_value = {"items": [], "incomplete_results": False}
        key = director.plan(self.memory, "Hourly costs", 1000, 200, 0, GitHubResearch(http))
        director.plan(self.memory, "hourly costs", 1200, 300, 0, GitHubResearch(http))
        http.request.assert_called_once()
        with self.assertRaises(Refused):
            research.command(self.memory, "scan " + key, http)
        http.request.assert_called_once()
        research.command(self.memory, f"brief {key} digital low 900 200 500 "
                         "| Costs | Freelancers | Store | Compare margin | Faster checks")
        http.request.return_value = {"hits": []}
        first = research.command(self.memory, "scan " + key, http)
        self.assertEqual(research.command(self.memory, "scan " + key, http), first)
        self.assertEqual(http.request.call_count, 2)
        telegram = Mock(operator=42)
        telegram.http.request.return_value = {"results": []}
        message = {"text": "/competitors " + key + " books", "chat": {"type": "private", "id": 42},
                   "from": {"id": 42, "is_bot": False}}
        for _ in range(2):
            supervisor.on_message(self.memory, telegram, message)
        telegram.http.request.assert_called_once()
        counts = self.memory.research_status()
        self.assertEqual((counts["market"]["used"], counts["catalog"]["used"]), (2, 1))

    def test_live_rejects_local_decision(self):
        row = self.memory.propose("publish", {}, 0)
        with self.assertRaisesRegex(Refused, "Telegram"):
            self.memory.decide(row["id"], row["digest"], True, "simulation")


class ProviderTests(unittest.TestCase):
    def test_claude_refuses_large_request(self):
        http = Mock()
        http.request.return_value = {"input_tokens": 4001}
        with self.assertRaises(Refused):
            Claude(http, "test-key").generate({"model": "x", "prompt": "x"}, Mock())
        self.assertEqual(http.request.call_count, 1)
        self.assertTrue(http.request.call_args.args[1].endswith("/count_tokens"))

    def test_claude_send_body_and_draft(self):
        http = Mock()
        http.request.side_effect = [{"input_tokens": 50}, {"model": "x", "usage": {"output_tokens": 3},
                                   "stop_reason": "end_turn", "content": [{"type": "text", "text": "Draft"}]}]
        check = Mock()
        draft = Claude(http, "test-key").generate({"model": "x", "prompt": "x"}, check)
        self.assertEqual(draft["draft"], "Draft")
        self.assertEqual(check.call_count, 2)
        self.assertEqual(http.request.call_args.args[2]["max_tokens"], 1600)

    def test_new_limit_is_explicit_and_legacy_is_unchanged(self):
        for limit in (1600, 8000):
            http = Mock()
            http.request.side_effect = [{"input_tokens": 50}, {"model": "x", "usage": {},
                "stop_reason": "max_tokens", "content": [{"type": "text", "text": "Partial"}]}]
            payload = {"model": "x", "prompt": "x", "max_tokens": limit}
            result = Claude(http, "test-key").generate(payload, Mock())
            self.assertEqual(http.request.call_args.args[2]["max_tokens"], limit)
            self.assertEqual(result["stop_reason"], "max_tokens")

    def test_spend_floor_and_rounded_reservation(self):
        model = "claude-haiku-4-5-20251001"
        self.assertEqual(finance.claude_commitment(model, 200, 1000), 208)
        with self.assertRaises(Refused):
            finance.claude_commitment(model, 100, 1000)

    def test_live_requires_activation_before_database_access(self):
        with patch.dict(os.environ, {"BODIVE_MODE": "live", "BODIVE_LIVE_ENABLED": "no"}):
            with patch.object(sys, "argv", ["bodive", "report"]), patch("bodive.cli.Memory") as memory:
                with patch("sys.stderr"):
                    self.assertEqual(cli.main(), 1)
                memory.assert_not_called()
