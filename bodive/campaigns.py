"""Private, version-bound Marketing workflow on the shared transaction lock."""
from datetime import timedelta
from hashlib import sha256
import json
import re

from . import finance, organic, research, review, review_operations, settlements, shop, store_sync, studio, tasks
from .memory import BoundMemory, ORGANIC_PLACEMENT, Refused, canonical, now

HELP = """Marketing · sin publicación, contacto, anuncios ni gasto.
/marketing pilot · eligible · list · show ID · channels TAREA_REVIEW · compare TAREA_REVIEW
/marketing plan TAREA_REVIEW linkedin|website example|question
/marketing link ID URL_FICHA
/marketing request ID PRODUCTO_GUMROAD URL_UTM_GUMROAD ref-PRUEBA CONFIRMO
/marketing handoff ID · posted ID ref-PRUEBA CONFIRMO
/marketing metrics ID AAAA-MM-DD CLICS VISTAS|- INICIOS|- PEDIDOS DEVUELTOS ref-PRUEBA CONFIRMO
/marketing match ID VENTA ref-PRUEBA CONFIRMO · close ID
Cada instrucción lleva el prefijo /marketing. Solo datos del enlace exclusivo."""


def _records(q):
    result = {}
    for entry in finance._events(q, "marketing_campaign"):
        result[entry["id"]] = entry
    return result


def _save(db, q, row):
    row["updated"] = now().isoformat()
    db.audit(q, "marketing_campaign", **row)


def _approved(db, q, task, *, historical=False):
    if not review.current_approval(q, task):
        raise Refused("Falta aprobación vigente de Review para esta versión")
    verdict = review._latest(q, task)
    item = studio.lookup(db, verdict["product_id"], verdict["version"])
    from .strategy import controls
    if not historical and controls(q).get(item["dossier_id"], {}).get("cancelled"):
        raise Refused("Proyecto cancelado en la cartera de Director")
    review.check_handoff(q, dict(sha256=item["candidate_sha256"], dossier_id=item["dossier_id"]))
    if item["review_id"] != task or verdict["technical"]["candidate_sha256"] != item["candidate_sha256"]:
        raise Refused("Versión de Review incompatible")
    return verdict, item


def _current(db, q, row, *, historical=False):
    verdict, item = _approved(db, q, row["task"], historical=historical)
    if verdict["id"] != row["verdict"] or item["candidate_sha256"] != row["sha256"]:
        raise Refused("Ha cambiado el dictamen. Cierra y vuelve a planificar.")


def _channels(q, records, study, task):
    rows = [_result(q, r) for r in records.values() if r["task"] == task]
    history = [r for r in finance._events(q, "shop_dashboard") if r.get("kind") == "utm_history"]
    return organic.channels(study, rows, history)


def _plan(db, q, records, task, channel, strategy):
    verdict, item = _approved(db, q, task)
    key = sha256(canonical([verdict["id"], channel, strategy]).encode()).hexdigest()[:16]
    if key in records:
        prior = records[key]
        if prior["state"] != "closed" or prior.get("posted"):
            return prior
    active = [r for r in records.values() if r["state"] != "closed"]
    if len(active) >= 2 or any(r["product_id"] == item["product_id"] for r in active):
        raise Refused("Cierra el piloto anterior. Máximo dos en total y uno por producto")
    for prior in records.values():
        if (prior.get("posted") and prior["task"] == task and prior["channel"] == channel
                and prior["strategy"] == strategy):
            raise Refused("Variante ya utilizada. No repetir publicaciones.")
    study = research.show(db, verdict["research_id"])
    options = _channels(q, records, study, task)
    if not any(r["channel"] == channel and not r["paused"] for r in options):
        raise Refused("Canal desconocido o en pausa. Consulta /marketing channels")
    row = dict(id=key, task=task, verdict=verdict["id"], research_id=study["report_id"],
               product_id=item["product_id"], product=item["product"], version=item["version"],
               sha256=item["candidate_sha256"], channel=channel, strategy=strategy, cost_cents=0,
               goal=organic.PILOT["goal"], state="draft", metrics=None, result=None,
               listing=None, matches=[], mode=db.mode, created=now().isoformat(),
               **organic.content(item, study, channel, strategy))
    review_operations.campaign(q, row, guard=True)
    _save(db, q, row)
    return row


