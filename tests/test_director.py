import os
import subprocess
import sys
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from bodive import cli, director, local_queue, publication_review, supervisor, tasks
from bodive.memory import Memory, Refused, now


class DirectorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Memory("simulation", Path(directory.name) / "state.sqlite")

    def command(self, text):
        return director.command(self.db, text)

    def test_priority_and_department_handoff(self):
        for command in [
            "add a research 6 - - | Validar demanda | Fuentes",
            "add b finance 8 - - | Revisar margen | Costes",
            "add c review 9 a,b - | Revisar entrega | Dictamen",
            "add d studio 2 - - | Borrador | PDF",
        ]:
            self.command(command)
        self.assertIsNone(self.command("next review"))
        self.assertEqual(self.command("show c")["waiting_for"], ["a", "b"])
        for key in ["b", "a", "c", "d"]:
            turn = self.command("next")
            self.assertEqual(turn["id"], key)
            result = self.command(f"done {key} {turn['claim_id']} prueba-{key}")
            if key == "a":
                self.assertIn("review (c)", director.format_response(result))
            else:
                self.assertEqual(result["unlocked"], [])
        self.assertEqual(self.command("show c")["evidence"], "prueba-c")
        self.assertFalse(self.command("status")["active"])

    def test_idempotence_and_validation(self):
        add = "add x gaming 1 - - | Medir interés | Informe"
        first = self.command(add)
        self.assertEqual(self.command(add), first)
        for text in ["add y gaming 1 - - | MEDIR   INTERÉS | Otro",
                     "add x gaming 2 - - | Medir interés | Informe",
                     "add z gaming 2 z - | Circular | Lista",
                     "add z gaming 2 missing - | Sin base | Lista",
                     "add z gaming 1 - 100 | Coste | Lista",
                     "add z gaming 10 - - | Prueba | Lista",
                     "add z other 1 - - | Error | Lista",
                     "add z trading 0 - - |  | Vacía",
                     "next unknown", "retry x", "done x nope OK"]:
            with self.subTest(text=text), self.assertRaises(Refused):
                self.command(text)
        self.command("cancel x")
        self.assertEqual(self.command(add)["state"], "cancelled")
        with self.assertRaises(Refused):
            self.command("add z studio 2 x - | Cancelada | Archivo")

    def test_failure_restart_progress_and_evidence(self):
        self.command("add a trading 5 - - | Estudiar datos | Nota")
        turn = self.command("next")["claim_id"]
        self.command(f"progress a {turn} 30")
        for value in ["30", "5", "100", "-1", "x"]:
            with self.assertRaises(Refused):
                self.command(f"progress a {turn} {value}")
        self.command(f"fail a {turn} Faltan datos")
        self.assertIsNone(self.command("next"))
        self.db = Memory("simulation", self.db.location)
        self.assertEqual(self.command("show a")["error"], "Faltan datos")
        self.command("retry a")
        new = self.command("next trading")
        self.assertEqual((new["attempts"], new["progress"]), (2, 30))
        with self.assertRaises(Refused):
            self.command(f"done a {turn} obsoleta")
        with self.assertRaises(Refused):
            tasks.update(self.db, "a", new["claim_id"], "done", "   ")
        self.command(f"done a {new['claim_id']} Informe local v1")
        stats = self.command("status")["departments"]
        self.assertEqual(set(stats), set(tasks.DEPARTMENTS))
        self.assertEqual((stats["trading"]["failures"], stats["trading"]["completed"]), (1, 1))

    def test_replay_orders_by_revision_when_worker_clocks_disagree(self):
        self.command("add a studio 6 - - | Borrador | PDF")
        with patch("bodive.memory.now", return_value=now() - timedelta(seconds=5)):
            turn = self.command("next")
        self.assertIsNone(self.command("next"))
        self.assertEqual(self.command("show a")["claim_id"], turn["claim_id"])

    def test_expired_lease_preserves_work_and_invalidates_old_turn(self):
        self.command("add m marketing 7 - - | Analizar canal | Nota")
        token = self.command("next")["claim_id"]
        self.command(f"progress m {token} 45")
        with patch("bodive.tasks.now", return_value=now() + timedelta(hours=3)):
            self.assertTrue(self.command("show m")["interrupted"])
            with self.assertRaises(Refused):
                self.command(f"done m {token} vieja")
            recovered = self.command("next")
            self.assertEqual((recovered["progress"], recovered["recoveries"]), (45, 1))
            self.assertNotEqual(token, recovered["claim_id"])
            self.assertIsNone(self.command("next"))
            with self.assertRaises(Refused):
                self.command(f"done m {token} vieja")

    def test_stop_revokes_leases_and_budget_stop_does_too(self):
        self.command("add m marketing 7 - - | Analizar canal | Nota")
        token = self.command("next")["claim_id"]
        self.db.stop("simulation")
        self.assertTrue(self.command("status")["stopped"])
        with self.assertRaises(Refused):
            self.command("next")
        self.db.resume()
        with self.assertRaises(Refused):
            self.command(f"progress m {token} 30")
        self.assertNotEqual(self.command("next")["claim_id"], token)
        self.db.hosting_cost(10000, "invoice1", "simulation")
        self.db.hosting_cost(1, "invoice2", "simulation")
        self.assertTrue(self.command("show m")["interrupted"])
        self.assertEqual(self.command("status")["available_cents"], -1)

    def test_cancellation_rejection_and_expiry(self):
        for index, outcome in enumerate(["cancelled", "rejected", "expired"]):
            row = self.db.propose("expense", {}, 200)
            self.command(f"add a{index} finance 1 - {row['id']} | Gasto {index} | Recibo")
            self.db.decide(row["id"], row["digest"], outcome != "rejected", "simulation")
            if outcome == "cancelled":
                self.command("cancel a0")
            if outcome == "expired":
                with self.db.transaction() as query:
                    query("update approvals set expires_at=? where id=?", "2000-01-01", row["id"])
            self.assertEqual(self.command(f"show a{index}")["authorization"], outcome)
            self.assertEqual(self.command("status")["committed_cents"], 0)
            self.assertIsNone(self.command("next"))

    def test_stop_keeps_consumed_approval_visible_until_reconciled(self):
        row = self.db.propose("expense", {}, 200)
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.command(f"add a finance 9 - {row['id']} | Gasto | Recibo")
        self.command("next")
        self.db.claim(row["id"], {"expense"})
        self.db.stop("simulation")
        self.db.resume()
        with self.assertRaises(Refused):
            self.command("cancel a")
        self.assertEqual(self.command("status")["committed_cents"], 200)
        self.db.finish(row["id"], 0, "void:cancelled")
        self.assertEqual(self.command("cancel a")["state"], "cancelled")

    def test_artifact_cannot_bypass_dependencies_or_close_after_void(self):
        dossier = self.db.save({"topic": "test"})
        row = publication_review.request_review(self.db, dossier, "draft.pdf", b"sample")
        args = (self.db, row["id"], dossier, "draft.pdf", b"sample")
        self.db.decide(row["id"], row["digest"], True, "simulation")
        self.command("add s studio 2 - - | Revisar | Huella")
        self.command(f"add m marketing 8 s {row['id']} | Entrega | Enlace")
        with self.assertRaises(Refused):
            publication_review.handoff(*args)
        self.command(f"done s {self.command('next')['claim_id']} OK")
        token = self.command("next")["claim_id"]
        self.assertFalse(publication_review.handoff(*args)["published"])
        self.db.finish(row["id"], 0, "void:cancelled")
        with self.assertRaises(Refused):
            self.command(f"done m {token} falsa")
        self.command("cancel m")

    def test_legacy_queue_isolation_and_shared_capacity(self):
        local_queue.enqueue(self.db, "old", "finance", 0)
        self.command("add x review 9 - - | Revisar | Nota")
        self.assertEqual(local_queue.claim(self.db)["id"], "old")
        self.assertEqual(self.command("next")["id"], "x")
        with self.assertRaises(Refused):
            local_queue.resolve(self.db, "x", "completed")
        for i in range(18):
            self.command(f"add id{i} review 1 - - | Revisar {i} | Nota")
        with self.assertRaises(Refused):
            local_queue.enqueue(self.db, "overflow", "finance", 0)
        with self.assertRaises(Refused):
            self.command("add overflow studio 1 - - | Extra | Nota")
        self.assertLess(len(director.format_response(self.command("status"))), 4096)

    def test_private_owner_only_and_repeated_delivery(self):
        telegram = Mock(operator=42)
        message = {"chat": {"type": "private", "id": 42}, "from": {"id": 42, "is_bot": False},
                   "text": "/director add a research 9 - - | Fuentes | Datos", "message_id": 1}
        for change in [{"from": {"id": 41, "is_bot": False}}, {"forward_origin": {}},
                       {"chat": {"type": "group", "id": 42}}, {"via_bot": {}}]:
            supervisor.on_message(self.db, telegram, {**message, **change})
        telegram.send.assert_not_called()
        supervisor.on_message(self.db, telegram, message)
        self.command("add b studio 1 - - | Preparar | PDF")
        for _ in range(2):
            supervisor.on_message(self.db, telegram, {**message, "message_id": 2, "text": "/director next"})
        self.assertIn(self.command("show a")["claim_id"], telegram.send.call_args.args[0])
        self.assertTrue(self.command("show b")["ready"])
        supervisor.on_message(self.db, telegram, {**message, "text": "/director"})
        self.assertIn("finance", telegram.send.call_args.args[0])

    def test_cli_persistence_and_live_read_only(self):
        env = {**os.environ, "BODIVE_MODE": "simulation", "BODIVE_STATE_PATH": str(self.db.location)}
        def run(*args):
            return json.loads(subprocess.check_output([sys.executable, "-m", "bodive.cli", "director", *args], env=env))
        run("add", "x", "research", "5", "-", "-", "|", "Tema", "|", "Notas")
        self.assertEqual(run("next")["id"], "x")
        args = cli.parser().parse_args(["director", "next"])
        with self.assertRaisesRegex(Refused, "supervisor"):
            cli.execute(args, Memory("live", "unused"), None)
