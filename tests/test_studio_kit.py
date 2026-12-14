"""Private manufacturing and independent maintenance regression tests."""
import json
import random
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from bodive import director, research, review, review_policy, studio, studio_tools, tasks
from bodive import studio_components as parts, studio_rate
from bodive.memory import Memory, now, Refused


class KitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Memory("simulation", Path(tmp.name)/"kit.sqlite")
        self.key = director.plan(self.db, "Monthly Client Profitability Tracker", 1000, 200, 500)
        research.command(self.db, f"brief {self.key} digital low 1000 200 500 "
                         "| Extra hours | Freelancers | Store | Existing workbook | Revision costs")
        for i, kind in enumerate(("need", "need", "intent", "offer", "offer")):
            price = "USD 900 lacks" if kind == "offer" else ""
            research.command(self.db, f"source {self.key} {kind} {now().date()} "
                             f"https://site{i}.example/test {price} | Evidence {i}")
        self.cmd = lambda text: studio.command(self.db, text)
        self.order = lambda: director.command(self.db, "studio "+self.key+" dual")

    def validate(self):
        director.command(self.db, "research " + self.key)
        task = tasks.claim(self.db, "research")
        tasks.update(self.db, task["id"], task["claim_id"], "done", "References checked")

    def build(self):
        self.validate()
        self.order()
        job = tasks.claim(self.db, "studio")
        self.args = (self.db, job["id"], job["claim_id"])
        self.preview = studio.prototype(*self.args)
        self.item = studio.build(*self.args)
        self.key1 = self.item["product_id"]+" 1"
        self.task = self.item["review_id"]
        self.turn = tasks.claim(self.db, "review")["claim_id"]

    def test_variant_does_not_skip_research_or_create_another_product(self):
        with self.assertRaises(Refused):
            self.order()
        self.build()
        with self.assertRaises(Refused):
            director.command(self.db, "studio "+self.key+" en")
        self.assertEqual(self.preview["spec"]["assembly"], self.item["assembly"])
        self.assertEqual(self.item["assembly"]["edition"], "dual")
        self.assertEqual(self.item["assembly"]["license"]["files"], sorted(self.item["files"]))
        self.assertEqual(self.item["production_cost_cents"], 0)
        self.assertEqual(len(self.item["files"]), 10)
        self.assertIn("INICIO.txt", self.item["documentation"])
        with patch.object(studio_tools, "generate", side_effect=AssertionError):
            self.assertEqual(self.item, studio.build(*self.args))
        verdict = review.run(self.db, self.task, self.turn)
        self.assertFalse(verdict["technical"]["defects"])
        self.assertIn("rights", verdict["blocks"])
        self.assertFalse(verdict["approved"])
        self.assertEqual(self.cmd("changes "+self.key1)["added"], sorted(self.item["files"]))

    def test_dependency_or_variant_mismatch_stops_before_order(self):
        self.validate()
        for edition in ("fr", "EN", "dual en"):
            with self.assertRaises(Refused):
                director.command(self.db, f"studio {self.key} {edition}")
        with patch.object(parts, "version", return_value="unknown"):
            with self.assertRaises(Refused):
                self.order()
        with patch.dict(parts.COMPONENTS, {"guide": (("guide",), ("guide.pdf",))}):
            with self.assertRaises(Refused):
                self.order()
        self.assertIsNone(tasks.claim(self.db, "studio"))

    def test_lost_translation_or_missing_demo_refused(self):
        with patch.object(parts, "source", return_value=b"<html/>"):
            with self.assertRaises(Refused):
                parts.spanish()
        with patch.object(parts, "extras", return_value={}):
            with self.assertRaises(Refused):
                self.build()
        self.assertFalse(studio.catalog(self.db))

    def test_independent_check_of_plugin_and_license(self):
        real = studio_tools.generate
        def tampered(spec):
            return {**real(spec), "bodive-rate.js": b"alert(1)"}
        with patch.object(studio_tools, "generate", tampered), patch.object(studio_tools, "verify", return_value=[]):
            self.build()
        verdict = review.run(self.db, self.task, self.turn)
        self.assertIn("critical", verdict["blocks"])
        self.assertTrue(verdict["request_correction"])

    def test_license_hold_and_independent_triage(self):
        self.build()
        for kind in sorted(review_policy.ATTESTATIONS):
            review.record(self.db, self.task, kind, "ref-proof-"+kind, "Synthetic fixture")
        self.assertTrue(review.run(self.db, self.task, self.turn)["approved"])
        with self.assertRaises(Refused):
            review.record(self.db, self.task, "dismiss", "ref-notyet", "Before issue")
        issue = "issue "+self.key1+" license ref-rights16"
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(self.cmd, [issue, issue])
        self.assertEqual(a, b)
        data = self.cmd("service "+self.key1)
        self.assertFalse(data["approved"])
        self.assertEqual(len(data["tickets"]), 1)
        self.assertTrue(data["tickets"][0]["pending"])
        verdict = review.run(self.db, self.task)
        self.assertIn("support", verdict["blocks"])
        self.assertFalse(verdict["request_correction"])
        self.assertFalse(verdict["approved"])
        with self.assertRaises(Refused):
            review.record(self.db, self.task, "dismiss", "ref-rights16", "No", actor="studio")
        review.record(self.db, self.task, "dismiss", "ref-rights16", "Verified duplicate in fixture")
        self.assertFalse(self.cmd("service "+self.key1)["approved"])
        self.assertTrue(review.run(self.db, self.task)["approved"])
        self.assertFalse(self.cmd("service "+self.key1)["tickets"][0]["pending"])

    def test_support_cannot_repair_or_change_approval(self):
        self.build()
        self.cmd("issue "+self.key1+" calculation ref-repro16")
        for bad in ("calculation name@mail", "approve ref-repro16", "guide ref-repro16"):
            with self.assertRaises(Refused):
                self.cmd("issue "+self.key1+" "+bad)
        review.run(self.db, self.task, self.turn)
        with self.assertRaises(Refused):
            studio.order(self.db, self.key, revise=True)
        review.record(self.db, self.task, "defect", "ref-repro16", "Reproducible defect fixture")
        revision = review.run(self.db, self.task)
        self.assertTrue(revision["request_correction"])
        with self.assertRaises(Refused):
            studio.order(self.db, self.key, revise=True)
        with patch.object(studio, "_fingerprint", return_value="a"*64), patch.object(
                studio_tools, "README", studio_tools.README + "Updated instructions"):
            job = studio.order(self.db, self.key, revise=True)
            self.assertEqual(job["binding"]["edition"], "dual")
            task = tasks.claim(self.db, "studio")
            args = (self.db, task["id"], task["claim_id"])
            studio.prototype(*args)
            updated = studio.build(*args)
        changes = studio.changes(self.db, updated["product_id"], 2)
        self.assertEqual(changes["changed"], ["README.txt"])
        self.assertEqual(changes["review_request"], revision["id"])
        self.assertEqual(self.cmd("service "+self.key1)["successor_review"], updated["review_id"])
        self.assertFalse(updated["approved"])
        self.db.stop("simulation")
        with self.assertRaises(Refused):
            self.cmd("issue "+self.key1+" guide ref-docs16")

    def test_static_cache_only(self):
        studio_tools._base_documents.cache_clear()
        spec = dict(assembly=parts.plan("client_profitability", "en"), recipe="client_profitability", version=1)
        first = studio_tools.generate(spec)
        second = studio_tools.generate(dict(spec, version=2))
        self.assertEqual(studio_tools._base_documents.cache_info().hits, 1)
        self.assertEqual(first["client-tracker.xlsx"], second["client-tracker.xlsx"])
        self.assertNotEqual(first["README.txt"], second["README.txt"])
        self.assertNotIn("INICIO.txt", first)