def _destination(url):
    if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.gumroad\.com/l/[a-zA-Z0-9_-]{1,100}", url):
        raise Refused("Usa la ficha HTTPS de Gumroad sin parámetros")
    return url


def _listing(db, q, row, product, destination):
    outcome = store_sync.latest(q, "store_watch_outcome")
    if (not outcome or json.loads(outcome["detail"])["status"] != "correcto"
            or outcome["created_at"] < (now()-timedelta(hours=26)).isoformat()):
        raise Refused("Se necesita un catálogo completo reciente. Consulta /shop")
    data = next((p for p in shop.report(db)["products"] if p["id"] == product), None)
    if not data or data["published"] is not True or not data["price"] or not data["price"]["minor"]:
        raise Refused("Falta una ficha publicada con precio confirmado")
    file = data.get("checked_file")
    if (not file or file["sha256"] != row["sha256"] or not data.get("files")
            or data["files"]["count"] != 1
            or shop.day(file["checked"]) < now().date() - timedelta(days=7)):
        raise Refused("Contrasta la descarga única con el candidato de Review en /shop file")
    if data.get("destination") != destination:
        raise Refused("La URL no está verificada por el catálogo. Actualiza /shop sync.")
    return dict(product=product, destination=destination, fingerprint=shop.fingerprint(data),
                copy_hash=data.get("copy_hash"), price=data["price"])


def _proof(value):
    if not re.fullmatch(r"ref-[A-Za-z0-9_-]{6,80}", value):
        raise Refused("Indica ref- y una referencia privada sin datos del comprador")
    return value


def _request(db, q, row, product, url, proof):
    _current(db, q, row)
    destination = _destination(url.partition("?")[0])
    if url != organic.tracking(row["id"], row["channel"], destination):
        raise Refused("Contrasta el enlace largo exacto del panel con /marketing link")
    listing = _listing(db, q, row, product, destination)
    if row["state"] == "requested":
        old = db.get(row["approval"])
        if old["status"] in ("pending", "approved") and old["expires_at"] > now().isoformat():
            raise Refused("Ya hay una solicitud vigente")
        if old["status"] == "claimed":
            raise Refused("Entrega anterior sin resolver")
    elif row["state"] != "draft":
        raise Refused("Campaña fuera de borrador")
    scope = dict(purpose=ORGANIC_PLACEMENT, campaign=row["id"], placement=row["placement"], channel=row["channel"],
                 verdict=row["verdict"], target=listing, utm=url, proof=_proof(proof), copy=row["copy"],
                 product=row["product"], version=row["version"], sha256=row["sha256"], placements=1)
    review_operations.campaign(q, dict(row, listing=listing, utm=url), guard=True)
    approval = db.propose("publish", scope, 0)
    row.update(state="requested", approval=approval["id"], listing=listing, utm=url)
    _save(db, q, row)
    return dict(approval=approval["id"], status="pending", external_action=False)


