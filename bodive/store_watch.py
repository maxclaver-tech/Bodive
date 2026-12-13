"""Daily read-only Gumroad catalog monitoring."""
import json
import logging
from datetime import timedelta

from .memory import Refused, now
from .store import Store
from .store_sync import catalog, issues, latest, read, sync_sales

LOGGER = logging.getLogger(__name__)


def setting(memory, enabled=None):
    with memory.transaction() as query:
        if enabled is not None:
            if enabled:
                memory.require_running(query)
            memory.audit(query, "store_watch_setting", enabled=enabled)
        configured = latest(query, "store_watch_setting")
        last = latest(query, "store_watch_started")
        outcome = latest(query, "store_watch_outcome")
        return {"enabled": configured is None or json.loads(configured["detail"])["enabled"],
                "last_attempt": last["created_at"] if last else None,
                "outcome": json.loads(outcome["detail"])["status"] if outcome else None}


def claim(memory, *, manual=False):
    with memory.transaction() as query:
        if query("select stopped from control where id=1").fetchone()["stopped"]:
            return False
        configured = latest(query, "store_watch_setting")
        if configured and not json.loads(configured["detail"])["enabled"]:
            return False
        last = query("select name,created_at from events where name in "
                     "('store_sync_attempt','store_sales_sync','store_sales_retry') "
                     "order by created_at desc limit 1").fetchone()
        timestamp = now()
        if last and last["created_at"] > (timestamp - timedelta(hours=1 if manual else 24)).isoformat():
            # Once per interrupted cycle, resume only the sales GET after a saved catalog.
            if (last["name"] == "store_sync_attempt"
                    and last["created_at"] < (timestamp - timedelta(minutes=2)).isoformat()):
                outcome = latest(query, "store_watch_outcome")
                if (outcome and outcome["created_at"] >= last["created_at"]
                        and json.loads(outcome["detail"])["status"] in ("correcto", "muestra_parcial")):
                    memory.audit(query, "store_sales_retry")
                    return "sales"
            return False
        memory.audit(query, "store_sync_attempt")
        memory.audit(query, "store_watch_started")
        return True


def price_label(price):
    return f"{price['minor']} unidades menores ({price['currency']})" if price else "precio desconocido"


def caption(row):
    state = {True: "publicado", False: "no publicado", None: "estado desconocido"}[row["published"]]
    return f"{row['name']} ({row['id']}) · {state} · {price_label(row['price'])}"


def changes(before, after):
    old = {row["id"]: row for row in before["rows"]}
    new = {row["id"]: row for row in after["rows"]}
    notes = []
    for identifier, product in new.items():
        previous = old.get(identifier)
        if previous is None:
            notes.append("Detectado: " + caption(product))
            continue
        for field in ("files", "sales_count", "sales_usd_cents"):
            if field in previous and product.get(field) != previous[field]:
                notes.append(f"{product['name']} · cambio en {field}. Consulta /shop.")
        if product["name"] != previous["name"]:
            notes.append(f"Nombre: {previous['name']} → {product['name']} ({identifier})")
        if product["published"] is not None and product["published"] != previous["published"]:
            notes.append("Visibilidad: " + caption(product))
        if product["price"] and product["price"] != previous["price"]:
            notes.append(f"Precio de {product['name']} ({identifier}): "
                         f"{price_label(previous['price'])} → {price_label(product['price'])}")
    if not after["limited"]:
        notes.extend("Ya no figura en el catálogo: " + caption(row)
                     for identifier, row in old.items() if identifier not in new)
    return notes


def run(memory, telegram, *, manual=False):
    if memory.mode != "live":
        return False
    work = claim(memory, manual=manual)
    if not work:
        return False
    if work == "sales":
        notes = sync_sales(memory, Store(telegram.http))
        if notes:
            memory.check_running()
            telegram.send("BODIVE · Vigilancia Gumroad\n" + "\n".join(notes))
        return True
    try:
        client = Store(telegram.http)
        snapshot = catalog(memory, client)
    except Refused:
        snapshot = None
        # Never send the exception text, which can contain provider details.
        state = "sin_acceso_o_consulta_fallida"
    else:
        state = "muestra_parcial" if snapshot["limited"] else "correcto"
    with memory.transaction() as query:
        memory.require_running(query)
        outcome = latest(query, "store_watch_outcome")
        previous_status = json.loads(outcome["detail"])["status"] if outcome else None
        prior = latest(query, "store_watch_snapshot")
        memory.audit(query, "store_watch_outcome", status=state)
        previous = json.loads(prior["detail"])["snapshot"] if prior else None
        if snapshot is not None and snapshot != previous:
            memory.audit(query, "store_watch_snapshot", snapshot=snapshot)
    LOGGER.info("Gumroad catalog check: %s", state)
    notes = []
    if snapshot is None:
        if state != previous_status:
            notes.append("No se pudo leer Gumroad. Usa /store para comprobar la conexión.")
    elif prior is None:
        notes.append(f"Catálogo inicial: {len(snapshot['rows'])} productos revisados.")
    else:
        notes.extend(changes(previous, snapshot))
        if previous_status == "sin_acceso_o_consulta_fallida":
            notes.insert(0, "Se ha recuperado el acceso al catálogo.")
    if state == "muestra_parcial" and state != previous_status:
        notes.append("La lectura es parcial. Las ausencias requieren comprobar el panel.")
    if snapshot is not None:
        known = issues(previous) if previous else []
        notes.extend(note for note in issues(snapshot) if note not in known)
        notes.extend(sync_sales(memory, client))
    else:
        with memory.transaction() as query:
            status = read(query, "store_sales_sync")
            memory.audit(query, "store_sales_sync", **dict(status, state="not_attempted"))
    if notes:
        memory.check_running()
        telegram.send("BODIVE · Vigilancia Gumroad\n" + "\n".join(notes))
    return True
