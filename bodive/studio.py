"""Private, one-opportunity manufacturing with a separate Review handoff."""
import base64
import json
import re
from time import perf_counter_ns
from hashlib import sha256
from pathlib import Path

from . import research, studio_components as components, studio_tools as tools, tasks
from .memory import BoundMemory, Refused, canonical, now

HELP = """Studio · Solo lotes individuales sin gasto.
Tras completar /director research DOSIER, usa /director studio DOSIER [en|dual] y /director next studio.
/studio prototype TAREA TURNO · /studio build TAREA TURNO
/studio catalog · /studio show PRODUCTO VERSIÓN · /studio download PRODUCTO VERSIÓN
/director revise DOSIER requiere un defecto registrado por Review y generador corregido.
/studio issue PRODUCTO VERSIÓN calculation|guide|compatibility|license|usability ref-ID
/studio service PRODUCTO VERSIÓN · /studio changes PRODUCTO VERSIÓN
Studio no aprueba ni publica."""


def _fingerprint():
    # Ignore archive timestamps. A correction must change a manufacturing input.
    files = ("studio_components.py", "studio_tools.py", "studio_rate.html", "studio_rate.py", "client_profitability.py",
             "creator.py", "pdf_export.py")
    digest = sha256()
    for filename in files:
        digest.update(Path(__file__).with_name(filename).read_bytes())
    return digest.hexdigest()


def _get(query, key, name):
    row = query("select detail from events where id=? and name=?", key, name).fetchone()
    return json.loads(row["detail"]) if row else None


def _store(query, key, name, data):
    query("insert into events values (?, ?, ?, ?)", key, now().isoformat(), name, canonical(data))


def _versions(query):
    return [json.loads(row["detail"]) for row in query(
        "select detail from events where name='studio_version' order by created_at desc,id desc")]


def _eligible(report):
    from .review_audit import screen
    if screen(report):
        raise Refused("Review requiere revisar alternativas, precio o promesas antes de fabricar")
    if (report["model"] != "digital" or report["decision"] != "validate_without_spending"
            or report["blocks"] or report["priority"] <= 0 or not report["demand"]["recurring"]
            or report["estimates"]["margin_cents"] <= 0):
        raise Refused("Se requieren necesidad recurrente, oportunidad digital vigente y margen positivo")


def order(memory, dossier, *, revise=False, edition=None):
    """Only Director may issue the typed order. A free-text Studio task cannot build."""
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        report = research.report(db, dossier)
        _eligible(report)
        from . import gaming
        gaming_verdict = gaming.approved(query, report)["id"] if gaming.latest(query, dossier) else None
        key = report["report_id"]
        predecessor = "research-" + key
        source = tasks.report(db, predecessor)
        if (source.get("binding") != {"role": "research", "report_id": key}
                or source["department"] != "research" or source["state"] != "completed"
                or source["priority"] != report["priority"] or not source["evidence"]):
            raise Refused("Completa la validación del informe vigente asignada por Director")
        recipe = tools.recipe(report["product"])
        h = report["hypotheses"]
        identity = canonical([recipe, report["product"].casefold(), h["customer"].casefold(),
                              h["problem"].casefold()])
        product_id = "bd-" + sha256(identity.encode()).hexdigest()[:16]
        history = [item for item in _versions(query)
                   if item["product_id"] == product_id or item["dossier_id"] == dossier]
        version, defect = 1, None
        if history:
            previous = max(history, key=lambda item: item["version"])
            if not revise or previous["dossier_id"] != dossier or previous["product_id"] != product_id:
                raise Refused("Ya existe un producto para esta oportunidad")
            from .review import correction
            defect = correction(query, previous["review_id"])
            if previous["generator"] == _fingerprint():
                raise Refused("Corrige el generador y sus pruebas antes de repetir")
            version = previous["version"] + 1
        elif revise:
            raise Refused("No hay una versión previa")
        previous_edition = previous.get("assembly", {}).get("edition") if defect else None
        edition = edition or previous_edition or "en"
        components.plan(recipe, edition)
        binding = dict(role="studio", report_id=key, product_id=product_id, version=version,
                       dossier_id=dossier, recipe=recipe, defect=defect)
        if edition != "en":
            binding["edition"] = edition
        job_id = f"studio-{product_id}-{version}-{key[:12]}"
        if gaming_verdict:
            binding["gaming"] = gaming_verdict
            job_id += "-" + gaming_verdict[-8:]
        return tasks.add(db, job_id, "studio", f"Fabricar {product_id} · {report['product']}",
                         source["priority"], f"Paquete v{version} probado para Review",
                         [predecessor] + ([previous["review_id"]] if defect else []), binding=binding)