def _handoff(db, q, row):
    if row["state"] != "requested":
        raise Refused("Falta una propuesta pendiente de entrega")
    _current(db, q, row)
    review_operations.campaign(q, row, guard=True)
    listing = row["listing"]
    if listing != _listing(db, q, row, listing["product"], listing["destination"]):
        raise Refused("Ha cambiado la ficha comercial")
    for prior in _records(q).values():
        if prior["id"] == row["id"]:
            continue
        if prior["channel"] == row["channel"] and (prior["state"] == "handed_off" or
                prior.get("posted", "") > (now()-timedelta(days=7)).isoformat()):
            raise Refused("Una sola entrega por canal cada siete días")
    identifier = row["approval"]
    approval = db.get(identifier)
    scope = json.loads(approval["payload"])
    if (approval["kind"] != "publish" or approval["status"] != "approved" or approval["blocked"]
            or approval["expires_at"] <= now().isoformat() or scope.get("purpose") != ORGANIC_PLACEMENT
            or scope["campaign"] != row["id"] or scope["verdict"] != row["verdict"]
            or scope["target"] != listing or scope["copy"] != row["copy"] or scope["utm"] != row["utm"]):
        raise Refused("Falta autorización vigente para esta publicación exacta")
    tasks.check_assignment(q, identifier, now().isoformat())
    q("update approvals set status='claimed', claimed_at=? where id=?", now().isoformat(), identifier)
    row.update(state="handed_off")
    _save(db, q, row)
    return dict(state=row["state"], placement=row["placement"], expires=approval["expires_at"],
                instructions="Una publicación manual sin gasto. No contactar ni modificar la tienda.",
                text=row["copy"] + "\n" + row["utm"], published=False)


def _posted(db, q, row, proof):
    if row["state"] != "handed_off":
        raise Refused("Falta la entrega autorizada")
    db.check_claim(row["approval"], {"publish"})
    _current(db, q, row, historical=True)
    db.finish(row["approval"], 0, "https://gumroad.com/dashboard/utm_links#" + _proof(proof),
              marketing_checked=True)
    row.update(state="observing", posted=now().isoformat(), publication_proof=proof)
    _save(db, q, row)


def _metrics(db, q, row, args):
    if row["state"] != "observing":
        raise Refused("No hay una publicación confirmada")
    end, clicks, views, starts, paid, refunds, ref = args
    if not (shop.day(row["posted"][:10]) <= shop.day(end) <= now().date()) or len(end) != 10:
        raise Refused("Corte fuera del periodo")
    if not all(re.fullmatch(r"[0-9]{1,7}", x) for x in (clicks, paid, refunds, views if views != "-" else "0",
                                                          starts if starts != "-" else "0")):
        raise Refused("Usa recuentos enteros de la misma cohorte")
    metrics = organic.measure(int(clicks), None if views == "-" else int(views),
                              None if starts == "-" else int(starts), int(paid), int(refunds))
    metrics.update(end=end, reference=_proof(ref), source="seller_utm_attested")
    if row["metrics"] == metrics:
        return
    for old in finance._events(q, "marketing_measurement"):
        before = old["metrics"]
        if before["reference"] == ref:
            raise Refused("Justificante ya utilizado")
        if old["campaign"] == row["id"]:
            for key in ("end", "clicks", "views", "checkout_starts", "orders", "refunds"):
                if before[key] is not None and metrics[key] is not None and before[key] > metrics[key]:
                    raise Refused("El corte acumulado retrocede")
    db.audit(q, "marketing_measurement", campaign=row["id"], metrics=metrics)
    row.update(metrics=metrics)
    _save(db, q, row)


def _match(db, q, records, row, sale, ref):
    key = settlements._token(sale)
    if row["state"] != "observing" or not row["metrics"] or len(row["matches"]) >= row["metrics"]["orders"]:
        raise Refused("Falta un pedido atribuido sin conciliar")
    if any(key in r["matches"] for r in records.values()):
        raise Refused("Pedido ya atribuido")
    observed = q("select created_at from events where name='finance_pending' and id=?",
                 "finance_pending-" + key).fetchone()
    if not observed or observed["created_at"] < row["posted"]:
        raise Refused("La venta debe haberse observado tras la publicación")
    receipt = settlements._read(q, "finance_settled", key)
    if (not receipt or receipt["review_id"] != row["task"]
            or receipt["platform_product"] != settlements._token(row["listing"]["product"])):
        raise Refused("No hay liquidación de Finance para la versión y ficha indicadas")
    row["matches"].append(key)
    db.audit(q, "marketing_match", campaign=row["id"], sale=key, proof=_proof(ref))
    _save(db, q, row)


