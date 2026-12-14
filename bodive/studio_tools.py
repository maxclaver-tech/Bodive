"""Small fixed recipes. No user-provided code, remote assets or paid generation."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import load_workbook

from . import client_profitability, creator, pdf_export, studio_rate
from . import studio_components as components
from .memory import Refused

GUIDE = """# A monthly check for one client
Use this exercise before renewing a fixed monthly fee. Choose one month and one currency. Keep names and numbers on your own device.
## 1. Collect the inputs
Open the Example sheet in client-tracker.xlsx. The sample client has 10 billable hours and 5 other hours. Of those 5 hours, 2 went to calls and 3 to revisions. Enter the split in revision-impact.html to see how those revisions affect your rate.
| Item | How to record it |
| --- | --- |
| Hours | Count each hour once. Billable hours include paid revisions. Other hours include unbilled revisions and admin. |
| Value of work | Use the agreed value of the work delivered for the period, excluding sales tax. |
| Invoiced and collected | Match invoices and payments to that work. A deposit may create a negative balance. |
| Direct costs | Include costs specific to this work. Contribution is measured before overhead and tax. |
## 2. Check the economics
Work worth 600 less costs of 60 leaves 540. Dividing by 12 hours before unbilled revisions gives 45 per hour. Adding 3 revision hours lowers that to 36. With a target of 45, the extra contribution needed is 135.
At the same costs and workload, a fee of 735 would reach the target. Alternatively, keeping the fee of 600 would leave room for 12 hours in total. Revision time valued at the target and the gap to target can overlap. Do not add them together.
## 3. Decide what to change
In Clients, enter a row for each client in the blue cells. Use zero for known zero amounts. Leave unused rows empty. Check balances, then compare contribution per hour with your own target.
Choose one change for the next renewal, such as a revision cap or a different fee. Record the outcome next month. Compare equivalent work and allow for unusual months.
My proposed change and the result I will check ____________________
"""

README = """MONTHLY CLIENT PROFITABILITY TRACKER

Start with guide.pdf. The example uses fictional amounts in a single currency.
1. Open client-tracker.xlsx with automatic calculation. Save one copy per month.
2. Open revision-impact.html locally in a modern browser. No internet is needed.
   Replace the example. Values disappear when the page is closed.
3. Optional batch tool for Python 3.10 or later. In this folder run
   python client_rates.py sample.csv
   Copy the CSV first. Use one client per row, decimal points, no currency
   symbols and no names. Output row numbers refer to lines in the input.
   The script writes results to standard output and leaves the input unchanged.

For both calculators use 0 to 1000000, at most two decimals, positive total
hours and a positive target. The rate before revisions is blank or shown as a
dash when there are no other hours. Keep input data private.
"""
SAMPLE = ",".join(studio_rate.FIELDS) + "\n" + ",".join(map(str, components.example())) + "\n"


def instructions(spec):
    plan = spec["assembly"]
    text = README + """
Open demo.svg to see how three extra hours affect a monthly fee. In the
calculator, set revisions to zero and restore the example to compare.
Enter a renewal decision and print or save a PDF before closing the page.
The required fee rounds up to cents. The web and batch calculators round
other exact half-cent ties to even. Spreadsheet display may differ.

