"""Independent, append-only assessments of typed Director assignments."""
import base64
import json
import re
from hashlib import sha256
from zipfile import BadZipFile
from xml.etree.ElementTree import ParseError

from openpyxl.utils.exceptions import InvalidFileException

from . import pilot_metrics, research, review_checks, review_policy as policy, review_audit, tasks
from .memory import BoundMemory, Refused, canonical, now

HELP = """Review · Dictámenes internos sin autorización de publicación.
/director audit trading|gaming DOSIER o usa la tarea de Review creada por Studio.
/director next review · /audit run TAREA TURNO
/audit note TAREA TIPO REFERENCIA | comprobación del operador
/audit run TAREA · /audit history TAREA · /audit show INFORME
/audit campaign ID · /audit departments · /audit controls
/audit outcomes TAREA CANAL VISITAS PEDIDOS DEVUELTOS NETO COSTES REFERENCIA
Acumulados por canal en céntimos EUR. Ver docs/BODIVE_2_CONTINUITY.md."""


def _digest(data):
    return sha256(canonical(data).encode()).hexdigest()[:32]


def _save(query, name, key, data):
    query("insert into events values (?, ?, ?, ?)", name + "-" + key,
          now().isoformat(), name, canonical(data))


def _get(query, name, key):
    row = query("select detail from events where name=? and id=?", name, name + "-" + key).fetchone()
    return json.loads(row["detail"]) if row else None


def _series(query, name, task):
    return [json.loads(row["detail"]) for row in query(
        "select detail from events where name=? and id like ? order by created_at,id",
        name, name + "-" + _digest(task) + "-%")]


def _latest(query, task):
    reports = _series(query, "review_report", task)
    return max(reports, key=lambda r: r["revision"], default=None)


def correction(query, task):
    decision = _latest(query, task)
    if not decision or decision["policy"] != policy.POLICY or not decision["request_correction"]:
        raise Refused("Review debe solicitar una corrección dentro del límite")
    return decision["id"]


def order(memory, domain, dossier):
    if domain not in {"trading", "gaming"}:
        raise Refused("Se admite trading o gaming")
    with memory.transaction() as query:
        db = BoundMemory(query)
        memory.require_running(query)
        key = f"audit-{domain}-{dossier}"
        if key in tasks._tasks(query):
            return tasks.report(db, key)
        report = research.report(db, dossier)
        return tasks.add(db, key, "review",
                         f"Evaluar {domain} · " + report["product"], report["priority"],
                         "Dictamen interno sobre el dosier " + dossier,
                         binding=dict(role="review", domain=domain, report_id=report["report_id"]))


def _record(q, task):
    """Read the immutable event ourselves. Studio cannot present a substitute for inspection."""
    key = task.removeprefix("review-")
    row = q("select detail from events where id=? and name='studio_version'", "version-"+key).fetchone()
    if not row:
        raise Refused("Falta la entrega de Studio")
    record = json.loads(row["detail"])
    record.pop("turn_hash", None)
    if record["review_id"] != task or record["task"] != key:
        raise Refused("Entrega no vinculada a esta tarea")
    return record


def _archive(q, record):
    row = q("select detail from events where id=? and name='studio_archive'",
            "archive-"+record["task"]).fetchone()
    if not row or len(row["detail"]) > 670000:
        return b""
    try:
        return base64.b64decode(json.loads(row["detail"]), validate=True)
    except (ValueError, TypeError):
        return b""