class CalculatorTests(unittest.TestCase):
    def test_decimal_parity_and_renewal_ceiling(self):
        self.assertEqual(studio_rate.display(studio_rate.calculate([0,1,1000,0,0,1])[2]), "0.00")
        rng = random.Random(16)
        cases = [[2.01,0,2,0,0,1], [0,2.03,2,0,0,1], [0,0,0,0,1,1], [1000000]*6]
        cases += [[rng.randint(0,100000000)/100 for _ in range(6)] for i in range(200)]
        for source, separator in [(parts.source(), "."), (parts.spanish(), ",")]:
            code = source.decode().split("<script>")[1].split("</script>")[0]
            funcs = code[code.index("function cents"):code.index("function refresh")]
            script = funcs + "const cases=" + json.dumps(cases) + """
const assert = require("node:assert/strict");
assert.equal(calculate([0,0,0.01,0,0,0.01]).fee,1n);
assert.equal(calculate([600,60,10,2,3,45]).fee,73500n);
assert.equal(calculate([600,60,10,2,0,45]).fee,60000n);
assert.equal(calculate([600,60,0,0,0,45]),null);
console.log(JSON.stringify(cases.map(v=>{
 const x=calculate(v);
 return [x.net,x.before,x.rate,x.time,x.gap].map(y=>y===null?null:money(y).replace(/[.,](?=\\d{3})/g,''));
})));
"""
            values = json.loads(subprocess.check_output(["node", "-e", script], timeout=15))
            for inputs, actual in zip(cases, values, strict=True):
                expected = [None if n is None else studio_rate.display(n).replace(".", separator)
                            for n in studio_rate.calculate(inputs)]
                self.assertEqual(actual, expected, inputs)

    def test_real_browser_and_extension(self):
        chrome = shutil.which("google-chrome") or shutil.which("chromium-browser")
        if not chrome:
            import os
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail("Chrome required in CI")
            self.skipTest("Requires a working Chrome binary")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name, data in {"revision-impact.html": parts.source(), **parts.extras("dual")}.items():
                (path/name).write_bytes(data)
            # Exercise only the tracked trusted template, never a package received for review.
            for name, fee in [("revision-impact.html", "735.00"), ("revisiones.html", "735,00")]:
                page = (path/name).read_text().replace("</body>", """<script>
const verify = (ok)=>{if(!ok) throw Error("failed")};
verify(document.querySelector('#fee').textContent==='FEE');
verify(document.documentElement.scrollWidth <= innerWidth);
fields[4].value='0';refresh();
verify(document.querySelector('#fee').textContent.startsWith('600'));
fields[0].value='-1';refresh();
verify(document.querySelector('#print').disabled);
form.reset(); verify(document.querySelector('#fee').textContent==='FEE');
document.body.dataset.tested="yes";
</script></body>""".replace("FEE", fee))
                (path/"test.html").write_text(page)
                self.chrome(chrome, path)
            (path/"test.html").write_text("""<script src="bodive-rate.js"></script>
<bodive-rate></bodive-rate><script>
const frame=document.querySelector('bodive-rate').shadowRoot.querySelector('iframe');
if(frame.src.endsWith('/revision-impact.html') && frame.sandbox.contains('allow-scripts')
   && !frame.sandbox.contains('allow-same-origin')) document.body.dataset.tested='yes';
</script>""")
            self.chrome(chrome, path)

    def chrome(self, chrome, path):
        out = subprocess.check_output([chrome, "--headless", "--disable-background-networking",
            "--no-first-run", "--user-data-dir="+str(path/"profile"), "--window-size=390,850",
            "--dump-dom", (path/"test.html").as_uri()], timeout=25, stderr=subprocess.PIPE)
        self.assertIn(b'data-tested="yes"', out)
