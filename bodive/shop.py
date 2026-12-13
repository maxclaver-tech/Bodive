"""Private operator interface for cached observations and dashboard evidence."""
from datetime import date, timedelta
from hashlib import sha256
import json
import re

from . import store_sync as sync, tasks
from .memory import Refused, canonical, now
from .pilot_metrics import MIN_VISITS
from .store import PRODUCT_ID

HELP = """Gumroad · /shop [report] · /shop sync · /shop inspect PRODUCTO
/shop metrics PRODUCTO DESDE HASTA VISTAS VENTAS CONFIRMO (fechas UTC AAAA-MM-DD)
/shop file PRODUCTO SHA256 BYTES CONFIRMO · declaración tras comprobar descarga
/shop draft PRODUCTO_STUDIO VERSIÓN USD PRECIO_MENOR | título | descripción
/shop update PRODUCTO | título | descripción
/shop discount PRODUCTO PORCENTAJE CÓDIGO HASTA
Devoluciones · /storerefund VENTA o /shop checkrefund VENTA para investigar. Sin cambios automáticos."""


def fingerprint(row):
    fields = [row.get(k) for k in ("id", "published", "name", "price", "files")]
    return sha256(canonical(fields).encode()).hexdigest()


def day(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise Refused("Fecha incorrecta") from None


def target(query, identifier):
    snapshot = sync.read(query, "store_watch_snapshot").get("snapshot", {})
    for row in snapshot.get("rows", []):
        if row["id"] == identifier:
            return row
    raise Refused("Producto ausente de la última lectura. Consulta /shop sync")


def assessment(metrics):
    if not metrics or day(metrics["end"]) < now().date() - timedelta(days=31):
        return "faltan estadísticas recientes"
    if metrics["views"] < MIN_VISITS:
        return "muestra insuficiente"
    return "bajo rendimiento, revisar oferta" if not metrics["sales"] else "con ventas, comprobar cobro"


def report(memory):
    with memory.transaction() as query:
        outcome = sync.latest(query, "store_watch_outcome")
        snapshot = sync.read(query, "store_watch_snapshot").get("snapshot")
        status = sync.read(query, "store_sales_sync")
        result = dict(catalog_attempt=outcome["created_at"] if outcome else None,
                      catalog_status=json.loads(outcome["detail"])["status"] if outcome else "unknown",
                      sales_status=status.get("state", "unknown"), through=status.get("through"),
                      full=status.get("full"), sales=None, products=[], alerts=[])
        if status.get("through") or status.get("continuation"):
            sales = sync.previous(query)
            result["sales"] = sync.reconcile(query, sales, status["state"] == "complete")
        if not snapshot:
            return result
        result["alerts"] = sync.issues(snapshot)
        evidence = {}
        result["previous_links"] = []
        for record in query("select detail from events where name='shop_dashboard' order by created_at"):
            data = json.loads(record["detail"])
            if data.get("kind") == "utm_history":
                result["previous_links"].append(data)
                continue
            key = data["product"], data["kind"]
            if data.get("end", "") >= evidence.get(key, {}).get("end", ""):
                evidence[key] = data
        for row in snapshot["rows"]:
            if result["sales"] is not None:
                product_key = sha256(row["id"].encode()).hexdigest()
                matching = [sale for sale in sales.values() if sale["platform_product"] == product_key]
                row["observations"] = len(matching)
                if (status["state"] == "complete" and row.get("sales_count") is not None
                        and row["sales_count"] > len(matching)):
                    result["alerts"].append(row["name"] + " · contrastar contador y pedidos")
            metrics = evidence.get((row["id"], "metrics"))
            file = evidence.get((row["id"], "file"))
            if file and file["listing"] != fingerprint(row):
                file = None
                result["alerts"].append(row["name"] + " · repetir comprobación de descarga")
            result["products"].append(dict(row, dashboard=metrics, checked_file=file,
                                           performance=assessment(metrics)))
        return result


def command(memory, telegram, instruction):
    from . import store_watch
    from .store_tasks import StoreTasks
    from .supervisor import notify
    if instruction == "help":
        return HELP
    if instruction in ("", "report", "sync"):
        prefix = ""
        if instruction == "sync" and not store_watch.run(memory, telegram, manual=True):
            prefix = "Sin consulta nueva. Revisa modo, pausa, parada o intervalo mínimo de 1 h.\n"
        return prefix + json.dumps(report(memory), indent=2, ensure_ascii=False)
    if memory.mode != "live":
        raise Refused("Requiere el supervisor de producción")
    if m := re.fullmatch(rf"checkrefund ({PRODUCT_ID})", instruction):
        key = sha256(m[1].encode()).hexdigest()[:24]
        task = tasks.add(memory, "shop-refund-" + key, "finance",
                         "Verificar solicitud Gumroad " + key, 9,
                         "Revisar comprador en panel privado, importe, motivo, estado y liquidación. "
                         "Registrar solo referencia opaca. Sin contacto, reembolso ni asiento.")
        return f"{task['id']} · {task['state']} · {task['expected']} https://gumroad.com/customers"
    if instruction.split()[0] in ("discount", "draft", "update"):
        row = StoreTasks(memory, telegram.http).prepare(instruction)
        notify(memory, telegram, row["id"])
        return "Propuesta privada. Sin ejecución."
    match = re.fullmatch(rf"(inspect|metrics|file) ({PRODUCT_ID})(?: (.*))?", instruction)
    if not match:
        raise Refused(HELP)
    kind, identifier, rest = match.groups()
    return dashboard(memory, kind, identifier, rest or "")


def dashboard(memory, kind, identifier, rest):
    today = now().date()
    if kind == "inspect" and not rest:
        key = "shop-" + sha256(identifier.encode()).hexdigest()[:16] + "-" + today.isoformat()
        task = tasks.add(memory, key, "marketing", "Comprobar Gumroad " + identifier, 7,
                         "Solo lectura. Revisar ficha pública, precio, descarga del vendedor, ventas y "
                         "estadísticas UTC. Registrar /shop file y /shop metrics. Sin compra ni cambios.")
        return f"{task['id']} · {task['state']} · {task['expected']} https://gumroad.com/products"
    data = dict(kind=kind, product=identifier, checked=today.isoformat(), source="owner")
    if kind == "metrics" and (m := re.fullmatch(
            r"(\d{4}-\d\d-\d\d) (\d{4}-\d\d-\d\d) ([0-9]{1,9}) ([0-9]{1,9}) CONFIRMO", rest)):
        if not day(m[1]) <= day(m[2]) <= today:
            raise Refused("Periodo inválido")
        data.update(start=m[1], end=m[2], views=int(m[3]), sales=int(m[4]))
    elif kind == "file" and (m := re.fullmatch(r"([a-f0-9]{64}) ([1-9][0-9]{0,11}) CONFIRMO", rest)):
        data.update(sha256=m[1], bytes=int(m[2]))
    else:
        raise Refused(HELP)
    with memory.transaction() as query:
        memory.require_running(query)
        row = target(query, identifier)
        if kind == "file":
            data.update(listing=fingerprint(row))
        memory.audit(query, "shop_dashboard", **data)
    return "Comprobación del propietario registrada sin asientos."