def _subject(db, task):
    job = tasks.report(db, task)
    link = job.get("binding", {})
    if (job["department"] != "review" or link.get("role") != "review" or job["approval"]
            or job["waiting_for"] or job["state"] in {"cancelled", "failed"}):
        raise Refused("Se requiere una tarea habilitada de Review")
    if "studio_task" in link:
        source = tasks.report(db, link["studio_task"])
        spec = source["binding"]
        with db.transaction() as q:
            record = _record(q, task)
        if (source["department"] != "studio" or spec.get("role") != "studio"
                or any(record[k] != spec[k] for k in ("product_id", "version", "dossier_id", "report_id"))
                or record["task"] != source["id"]
                or source["evidence"] != record["archive_sha256"]):
            raise Refused("Entrega no vinculada a esta tarea")
        return job, "studio", record, research.show(db, record["report_id"])
    return job, link["domain"], None, research.show(db, link["report_id"])


def _technical(db, query, record, original):
    if not record:
        return dict(checks=[], defects=[], instructions=False, scope="opportunity_only")
    data = _archive(query, record)
    key = _digest([policy.POLICY, record, original["report_id"], sha256(data).hexdigest()])
    cached = _get(query, "review_technical", key)
    if cached:
        return cached
    h = original["hypotheses"]
    order = tasks.report(db, record["task"])["binding"]
    demand = [s for s in original["reported_sources"] if s["current"] and s["kind"] in {"need", "intent"}]
    defects, checks = [], []
    if (order.get("edition", "en") != record.get("edition", "en")
            or record["recipe"] != order["recipe"]
            or record["dossier_id"] != original["dossier_id"] or record["product"] != original["product"]
            or record["audience"] != h["customer"] or record["demand"] != demand
            or record["requirements"] != [h["problem"], h["differentiator"],
                                          "Uso local, instrucciones y ejemplo reproducible"]
            or record["production_cost_cents"] != 0 or record["approved"] or record["published"]):
        defects.append("La entrega incumple la especificación de Research o los límites de Studio")
    else:
        checks.append("Coincidencia de requisitos, público, evidencia y coste")
    try:
        checks.extend(review_checks.inspect(record, data))
    except (ValueError, KeyError, BadZipFile, ParseError, InvalidFileException, OSError,
            RuntimeError, TypeError, IndexError, EOFError, AttributeError, OverflowError) as error:
        defects.append("Paquete no validado · " + str(error)[:150])
    result = dict(checks=checks, defects=defects, instructions=not defects,
                  candidate_sha256=record["candidate_sha256"], archive_sha256=record["archive_sha256"])
    _save(query, "review_technical", key, result)
    return result


def _context(report):
    # Dates only matter when they change eligibility, not on every UTC rollover.
    # JSON storage stringifies scenario keys. Keep the original numeric ordering
    # so saved and in-memory reports match without invalidating existing reviews.
    data = {k: report[k] for k in ("hypotheses", "reported_sources", "estimates",
                                  "supplier_screen", "blocks")}
    estimates = data["estimates"]
    scenarios = {int(n): v for n, v in estimates["scenarios_cents"].items()}
    data["estimates"] = dict(estimates, scenarios_cents=scenarios)
    return _digest(data)


def assessment_context(query, domain, report):
    context = _context(report)
    if domain == "studio":
        from . import gaming
        if gaming.latest(query, report["dossier_id"]):
            verdict = gaming.approved(query, report)
            return _digest(["gaming-studio-v1", context, verdict["id"]]), None
    if domain == "gaming":
        from .gaming import review_scope
        scope = review_scope(query, report)
        if scope:
            return _digest(["gaming-v1", context, scope]), scope
    if domain != "trading":
        return context, None
    scope = None
    if report["model"] == "resale":
        from .trading import review_scope
        scope = review_scope(query, report)
    # Invalidate only old trading verdicts. Never transfer evidence across offers.
    return _digest(["resale-v1", context, scope]), scope


def _actor(memory, actor):
    if memory.mode == "live" and not re.fullmatch(r"telegram:[1-9][0-9]{0,15}", actor):
        raise Refused("Review requiere el canal privado del propietario")
    if memory.mode == "simulation" and actor != "simulation":
        raise Refused("Actor de simulación inválido")


