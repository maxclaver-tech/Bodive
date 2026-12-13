"""Review's read-only checks. Never run or extract code supplied by Studio."""
import json
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

# Independently tested offline calculators. A change requires explicit retesting here.
TESTED = {
    "client_rates.py": "408a2bb27686bac73361df7aa3d21fedab599d3dc22342f106117f61373ed81d",
    "revision-impact.html": "5890d198dde560b085b992808eb519bf276effa85b06fc30a41816f7ede7b636",
}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _members(data):
    with ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        _require(len(names) <= 32 and len(names) == len(set(names))
                 and sum(i.file_size for i in z.infolist()) <= 2_000_000,
                 "Archivo duplicado o excesivo")
        return {name: z.read(name) for name in names}


def spreadsheet(data):
    parts = _members(data)
    _require(not any(k.endswith(".bin") or b'TargetMode="External"' in v
                     for k, v in parts.items()), "Macros o conexiones externas")
    book = load_workbook(BytesIO(data))
    try:
        _require(book.sheetnames == ["Start Here", "Clients", "Example"]
                 and not book._external_links and not book.defined_names, "Estructura Excel")
        _require(tuple(c.value for c in book["Example"][2][:7]) ==
                 ("Sample Studio", 10, 5, 600, 500, 300, 60), "Datos del ejemplo")
        for sheet in (book["Example"], book["Clients"]):
            _require(sheet.max_row == 103 and sheet.max_column == 11 and any(
                str(v.sqref) == "B2:G101" and v.type == "decimal" and v.formula1 == "0"
                and v.operator == "greaterThanOrEqual" and v.showErrorMessage
                for v in sheet.data_validations.dataValidation), "Validación de entradas")
            expected = {f"{c}103": f"=SUM({c}2:{c}101)" for c in "BCDEFGHIJ"}
            expected["K103"] = '=IF(SUM(B103:C103)=0,"",J103/SUM(B103:C103))'
            for i in range(2, 102):
                for col, expr in zip("HIJK", (f"D{i}-E{i}", f"E{i}-F{i}", f"D{i}-G{i}",
                        f'IF(SUM(B{i}:C{i})=0,"",J{i}/SUM(B{i}:C{i}))')):
                    expected[f"{col}{i}"] = f'=IF(COUNT(D{i}:G{i})=0,"",{expr})'
            actual = {c.coordinate: c.value for row in sheet for c in row if c.data_type == "f"}
            _require(expected == actual, "Fórmulas de " + sheet.title)
        _require(not any(c.data_type == "f" for row in book["Start Here"] for c in row),
                 "Fórmula en instrucciones")
    finally:
        book.close()
    return "820 fórmulas, validación de entradas y ejemplo Excel"


def inspect(record, archive):
    checks = []
    _require(len(archive) <= 500000 and sha256(archive).hexdigest() == record["archive_sha256"],
             "Huella exterior")
    outer = _members(archive)
    _require(set(outer) == {"candidate.zip", "manifest.json", "REVIEW.txt"}
             and json.loads(outer["manifest.json"]) ==
             {k: v for k, v in record.items() if k != "archive_sha256"}, "Ficha del paquete")
    data = outer["candidate.zip"]
    files = _members(data)
    _require(sha256(data).hexdigest() == record["candidate_sha256"] and
             {k: dict(bytes=len(v), sha256=sha256(v).hexdigest()) for k, v in files.items()}
             == record["files"], "Contenido del candidato")
    checks.append("Integridad de paquete, ficha y archivos")
    pdf = files["guide.pdf"]
    readme = files["README.txt"].decode()
    _require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
             and b"/Type /Page" in pdf and b"startxref" in pdf
             and not any(k in pdf for k in (b"/JavaScript", b"/OpenAction", b"/Launch"))
             and "guide.pdf" in readme, "Guía o instrucciones")
    checks.append("Estructura PDF e instrucciones")
    common = {"guide.pdf", "README.txt"}
    if record["recipe"] == "practice":
        _require(set(files) == common | {"practice.md"} and "practice.md" in readme
                 and all(term in files["practice.md"] for term in
                         (record["product"].title().encode(), b"Baseline", b"Repeat", b"## 4.")),
                 "Ejercicio sin secuencia de prueba")
        checks.append("Ejercicio con línea base y repetición")
    else:
        _require(record["recipe"] == "client_profitability" and
                 set(files) == common | set(TESTED) | {"sample.csv", "client-tracker.xlsx"}
                 and all(name in readme for name in files.keys() - common), "Archivos requeridos")
        checks.append(spreadsheet(files["client-tracker.xlsx"]))
        _require(all(sha256(files[k]).hexdigest() == v for k, v in TESTED.items())
                 and files["sample.csv"].splitlines() == [
                     b"value,costs,billable_hours,admin_hours,revision_hours,target_rate",
                     b"600,60,10,2,3,45"], "Calculadoras sin validar o ejemplo distinto")
        checks.append("Huellas de calculadoras ensayadas y caso CSV")
    return checks
