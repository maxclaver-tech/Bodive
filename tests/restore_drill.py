"""Opt-in Unix drill against a disposable cluster. Never accepts a DSN or an existing dump."""
import os
import secrets
import socket
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import psycopg

from bodive import company, tasks
from bodive.memory import Memory, Refused


class RestoreDrill(unittest.TestCase):
    def test_isolated_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "pg"
            archive = root / "synthetic.dump"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = str(sock.getsockname()[1])
            env = dict(PATH=os.environ["PATH"], HOME=tmp, PGHOST="127.0.0.1", PGUSER="postgres",
                       PGPORT=port, LC_ALL="C", PGPASSWORD=secrets.token_hex(24))
            password = root / "initial"
            password.write_text(env["PGPASSWORD"] + "\n")

            def command(*args):
                subprocess.run(args, check=True, env=env, stdout=subprocess.DEVNULL)

            command("initdb", "-D", data, "-U", "postgres", "-A", "scram-sha-256",
                    "--pwfile", password, "-E", "UTF8")
            password.unlink()
            command("pg_ctl", "-D", data, "-l", root / "log", "-w", "-o",
                    "-h 127.0.0.1 -k '' -p " + port, "start")
            try:
                with patch.dict(os.environ, env, clear=True):
                    self.restore(command, archive)
            finally:
                command("pg_ctl", "-D", data, "-w", "stop")

    def restore(self, command, archive):
        migration = Path("supabase/migrations/202611270001_bodive.sql").read_text()
        with psycopg.connect(dbname="postgres", autocommit=True) as db:
            for role in ("anon", "authenticated", "service_role"):
                db.execute("create role " + role)
            db.execute(migration)
            db.execute("create database restored")

        connect = psycopg.connect

        def local(database, **options):
            self.assertIn(database, ("postgres", "restored"))
            return connect(dbname=database, **dict(options, sslmode="disable",
                                                   options="-c role=bodive_runner"))

        with patch("psycopg.connect", local):
            src = Memory("live", "postgres")
            src.offset(17)
            with src.transaction() as q:
                q("insert into opportunities values (?, ?, ?)", "specimen", "2026-01-01", "{}")
            job = tasks.add(src, "hold", "research", "Check demand", 4, "Sources",
                            binding=dict(role="signal", snapshot="fixture"))
            for amount in (90, 200):
                row = src.propose("expense", {"fixture": amount}, amount)
                src.decide(row["id"], row["digest"], True, "telegram:42")
                src.claim(row["id"], {"expense"})
                if amount == 90:
                    src.finish(row["id"], 50, "test-receipt")
            company.run(src)
            src.stop("drill")
            command("pg_dump", "-Fc", "-n", "bodive", "-f", archive, "postgres")
            command("pg_restore", "--exit-on-error", "--single-transaction", "-d", "restored", archive)
            dst = Memory("live", "restored")
            with src.transaction() as original, dst.transaction() as restored:
                for table in ("control", "opportunities", "approvals", "ledger", "events"):
                    sql = "select * from " + table + " order by 1"
                    before = original(sql).fetchall()
                    self.assertTrue(before)
                    self.assertEqual(before, restored(sql).fetchall())
                self.assertEqual(restored("select count(*) as n from pg_tables where schemaname='bodive' "
                                          "and rowsecurity").fetchone()["n"], 5)
            self.assertTrue(company.run(dst)["stopped"])
            self.assertEqual(dst.offset(), 17)
            self.assertEqual(dst.report()["committed_cents"], 250)
            self.assertEqual(dst.get(row["id"])["status"], "claimed")
            self.assertEqual(tasks.report(dst, "hold")["state"], "pending")
            dst.resume()
            turn = tasks.claim(dst, "research")
            self.assertEqual(turn["dispatch"], job["dispatch"])
            tasks.update(dst, turn["id"], turn["claim_id"], "done", "test")
            self.assertEqual(company.command(dst, "team", "telegram:42")["open_requests"], 0)
            with self.assertRaises(Refused):
                dst.claim(row["id"], {"expense"})


if __name__ == "__main__":
    unittest.main()