def _reference(ref):
    if ref.startswith("https://"):
        return research._url(ref)
    if not re.fullmatch(r"ref-[A-Za-z0-9_-]{6,80}", ref):
        raise Refused("Usa una URL pública o ref- seguido de un identificador de evidencia privada")
    return ref


def record(memory, task, kind, ref, note, *, actor="simulation"):
    _actor(memory, actor)
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        _, domain, _, original = _subject(db, task)
        context, scope = assessment_context(query, domain, research._build(db, original["dossier_id"], query))
        extra = set(scope.get("checks", [])) if scope else set()
        if domain == "studio" and kind == "dismiss" and any(
                t["reference"] == ref for t in _series(query, "studio_issue", task)):
            extra.add("dismiss")
        if kind not in policy.ISSUES | policy.ATTESTATIONS | policy.DOMAIN[domain] | extra:
            raise Refused("Comprobación desconocida")
        item = dict(kind=kind, reference=_reference(ref), note=research._text(note),
                    actor=actor, context=context)
        key = _digest(task) + "-" + _digest(item)
        if not _get(query, "review_note", key):
            if len(_series(query, "review_note", task)) >= 50:
                raise Refused("Máximo de 50 comprobaciones por tarea")
            _save(query, "review_note", key, dict(item, recorded_at=now().isoformat()))
        return "Evidencia declarada por el operador. Actualiza el dictamen con /audit run " + task


def outcomes(memory, task, channel, visits, orders, refunds, net, costs, ref, *, actor="simulation"):
    """Cumulative, attributed snapshots. Never post revenue to the ledger."""
    _actor(memory, actor)
    row = pilot_metrics.summarize([dict(channel=channel, visits=visits, checkout_starts=None,
                                      paid_orders=orders, refunded_orders=refunds)])["channels"][0]
    if (any(type(n) is not int or not 0 <= n <= 10**9 for n in (net, costs))
            or (not row["retained_orders"] and net)):
        raise Refused("Importes incompatibles con la cohorte")
    alert = net < costs or (orders and refunds * 5 >= orders) or (
        visits >= pilot_metrics.MIN_VISITS and not row["retained_orders"])
    with memory.transaction() as query:
        memory.require_running(query)
        if not _latest(query, task):
            raise Refused("Falta dictamen de referencia")
        item = dict(row, actor=actor, reference=_reference(ref), net_receipts_cents=net,
                    costs_cents=costs, result_cents=net-costs, alert=bool(alert), booked=False)
        key = _digest(task) + "-" + _digest(item["reference"])
        saved = _get(query, "review_outcome", key)
        if saved:
            if not all(saved[k] == v for k, v in item.items()):
                raise Refused("La referencia ya identifica otro corte")
            return saved
        previous = _series(query, "review_outcome", task)
        for old in previous:
            if old["channel"] == channel and any(item[k] < old[k] for k in
                    ("visits", "paid_orders", "refunded_orders", "costs_cents")):
                raise Refused("El acumulado retrocede")
        item.update(sequence=len(previous)+1, recorded_at=now().isoformat())
        _save(query, "review_outcome", key, item)
        return item


def _inputs(query, task, context):
    notes = _series(query, "review_note", task)
    for note in notes:
        note["applicable"] = note["kind"] in policy.ISSUES or note["context"] == context
    # An untriaged support report suspends eligibility. It cannot itself
    # substantiate a defect, issue a repair order or count as evidence for approval.
    if task.startswith("review-studio-"):
        item = _record(query, task)
        if sha256(_archive(query, item)).hexdigest() != item["archive_sha256"]:
            notes.append(dict(kind="critical", reference="archive-integrity", applicable=True,
                              actor="review:rules", note="Huella o archivo incorrecto"))
        for ticket in _series(query, "studio_issue", task):
            ref = ticket["reference"]
            if not any(n["kind"] in policy.ISSUES | {"dismiss"} and n["reference"] == ref
                       and n["applicable"] and n["recorded_at"] >= ticket["created"] for n in notes):
                notes.append(dict(kind="support", reference=ref, applicable=True, actor="inbox",
                                  note=ticket["kind"], recorded_at=ticket["created"]))
    snapshots = sorted(_series(query, "review_outcome", task), key=lambda x: x["sequence"])
    from .finance import review_cash
    cash = review_cash(query, task)
    latest = list({row["channel"]: row for row in snapshots}.values())
    if cash:
        latest.append(dict(cash, source="finance", channel="ledger",
                           calibration=review_audit.calibration(query, task)))
    return notes, latest