def _spec(db, task, turn):
    job = tasks.report(db, task)
    link = job.get("binding", {})
    if (link.get("role") != "studio" or job["department"] != "studio" or job["approval"]
            or job["state"] != "claimed" or job["claim_id"] != turn or job["interrupted"]
            or job["waiting_for"]):
        raise Refused("Hace falta una orden de Studio y un turno vigente")
    report = research.report(db, link["dossier_id"])
    from . import gaming
    with db.transaction() as query:
        if gaming.latest(query, link["dossier_id"]) and gaming.approved(query, report)["id"] != link.get("gaming"):
            raise Refused("La propuesta de Gaming cambió. Renueva la orden de Studio")
    _eligible(report)
    if report["report_id"] != link["report_id"] or job["priority"] != report["priority"]:
        raise Refused("Informe distinto. Cancela la orden y prioriza de nuevo el informe actual")
    h = report["hypotheses"]
    plan = components.plan(link["recipe"], link.get("edition", "en"))
    return {**link, "assembly": plan, "product": report["product"], "task": task, "priority": job["priority"],
            "audience": h["customer"], "requirements": [h["problem"], h["differentiator"],
                "Uso local, instrucciones y ejemplo reproducible"],
            "demand": [item for item in report["reported_sources"]
                       if item["current"] and item["kind"] in {"need", "intent"}],
            "confidence": report["confidence"], "payment_verified": False,
            "resources": {"new_spend_cents": 0, "max_archive_bytes": 500000,
                          "difficulty": h["difficulty"], "external_requests": 0},
            "generator": _fingerprint()}


def prototype(memory, task, turn):
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        spec = _spec(db, task, turn)
        key = "prototype-" + task + "-" + spec["generator"]
        saved = _get(query, key, "studio_prototype")
        if saved:
            return saved
        data = {"spec": spec, "preview": tools.prototype(spec)}
        _store(query, key, "studio_prototype", data)
        if tasks.report(db, task)["progress"] < 30:
            tasks.update(db, task, turn, "progress", 30)
        return data


def build(memory, task, turn):
    # Small, local generators only. Persist bytes, task completion and handoff together.
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        saved = _get(query, "version-" + task, "studio_version")
        if saved:
            if saved["turn_hash"] != sha256(turn.encode()).hexdigest():
                raise Refused("Turno incorrecto")
            return saved
        spec = _spec(db, task, turn)
        key = "prototype-" + task + "-" + spec["generator"]
        sample = _get(query, key, "studio_prototype")
        if not sample or sample["spec"] != spec:
            raise Refused("Genera primero el prototipo vigente")
        for prior in _versions(query):
            if prior["product_id"] == spec["product_id"] or prior["dossier_id"] == spec["dossier_id"]:
                if prior["version"] >= spec["version"]:
                    raise Refused("Versión ya fabricada")
                if prior["version"] == spec["version"] - 1:
                    from .review import correction
                    if correction(query, prior["review_id"]) != spec["defect"]:
                        raise Refused("Ha cambiado la solicitud de corrección")
        start = perf_counter_ns()
        files = tools.generate(spec)
        checks = tools.verify(spec, files)
        candidate = tools.package(files)
        elapsed = (perf_counter_ns() - start) // 1_000_000
        review_id = "review-" + task
        manifest = {**spec, "state": "awaiting_review", "review_id": review_id,
                    "production_cost_cents": 0, "currency": "EUR", "created": now().isoformat(),
                    "manufacturing": dict(elapsed_ms=elapsed, candidate_bytes=len(candidate),
                                          modules=len(spec["assembly"]["components"])),
                    "documentation": sorted(name for name in files if name.endswith((".txt", ".pdf"))),
                    "files": tools.inventory(files),
                    "checks_passed": checks + ["ZIP integrity"], "prototype": sample["preview"],
                    "candidate_sha256": sha256(candidate).hexdigest(),
                    "approved": False, "published": False}
        archive = tools.package({
            "candidate.zip": candidate,
            "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2).encode(),
            "REVIEW.txt": ("Private technical handoff. Do not publish.\n"
                           "Check audience fit, demand evidence, rights, instructions and calculations.\n"
                           "Record defects against the exact product, version and candidate hash.\n"
                           "Studio has no approval authority.\n").encode()})
        result = {**manifest, "archive_sha256": sha256(archive).hexdigest(),
                  "turn_hash": sha256(turn.encode()).hexdigest()}
        _store(query, "archive-" + task, "studio_archive", base64.b64encode(archive).decode())
        _store(query, "version-" + task, "studio_version", result)
        tasks.update(db, task, turn, "done", result["archive_sha256"])
        tasks.add(db, review_id, "review", f"Revisar {spec['product_id']} v{spec['version']}",
                  spec["priority"], "Dictamen independiente sobre " + result["candidate_sha256"],
                  [task], binding={"role": "review", "studio_task": task})
        return result