def _result(q, row):
    keys = set(row["matches"])
    returns = [v for v in finance._events(q, "finance_refund") if v["sale"] in keys]
    cleared = len(keys) - len(returns)
    metrics = row["metrics"]
    cash = finance.review_cash(q, row["task"])
    mature = bool(metrics and shop.day(metrics["end"]) >= shop.day(row["posted"][:10])+timedelta(days=14))
    action, advice = organic.diagnosis(metrics, mature, cleared)
    if cash and cash["alert"]:
        action, advice = "pause", "Finance alerta sobre la versión. Revisar liquidaciones y devoluciones."
    if metrics and (cleared > metrics["retained"] or len(returns) > metrics["refunds"]):
        action, advice = "pause", "Devoluciones incompatibles. Contrastar el corte con Finance."
    return dict(id=row["id"], channel=row["channel"], strategy=row["strategy"], listing=row["listing"],
                audience=row["audience"], metrics=metrics, mature=mature, state=row["state"],
                action=action, advice=advice, matched_retained=cleared,
                version_cash=cash, booked=False)


def _close(db, q, row):
    if row["state"] == "closed":
        return
    if row["state"] == "handed_off":
        approval = db.get(row["approval"])
        if not json.loads(approval["result"] or "{}").get("reference", "").startswith("void:"):
            raise Refused("Confirma la publicación o reconcilia la entrega como void antes de cerrar")
    if row["state"] == "requested":
        q("update approvals set status='cancelled' where id=? and status in ('pending','approved')",
          row["approval"])
    row.update(state="closed")
    row["result"] = _result(q, row)["action"]
    _save(db, q, row)


def command(memory, instruction, actor="simulation"):
    args = instruction.split()
    if not args or args == ["help"]:
        return HELP
    if args == ["pilot"]:
        return organic.PILOT.copy()
    settlements.operator(memory, actor)
    with memory.transaction() as q:
        db = BoundMemory(q)
        db.mode = memory.mode
        records = _records(q)
        if args == ["eligible"]:
            available = []
            for item in studio._versions(q):
                try:
                    _approved(db, q, item["review_id"])
                except Refused:
                    continue
                available.append({k: item[k] for k in ("product_id", "version", "review_id")})
            return available
        if args == ["list"]:
            return [dict(id=r["id"], task=r["task"], channel=r["channel"], state=r["state"])
                    for r in records.values()]
        if args[0] == "compare" and len(args) == 2:
            return organic.compare([_result(q, r) for r in records.values() if r["task"] == args[1]])
        db.require_running(q)
        if args[0] == "channels" and len(args) == 2:
            verdict, _ = _approved(db, q, args[1])
            return _channels(q, records, research.show(db, verdict["research_id"]), args[1])
        if args[0] == "plan" and len(args) == 4:
            row = _plan(db, q, records, *args[1:])
            return dict(id=row["id"], state=row["state"], goal=row["goal"])
        if len(args) < 2 or args[1] not in records:
            raise Refused(HELP)
        action, key, *params = args
        row = records[key]
        if action == "show" and not params:
            try:
                _current(db, q, row)
            except Refused:
                return dict(blocked=True, result=_result(q, row))
            return dict(row, result=_result(q, row))
        if action == "link" and len(params) == 1 and row["state"] == "draft":
            _current(db, q, row)
            return dict(proposed=organic.tracking(key, row["channel"], _destination(params[0])),
                        registered=False, instructions="Requiere alta autorizada en Analytics → Links")
        if action == "request" and len(params) == 4 and params[-1] == "CONFIRMO":
            return _request(db, q, row, *params[:-1])
        if action == "handoff" and not params:
            return _handoff(db, q, row)
        if action == "posted" and len(params) == 2 and params[-1] == "CONFIRMO":
            _posted(db, q, row, params[0])
        elif action == "metrics" and len(params) == 8 and params[-1] == "CONFIRMO":
            _metrics(db, q, row, params[:-1])
        elif action == "match" and len(params) == 3 and params[-1] == "CONFIRMO":
            _match(db, q, records, row, *params[:-1])
        elif action == "close" and not params:
            _close(db, q, row)
        else:
            raise Refused(HELP)
        review_operations.campaign(q, row)
        return _result(q, row)