Optional integration in a local HTML page in this folder, in a modern browser
with Custom Elements support. Place these two lines in its body.
<script src="bodive-rate.js"></script>
<bodive-rate></bodive-rate>
Keep revision-impact.html next to the script. Check rights before distribution.
"""
    if plan["edition"] == "dual":
        text += "\nEspañol · Lee INICIO.txt y abre revisiones.html.\n"
    return (text + f"\nVersion {spec['version']} · {plan['edition']}\n" +
            "\n".join(plan["license"]["files"]) + "\n").encode()


def recipe(product):
    topic = product.casefold()
    if "client profitability" in topic:
        return "client_profitability"
    if "workbook" in topic or "practice" in topic:
        return "practice"
    raise Refused("No hay un generador compatible con el producto investigado")


def prototype(spec):
    if spec["recipe"] == "client_profitability":
        sample = list(map(int, SAMPLE.splitlines()[1].split(",")))
        outputs = studio_rate.calculate(sample)
        if outputs != (540, 45, 36, 135, 135):
            raise Refused("El ejemplo del prototipo no cuadra")
        return {"inputs": dict(zip(studio_rate.FIELDS, sample)),
                "contribution": int(outputs[0]), "effective_rate": int(outputs[2]),
                "gap": int(outputs[4])}
    return {"exercise": creator.create(spec["product"]).split("## 2.")[0]}


def package(files):
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for filename, data in files.items():
            archive.writestr(filename, data)
    data = stream.getvalue()
    if len(data) > 500_000:
        raise Refused("Paquete de Studio demasiado grande")
    with ZipFile(BytesIO(data)) as archive:
        if archive.testzip() or set(archive.namelist()) != set(files):
            raise Refused("Paquete dañado")
    return data


def inventory(files):
    return {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()} for name, data in files.items()}


@lru_cache(maxsize=1)
def _base_documents(guide):
    # Only the fixed, non-personal recipe is reusable across jobs in this worker.
    return (client_profitability.generate(studio=True),
            pdf_export.render(guide, "Monthly Client Profitability Tracker", studio=True))


def generate(spec):
    if spec["recipe"] == "practice":
        lesson = creator.create(spec["product"])
        return {"guide.pdf": pdf_export.render(lesson, spec["product"], studio=True),
                "practice.md": lesson.encode(),
                "README.txt": b"Read guide.pdf and record your own seven-day trial in a copy of practice.md."}
    book, guide = _base_documents(GUIDE)
    return {**components.extras(spec["assembly"]["edition"]),
            "client-tracker.xlsx": book,
            "guide.pdf": guide,
            "revision-impact.html": components.source(),
            "client_rates.py": Path(studio_rate.__file__).read_bytes(),
            "sample.csv": SAMPLE.encode(), "README.txt": instructions(spec)}


def verify(spec, files):
    components.verify(spec["assembly"], files)
    pdf = files["guide.pdf"]
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF") or not files["README.txt"]:
        raise Refused("Guía incompleta")
    checks = ["PDF boundaries", "instructions", "component inventory and dependencies"]
    if spec["recipe"] == "practice":
        if files["practice.md"] != creator.create(spec["product"]).encode():
            raise Refused("Ejercicio incompleto")
        return checks + ["practice text"]
    if files["README.txt"] != instructions(spec):
        raise Refused("Instrucciones desactualizadas")
    checks.append("local extension, demo and edition")
    book = load_workbook(BytesIO(files["client-tracker.xlsx"]))
    try:
        if (book.sheetnames != ["Start Here", "Clients", "Example"] or book._external_links
                or tuple(c.value for c in book["Example"][2][:7]) != client_profitability.EXAMPLE):
            raise Refused("Ejemplo o estructura incorrectos")
        for sheet in (book["Example"], book["Clients"]):
            if not sheet.data_validations.count or sheet["K103"].value != '=IF(SUM(B103:C103)=0,"",J103/SUM(B103:C103))':
                raise Refused("Falta validación o total")
            for n in range(2, 102):
                if (sheet[f"K{n}"].value != f'=IF(COUNT(D{n}:G{n})=0,"",IF(SUM(B{n}:C{n})=0,"",J{n}/SUM(B{n}:C{n})))'
                        or sheet[f"J{n}"].value != f'=IF(COUNT(D{n}:G{n})=0,"",D{n}-G{n})'):
                    raise Refused("Fórmula de rentabilidad incorrecta")
    finally:
        book.close()
    html = files["revision-impact.html"]
    if b"function calculate(" not in html or b"default-src 'none'" not in html or b"https://" in html:
        raise Refused("Calculadora local incompleta")
    if files["client_rates.py"] != Path(studio_rate.__file__).read_bytes():
        raise Refused("Script inesperado")
    output = StringIO()
    studio_rate.run(StringIO(files["sample.csv"].decode()), output)
    if output.getvalue().splitlines()[1:] != ["2,540.00,45.00,36.00,135.00,135.00"]:
        raise Refused("Fallo en el ejemplo por lotes")
    return checks + ["spreadsheet structure, example and formulas", "offline HTML structure", "CSV reference case"]