def _fingerprint(context, product, notes, snapshots):
    return _digest([policy.POLICY, context, product, notes, snapshots])


def current_approval(query, task):
    report = _latest(query, task)
    if not report or not report["approved"] or report["domain"] != "studio":
        return False
    db = BoundMemory(query)
    try:
        _, domain, product, _ = _subject(db, task)
    except Refused:
        return False
    if (domain != "studio" or report["policy"] != policy.POLICY or report["blocks"]
            or product["version"] != report["version"] or product["product_id"] != report["product_id"]
            or product["candidate_sha256"] != report["technical"]["candidate_sha256"]):
        return False
    current = research._build(db, report["dossier_id"], query)
    try:
        context, _ = assessment_context(query, "studio", current)
    except Refused:
        return False
    return report["fingerprint"] == _fingerprint(context, product, *_inputs(query, task, context))


def check_handoff(query, scope):
    """Existing manual authorizations still apply. Review can veto, never grant one."""
    digest = scope["sha256"]
    versions = [json.loads(row["detail"]) for row in query(
        "select detail from events where name='studio_version'")]
    if (any(v["dossier_id"] == scope.get("dossier_id") for v in versions) and
            not any(v["candidate_sha256"] == digest and v["dossier_id"] == scope["dossier_id"]
                    for v in versions)):
        raise Refused("Este dosier exige el candidato exacto de Review")
    for item in versions:
        if digest == item["archive_sha256"] or any(
                entry["sha256"] == digest for entry in item["files"].values()):
            raise Refused("Review solo admite el candidato completo")
        if digest != item["candidate_sha256"]:
            continue
        if scope["dossier_id"] != item["dossier_id"] or any(
                other["product_id"] == item["product_id"] and other["version"] > item["version"]
                for other in versions):
            raise Refused("Versión o dosier de Review incorrecto")
        if not current_approval(query, item["review_id"]):
            raise Refused("Falta dictamen favorable vigente de Review")


def run(memory, task, turn=None, *, actor="simulation"):
    _actor(memory, actor)
    return _evaluate(memory, task, turn, actor)


def _evaluate(memory, task, turn, actor):
    """Recompute the rubric only. The coordinator can never supply attestations."""
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        job, domain, product, original = _subject(db, task)
        previous = _latest(query, task)
        if not previous and (job["state"] != "claimed" or job["interrupted"] or job["claim_id"] != turn):
            raise Refused("Reclama el turno de Review vigente")
        current = research._build(db, original["dossier_id"], query)
        context, scope = assessment_context(query, domain, current)
        notes, snapshots = _inputs(query, task, context)
        fingerprint = _fingerprint(context, product, notes, snapshots)
        if previous and previous["fingerprint"] == fingerprint:
            return previous
        technical = _technical(db, query, product, original)
        if scope:
            technical[domain] = scope
            if domain == "gaming" and scope["trading"]:
                technical["trading"] = scope["trading"]
        latest = research._persist(query, current)
        version = product["version"] if product else None
        verdict = policy.evaluate(domain, latest, technical, notes, snapshots, version)
        revision = previous["revision"] + 1 if previous else 1
        key = _digest(task) + "-" + _digest([revision, fingerprint])
        result = dict(verdict, id=key, revision=revision, task=task, policy=policy.POLICY,
                      domain=domain, product_id=product["product_id"] if product else None,
                      version=version, technical=technical, operator_evidence=notes,
                      dossier_id=latest["dossier_id"], original_research=original["report_id"],
                      research_id=latest["report_id"], fingerprint=fingerprint,
                      recorded_at=now().isoformat(), actor=actor)
        if scope:
            result[domain] = scope
        _save(query, "review_report", key, result)
        if not previous:
            tasks.update(db, task, turn, "done", key)
        return result


