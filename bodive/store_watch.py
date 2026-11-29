"""Daily read-only Gumroad catalog monitoring."""
import json
import logging
from datetime import timedelta

from .memory import Refused, now
from .store import Store

LOGGER = logging.getLogger(__name__)


def latest(query, name):
    return query("select created_at, detail from events where name=? "
                 "order by created_at desc limit 1", name).fetchone()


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


def claim(memory):
    with memory.transaction() as query:
        if query("select stopped from control where id=1").fetchone()["stopped"]:
            return False
        configured = latest(query, "store_watch_setting")
        if configured and not json.loads(configured["detail"])["enabled"]:
            return False
        last = latest(query, "store_watch_started")
        if last and last["created_at"] > (now() - timedelta(hours=24)).isoformat():
            return False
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


def run(memory, telegram):
    if memory.mode != "live" or not claim(memory):
        return False
    try:
        client = Store(telegram.http)
        memory.store_query_slot()
        snapshot = client.products(include_price=True)
    except Refused:
        snapshot = None
        # Never send the exception text, which can contain provider details.
        state = "sin_acceso_o_consulta_fallida"
    else:
        state = "muestra_parcial" if snapshot["limited"] else "correcto"
    with memory.transaction() as query:
        outcome = latest(query, "store_watch_outcome")
        previous_status = json.loads(outcome["detail"])["status"] if outcome else None
        prior = latest(query, "store_watch_snapshot")
        memory.audit(query, "store_watch_outcome", status=state)
        if snapshot is not None:
            memory.audit(query, "store_watch_snapshot", snapshot=snapshot)
    LOGGER.info("Gumroad catalog check: %s", state)
    notes = []
    if snapshot is None:
        if state != previous_status:
            notes.append("No se pudo leer Gumroad. Usa /store para comprobar la conexión.")
    elif prior is None:
        notes.append(f"Catálogo inicial: {len(snapshot['rows'])} productos revisados.")
    else:
        notes.extend(changes(json.loads(prior["detail"])["snapshot"], snapshot))
        if previous_status == "sin_acceso_o_consulta_fallida":
            notes.insert(0, "Se ha recuperado el acceso al catálogo.")
    if state == "muestra_parcial" and state != previous_status:
        notes.append("La lectura es parcial. Las ausencias requieren comprobar el panel.")
    if notes:
        memory.check_running()
        telegram.send("BODIVE · Vigilancia Gumroad\n" + "\n".join(notes))
    return True
