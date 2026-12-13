import json
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from bodive import cli, director, research, studio, studio_rate, studio_tools, supervisor, tasks
from bodive.memory import Memory, now, Refused


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"test.sqlite")
        self.key = director.plan(self.db, "Monthly Client Profitability Tracker", 1000, 200, 0)

    def brief(self, count=2, model="digital"):
        research.command(self.db, f"brief {self.key} {model} low 1000 300 500 "
                         "| Extra hours | Freelancers | Store | Existing workbook | Revision costs")
        for i in range(count):
            research.command(self.db, f"source {self.key} need {now().date()} https://a.example/{i} | Concern")

    def assign(self):
        director.command(self.db, "research " + self.key)
        task = tasks.claim(self.db, "research")
        tasks.update(self.db, task["id"], task["claim_id"], "done", "References checked")
        return director.command(self.db, "studio " + self.key)

    def turn(self, prototype=True):
        self.brief()
        self.assign()
        job = tasks.claim(self.db, "studio")
        args = (self.db, job["id"], job["claim_id"])
        if prototype:
            studio.prototype(*args)
        return args

    def test_denies_missing_weak_or_unprioritized_research(self):
        with self.assertRaises(Refused):
            studio.order(self.db, self.key)
        self.brief(1)
        with self.assertRaises(Refused):
            self.assign()
        research.command(self.db, f"source {self.key} need {now().date()} https://b.example/p | Another")
        with self.assertRaises(Refused):
            studio.order(self.db, self.key)
        director.command(self.db, "research " + self.key)
        with self.assertRaises(Refused):
            studio.order(self.db, self.key)
        self.assertEqual(studio.catalog(self.db), [])

    def test_resale_and_generic_jobs_cannot_build(self):
        self.brief(model="resale")
        with self.assertRaises(Refused):
            studio.order(self.db, self.key)
        tasks.add(self.db, "manual", "studio", "Make anything", 9, "PDF")
        job = tasks.claim(self.db, "studio")
        with self.assertRaises(Refused):
            studio.prototype(self.db, job["id"], job["claim_id"])
        with self.assertRaises(Refused):
            tasks.add(self.db, "studio-test", "studio", "A", 9, "B")

    def test_stale_evidence_wrong_turn_and_stop(self):
        args = self.turn()
        with self.assertRaises(Refused):
            studio.build(self.db, args[1], "invalid")
        with patch("bodive.tasks.now", return_value=now()+timedelta(hours=3)):
            with self.assertRaises(Refused):
                studio.build(*args)
        research.command(self.db, f"source {self.key} risk {now().date()} https://x.example/info | New issue")
        with self.assertRaisesRegex(Refused, "Informe"):
            studio.build(*args)
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            studio.build(*args)
        self.assertEqual(studio.catalog(self.db), [])

    def test_prototype_and_review_cannot_be_bypassed(self):
        args = self.turn(False)
        with self.assertRaises(Refused):
            studio.build(*args)
        with self.assertRaises(Refused):
            tasks.update(*args, "done", "fake")
        self.assertEqual(studio.prototype(*args), studio.prototype(*args))
        with patch("bodive.studio_tools.generate", return_value={"guide.pdf": b"broken"}):
            with self.assertRaises(Refused):
                studio.build(*args)
        self.assertEqual(studio.catalog(self.db), [])
        self.assertEqual(tasks.report(self.db, args[1])["state"], "claimed")
        self.assertIsNone(tasks.claim(self.db, "review"))
        with self.assertRaises(Refused):
            studio.command(self.db, "approve x 1")

    def test_handoff_failure_rolls_back_everything(self):
        args = self.turn()
        with patch("bodive.tasks.add", side_effect=Refused("queue")):
            with self.assertRaises(Refused):
                studio.build(*args)
        self.assertEqual(studio.catalog(self.db), [])
        self.assertEqual(tasks.report(self.db, args[1])["state"], "claimed")
        self.assertTrue(studio.build(*args)["review_id"])

    def test_corrected_version_requires_defect_and_preserves_original(self):
        args = self.turn()
        v1 = studio.build(*args)
        key = v1["product_id"]
        old = studio.lookup(self.db, key, 1, download=True)
        for command in ["studio", "revise"]:
            with self.assertRaises(Refused):
                director.command(self.db, command + " " + self.key)
        review = tasks.claim(self.db, "review")
        from bodive import review as audit
        audit.record(self.db, review["id"], "defect", "ref-guide01", "Guide missing detail")
        first = audit.run(self.db, review["id"], review["claim_id"])
        self.assertTrue(first["request_correction"])
        with self.assertRaises(Refused):
            studio.order(self.db, self.key, revise=True)
        with patch("bodive.studio._fingerprint", return_value="b"*64), patch.object(
                studio_tools, "README", studio_tools.README + "Updated instructions."):
            director.command(self.db, "revise " + self.key)
            job = tasks.claim(self.db, "studio")
            studio.prototype(self.db, job["id"], job["claim_id"])
            v2 = studio.build(self.db, job["id"], job["claim_id"])
        self.assertEqual((v2["product_id"], v2["version"]), (key, 2))
        self.assertNotEqual(v1["candidate_sha256"], v2["candidate_sha256"])
        self.assertEqual(studio.lookup(self.db, key, 1, download=True), old)
        self.assertEqual(len(studio.catalog(self.db)), 2)
        self.assertFalse(v2["approved"])

    def test_embedded_batch_script_and_private_telegram(self):
        result = studio.build(*self.turn())
        key = result["product_id"]
        telegram = Mock(operator=42)
        message = {"chat": {"type": "private", "id": 42}, "from": {"id": 42, "is_bot": False},
                   "text": f"/studio download {key} 1"}
        supervisor.on_message(self.db, telegram, {**message, "forward_origin": {}})
        telegram.document.assert_not_called()
        supervisor.on_message(self.db, telegram, message)
        data, filename = telegram.document.call_args.args
        self.assertEqual(filename, "bodive-studio-review.zip")
        self.assertNotIn("studio_archive", [e["name"] for e in self.db.events()])
        with ZipFile(BytesIO(data)) as review:
            self.assertFalse(json.loads(review.read("manifest.json"))["approved"])
            candidate = review.read("candidate.zip")
        with ZipFile(BytesIO(candidate)) as archive:
            files = {path:archive.read(path) for path in archive.namelist()}
            self.assertEqual(studio_tools.inventory(files), result["files"])
            self.assertNotIn("manifest.json", files)
            archive.extractall(self.db.location.parent)
        output = subprocess.check_output([sys.executable, "client_rates.py", "sample.csv"],
                                         cwd=self.db.location.parent, text=True)
        self.assertIn("2,540.00,45.00,36.00,135.00,135.00", output)
        with self.assertRaises(Refused):
            cli.execute(cli.parser().parse_args(["studio", "build", "a", "b"]), Memory("live","unused"), None)

    def test_rate_extremes(self):
        self.assertEqual(studio_rate.calculate([0,10,0,0,2,50]), (-10,None,-5,100,110))
        for values in ([1,2,0,0,0,1],[1,1,1,1,1,0],[1,0,-1,2,3,4],["NaN",2,3,4,5,6]):
            with self.assertRaises(ValueError):
                studio_rate.calculate(values)

    def test_browser_calculation_and_reset(self):
        # Exercise the actual embedded script offline. The reset event fires before
        # the browser's default action updates input values.
        import shutil
        node = shutil.which("node")
        if not node:
            self.skipTest("Browser script test requires Node.js")
        html = Path(studio_rate.__file__).with_name("studio_rate.html").read_text()
        script = html.split("<script>")[1].split("</script>")[0]
        harness = """
const assert = require("node:assert/strict");
const listeners = {};
const controls = [600,60,10,2,3,45].map(n=>({
  defaultValue:String(n),value:String(n),validity:{valid:true},
  get valueAsNumber(){return Number(this.value)}
}));
const outputs = {inputs:{querySelectorAll:()=>controls,addEventListener:(key,fn)=>listeners[key]=fn}};
const document = {getElementById:key=>outputs[key]??={}};
"""
        checks = """
assert.equal(outputs.rate.textContent,'36.00');
assert.equal(outputs.before.textContent,'45.00');
assert.equal(outputs.gap.textContent,'135.00');
controls[4].value='0';
listeners.input();
assert.equal(outputs.rate.textContent,'45.00');
listeners.reset({preventDefault(){}});
assert.equal(outputs.rate.textContent,'36.00');
assert.equal(controls[4].value,'3');
"""
        subprocess.run([node, "-e", harness+script+checks], check=True, timeout=10)

    def test_one_product_per_opportunity_even_after_research_refresh(self):
        first = studio.build(*self.turn())
        research.command(self.db, f"source {self.key} risk {now().date()} https://risk.example/1 | Review fees")
        with self.assertRaisesRegex(Refused, "Ya existe"):
            self.assign()
        self.assertEqual(len(studio.catalog(self.db)), 1)
        self.assertFalse(studio.lookup(self.db, first["product_id"], 1)["approved"])
        self.assertEqual(self.db.report()["committed_cents"], 0)
