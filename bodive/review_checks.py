"""Review's read-only checks. Never run or extract code supplied by Studio."""
import json
import re
import stat
from xml.etree import ElementTree
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

from .review_audit import PROMISE

# Independently tested offline calculators. A change requires explicit retesting here.
TESTED = {
    "client_rates.py": "408a2bb27686bac73361df7aa3d21fedab599d3dc22342f106117f61373ed81d",
    "revision-impact.html": "5890d198dde560b085b992808eb519bf276effa85b06fc30a41816f7ede7b636",
}


KIT = {
    "client_rates.py": "b25cb7cf2e74b08ab9355ce4b7fa9efd87694885160802b6911a44056b6f9e0a",
    "revision-impact.html": "42009c528219f20034e23d1ad0d2adf4a517fc201ed1b45670632743a82febb8",
    "bodive-rate.js": "0ca737beb662a8613a78dc76e8e7a781abdd792de929a11b3d90ef040856fe17",
    "demo.svg": "d11e113c7e982b49a01344e030bf46a7086e969d99fcf7da0d884d7645c5ac44",
}
SPANISH = {
    "revisiones.html": "9ea4746796323babfb5f3aba86870ef9ca76745222e5a9046ccb2d8e870767e5",
    "INICIO.txt": "d46a3f624340bff0c736560dad3174b5643a670ffc065bd567f5662983628730",
}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _members(data):
    with ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        for i in z.infolist():
            parts = i.filename.split("/")
            _require(not (i.flag_bits & 1) and not stat.S_ISLNK(i.external_attr >> 16)
                     and i.compress_type in (0, 8) and all(
                         part not in {"", ".", ".."} and re.fullmatch(r"[a-zA-Z0-9._\[\]-]+", part)
                         for part in parts), "Miembro de ZIP no permitido")
        _require(len(names) <= 32 and len(names) == len({n.casefold() for n in names})
                 and sum(i.file_size for i in z.infolist()) <= 2_000_000,
                 "Archivo duplicado o excesivo")
        return {name: z.read(name) for name in names}