def catalog(memory):
    with memory.transaction() as query:
        return [{k: r[k] for k in ("product_id", "version", "product", "review_id", "created")}
                for r in _versions(query)]


def lookup(memory, product, version, *, download=False):
    with memory.transaction() as query:
        for record in _versions(query):
            if record["product_id"] == product and str(record["version"]) == str(version):
                if not download:
                    return {k: v for k, v in record.items() if k != "turn_hash"}
                memory.require_running(query)
                encoded = _get(query, "archive-" + record["task"], "studio_archive")
                if not encoded:
                    raise Refused("Archivo ausente")
                data = base64.b64decode(encoded, validate=True)
                if sha256(data).hexdigest() != record["archive_sha256"]:
                    raise Refused("El archivo no coincide con su huella")
                return data
    raise Refused("Producto o versión desconocidos")


def changes(memory, product, version):
    """Compare delivered bytes. Timestamped PDFs and XLSX may change without semantic changes."""
    with memory.transaction() as q:
        db = BoundMemory(q)
        current = lookup(db, product, version)
        previous = lookup(db, product, current["version"] - 1) if current["version"] > 1 else {}
        new, old = current["files"], previous.get("files", {})
        return dict(version=current["version"], review_request=current["defect"],
                    added=sorted(new.keys()-old.keys()), removed=sorted(old.keys()-new.keys()),
                    changed=sorted(k for k in new.keys() & old.keys() if new[k] != old[k]),
                    cost_cents=current["production_cost_cents"], currency=current["currency"],
                    manufacturing=current.get("manufacturing"), previous=previous.get("manufacturing"))


def service(memory, product, version, kind=None, reference=None):
    """Tickets are evidence pointers, never Review attestations or instructions."""
    from . import review
    with memory.transaction() as q:
        db = BoundMemory(q)
        item = lookup(db, product, version)
        digest = item["candidate_sha256"]
        tickets = review._series(q, "studio_issue", item["review_id"])
        if kind is not None:
            memory.require_running(q)
            if kind not in {"calculation", "guide", "compatibility", "license", "usability"} or not (
                    re.fullmatch(r"ref-[A-Za-z0-9_-]{6,60}", reference or "")):
                raise Refused("Indica tipo y referencia privada sin datos personales")
            for ticket in tickets:
                if ticket["reference"] == reference:
                    if ticket["kind"] != kind:
                        raise Refused("Referencia usada para otra incidencia")
                    return ticket
            if len(tickets) >= 20:
                raise Refused("Revisar las incidencias acumuladas")
            ticket = dict(reference=reference, kind=kind, created=now().isoformat(),
                          product=product, version=item["version"], candidate=digest, review=item["review_id"])
            key = review._digest(item["review_id"]) + "-" + review._digest(reference)
            _store(q, "studio_issue-"+key, "studio_issue", ticket)
            return ticket
        verdict = review._latest(q, item["review_id"]) or {}
        successor = next((v for v in _versions(q) if v["product_id"] == product
                          and v["version"] == item["version"]+1), None)
        notes, _ = review._inputs(q, item["review_id"], review.assessment_context(
            q, "studio", research._build(db, item["dossier_id"], q))[0])
        rights = [n["reference"] for n in notes if n["applicable"] and n["kind"] == "rights"]
        return dict(review=item["review_id"], decision=verdict.get("decision", "awaiting_review"),
                    request=verdict.get("id") if verdict.get("request_correction") else None,
                    successor_review=successor["review_id"] if successor else None,
                    rights_references=rights, approved=review.current_approval(q, item["review_id"]),
                    tickets=[dict(kind=t["kind"], reference=t["reference"], created=t["created"],
                                  pending=any(n["kind"] == "support" and n["reference"] == t["reference"]
                                              for n in notes))
                             for t in tickets])


def command(memory, instruction):
    args = instruction.split()
    if not args or args == ["help"]:
        return HELP
    if args == ["catalog"]:
        return catalog(memory)
    if len(args) == 5 and args[0] == "issue":
        return service(memory, *args[1:])
    if len(args) == 3:
        action, key, value = args
        if action == "service":
            return service(memory, key, value)
        if action == "changes":
            return changes(memory, key, value)
        if action in {"show", "download"}:
            return lookup(memory, key, value, download=action == "download")
        if action == "prototype":
            return prototype(memory, key, value)
        if action == "build":
            result = build(memory, key, value)
            return {k: result[k] for k in ("product_id", "version", "state", "review_id",
                                           "archive_sha256", "checks_passed")}
    raise Refused("Usa /studio help")