def command(memory, instruction, actor="simulation"):
    head, _, note = instruction.partition("|")
    args = head.split()
    if not args or args == ["help"]:
        return HELP
    if args == ["controls"]:
        return dict(policy=policy.POLICY, attestations=sorted(policy.ATTESTATIONS),
                    issues=sorted(policy.ISSUES), vetoes=dict(policy.ACTIONS),
                    corrections=policy.MAX_CORRECTIONS, minimum_bps=review_audit.MIN_BPS,
                    minimum_live_payouts=review_audit.MIN_PAYOUTS, publication_authorized=False)
    if args == ["departments"] or (args[0] == "campaign" and len(args) == 2):
        from . import review_operations
        _actor(memory, actor)
        return review_operations.run(memory, args)
    if args[0] == "note" and len(args) == 4:
        return record(memory, *args[1:], note.strip(), actor=actor)
    if args[0] == "outcomes" and len(args) == 9 and all(
            re.fullmatch(r"[0-9]{1,10}", x) for x in args[3:8]):
        return outcomes(memory, args[1], args[2], *map(int, args[3:8]), args[8], actor=actor)
    if args[0] == "run" and len(args) in (2, 3):
        return run(memory, *args[1:], actor=actor)
    if len(args) == 2:
        with memory.transaction() as query:
            if args[0] == "history":
                return [{k: r[k] for k in ("id", "revision", "decision", "score", "recorded_at")}
                        for r in _series(query, "review_report", args[1])]
            if args[0] == "show":
                data = _get(query, "review_report", args[1])
                if data:
                    return data
    raise Refused("Usa /audit help")


def summary(result):
    labels = {"rejected": "Rechazado", "research": "Investigar", "improve": "Requiere mejoras",
              "approved": "Aprobado", "priority": "Prioridad máxima", "blocked": "Bloqueado"}
    title = (f"{result['product_id']} v{result['version']}" if result["product_id"]
             else result["domain"] + " · " + result["dossier_id"])
    names = ("Demanda", "Calidad", "Rentabilidad", "Diferenciación", "Comercialización", "Uso")
    lines = [title, f"{labels[result['decision']]} · {result['score']}/100 · Sin permiso de publicación"]
    if result.get("audit"):
        audit = result["audit"]
        money = audit["economics"]
        lines.append(f"Orígenes ajenos a la oferta {len(audit['sources']['buyer_sites'])} · "
                     f"margen estimado {money['unit_margin_cents']} céntimos EUR · "
                     f"con precio −20 % {money['stress_unit_cents']} céntimos")
    if result.get("gaming"):
        p = result["gaming"]["profile"]
        lines.append(f"Gaming · {p['platform']} · {p['territory']} · comprobación {p['checked']}")
    if result.get("trading"):
        lines.append("Reventa simulada · sin autorización de compra · " + str(result["trading"]["quote"]))
    lines.extend(f"{label} {result['points'][k]}/{v}"
                 for label, (k, v) in zip(names, policy.WEIGHTS.items()))
    if result["blocks"]:
        lines.append("Bloqueos · " + ", ".join(result["blocks"] + result["missing_domain_checks"]))
    lines.extend(result["technical"]["defects"] + result["actions"])
    if result["request_correction"]:
        lines.append("Corrección solicitada a Studio.")
    lines.append("/audit show " + result["id"])
    return "\n".join(lines)