def spreadsheet(data):
    parts = _members(data)
    for name, body in parts.items():
        _require(name.endswith((".xml", ".rels")) and b"<!DOCTYPE" not in body.upper()
                 and b"<!ENTITY" not in body.upper() and b"\x00" not in body
                 and not name.lower().startswith(("xl/externallinks/", "xl/embeddings/", "xl/activex/")),
                 "Contenido ajeno a la plantilla")
        if name.endswith(".rels"):
            for rel in ElementTree.fromstring(body):
                dest = rel.get("Target", "")
                _require(rel.get("TargetMode", "Internal") == "Internal" and dest
                         and ":" not in dest and not dest.startswith("//") and "\\" not in dest,
                         "Conexión externa")
    book = load_workbook(BytesIO(data))
    try:
        _require(book.sheetnames == ["Start Here", "Clients", "Example"]
                 and not book._external_links and not book.defined_names, "Estructura Excel")
        _require(all(sheet.sheet_state == "visible" for sheet in book)
                 and all(not col.hidden for sheet in book for col in sheet.column_dimensions.values()),
                 "Información oculta")
        headers = ("Client", "Billable hours", "Other hours", "Value of work", "Invoiced", "Collected",
                   "Direct costs", "Left to invoice", "Left to collect", "Contribution", "Contribution / hour")
        _require(tuple(c.value for c in book["Example"][2][:7]) ==
                 ("Sample Studio", 10, 5, 600, 500, 300, 60), "Datos del ejemplo")
        for sheet in (book["Example"], book["Clients"]):
            _require(tuple(c.value for c in sheet[1]) == headers and sheet.freeze_panes == "B2"
                     and not any(c.value is not None for row in sheet.iter_rows(
                         min_row=2 if sheet.title == "Clients" else 3, max_row=101, max_col=7) for c in row),
                     "Cabecera, navegación o datos residuales del usuario")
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
    # PDF names may use hex escapes. Inspect only declarative markers, never execute a document.
    tokens = re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), pdf)
    _require(not re.search(rb"/(?:JS|JavaScript|AA|OpenAction|Launch|URI|EmbeddedFile|RichMedia|SubmitForm|GoToR|ObjStm)\b", tokens),
             "Acciones o adjuntos PDF no permitidos")
    _require(not PROMISE.search(readme) and not re.search(r"https?://", readme, re.I),
             "Instrucciones con promesas o enlaces externos")
    _require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
             and b"/Type /Page" in pdf and b"startxref" in pdf
             and not any(k in pdf for k in (b"/JavaScript", b"/OpenAction", b"/Launch"))
             and "guide.pdf" in readme, "Guía o instrucciones")
    checks.append("Estructura PDF e instrucciones")
    common = {"guide.pdf", "README.txt"}
    tested = TESTED
    if "assembly" in record:
        plan = record["assembly"]
        edition = record.get("edition", "en")
        _require(edition == plan["edition"] and (edition == "en" or
                 (edition == "dual" and record["recipe"] == "client_profitability")),
                 "Variante no admitida")
        _require(plan["license"] == dict(origin="internal", scope="private_review",
                 evidence_required="rights", files=sorted(files)) and
                 plan["build"] == {"openpyxl": "3.1.5", "reportlab": "4.4.10"} and
                 sorted(f for part in plan["components"].values() for f in part["files"]) == sorted(files),
                 "Licencias o inventario de componentes")
        tested = KIT | (SPANISH if edition == "dual" else {})
        _require(record["documentation"] == sorted(n for n in files if n.endswith((".pdf",".txt")))
                 and record["manufacturing"]["candidate_bytes"] == len(data)
                 and record["manufacturing"]["modules"] == len(plan["components"])
                 and record["resources"]["external_requests"] == 0
                 and record["resources"]["new_spend_cents"] == 0,
                 "Declaración técnica incompatible con la entrega")
        checks.append("Inventario de uso privado sin concesión de derechos")
    if record["recipe"] == "practice":
        _require(set(files) == common | {"practice.md"} and "practice.md" in readme
                 and all(term in files["practice.md"] for term in
                         (record["product"].title().encode(), b"Baseline", b"Repeat", b"## 4.")),
                 "Ejercicio sin secuencia de prueba")
        lesson = files["practice.md"].decode()
        _require(not PROMISE.search(lesson) and not re.search(r"https?://|<[^>]+>|\]\(", lesson, re.I),
                 "Contenido activo o promesas en el ejercicio")
        checks.append("Ejercicio con línea base y repetición")
    else:
        _require(record["recipe"] == "client_profitability" and
                 set(files) == common | set(tested) | {"sample.csv", "client-tracker.xlsx"}
                 and all(name in readme for name in files.keys() - common), "Archivos requeridos")
        _require(record["prototype"] == dict(contribution=540, effective_rate=36, gap=135,
                 inputs=dict(value=600, costs=60, billable_hours=10, admin_hours=2,
                             revision_hours=3, target_rate=45)), "Ejemplo comercial incompatible")
        for name in ("revision-impact.html", "revisiones.html"):
            if name in files:
                page = files[name].decode()
                _require(page.count("<label>") >= 6 and page.count('type="number"') == 6
                         and 'aria-live="polite"' in page and 'type="reset"' in page
                         and "default-src 'none'" in page and 'name="viewport"' in page,
                         "Controles de uso o privacidad ausentes")
        checks.append("Etiquetas, ejemplo comercial, uso local y recuperación de entradas")
        checks.append(spreadsheet(files["client-tracker.xlsx"]))
        _require(all(sha256(files[k]).hexdigest() == v for k, v in tested.items())
                 and files["sample.csv"].splitlines() == [
                     b"value,costs,billable_hours,admin_hours,revision_hours,target_rate",
                     b"600,60,10,2,3,45"], "Calculadoras sin validar o ejemplo distinto")
        checks.append("Huellas de calculadoras ensayadas y caso CSV")
    return checks
