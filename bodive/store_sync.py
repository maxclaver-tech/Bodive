"""Incremental, read-only Gumroad observations. Nothing here posts to Finance."""
from collections import Counter
from datetime import date, timedelta
import json
import re

from .memory import Refused, now
from .settlements import _token
from .store import product_price, sale_state

TRACKER = "Monthly Client Profitability Tracker"


def latest(query, name):
    return query("select created_at, detail from events where name=? "
                 "order by created_at desc limit 1", name).fetchone()


def read(query, name):
    row = latest(query, name)
    return json.loads(row["detail"]) if row else {}


def catalog(memory, client):
    memory.store_query_slot()
    snapshot = client.products(include_price=True, detailed=True)
    rows = snapshot["rows"]
    if len({r["id"] for r in rows}) != len(rows):
        raise Refused("Catálogo ambiguo")
    # Prefer the target when the index omits file metadata. One extra GET at most.
    target = next((r for r in rows if r["name"] == TRACKER), rows[0] if rows else None)
    if target and target["files"] is None:
        try:
            memory.store_query_slot()
            detail = client.product(target["id"], include_price=True, detailed=True)
            target.update({k: v for k, v in detail.items() if v is not None})
        except Refused:
            pass  # The index remains useful. Unknown files require the owner.
    return snapshot


def issues(snapshot):
    alerts = []
    for row in snapshot["rows"]:
        label = row["name"]
        if row["published"] is None or not row["price"]:
            alerts.append(label + " · revisar visibilidad o precio")
        if label == TRACKER and (row["price"] != dict(minor=1200, currency="USD")
                                 or row["published"] is not True):
            alerts.append(label + " · comprobar publicación y precio de 12 USD")
        # Legacy snapshots predate file metadata. First observation is a baseline.
        if "files" not in row:
            continue
        if row["files"] is None:
            alerts.append(label + " · verificar archivo en el panel")
        elif not row["files"]["count"]:
            alerts.append(label + " · lista de archivos vacía, revisar entrega")
    return alerts


def observation(item):
    if not isinstance(item, dict):
        raise Refused("Venta ilegible")
    price = product_price(item)
    return _token(item.get("id")), dict(platform_product=_token(item.get("product_id")),
        state=sale_state(item), currency=price["currency"] if price else None,
        amount_minor=price["minor"] if price else None)


def previous(query):
    sales = {}
    for row in query("select detail from events where name='store_sales_delta' order by created_at"):
        sales.update(json.loads(row["detail"])["changes"])
    return sales


def sync_sales(memory, client):
    today = now().date()
    with memory.transaction() as query:
        status = read(query, "store_sales_sync")
    job = status.get("continuation")
    if not job:
        full = status.get("full")
        refresh = not full or today - date.fromisoformat(full) >= timedelta(days=7)
        job = dict(start=today.isoformat(), params={} if refresh else {
            "after": (date.fromisoformat(status["through"]) - timedelta(days=2)).isoformat()})
    batch = {}
    full_scan = "after" not in job["params"]
    try:
        for _ in range(2):
            memory.store_query_slot()
            data = client.get("sales", job["params"])
            if len(data["sales"]) > 100:
                raise Refused("Página inesperada")
            for item in data["sales"]:
                key, value = observation(item)
                if key in batch and batch[key] != value:
                    raise Refused("Venta contradictoria")
                batch[key] = value
            cursor = data.get("next_page_key")
            if not cursor and not data.get("next_page_url"):
                status["through"] = job["start"]
                if "after" not in job["params"]:
                    status["full"] = job["start"]
                status.update(continuation=None, state="complete")
                break
            if (not isinstance(cursor, str) or not re.fullmatch(r"[a-zA-Z0-9_+=/.-]{1,512}", cursor)
                    or cursor == job["params"].get("page_key")):
                raise Refused("Revisar paginación en el panel")
            job["params"]["page_key"] = cursor
        else:
            status.update(continuation=job, state="partial")
    except Refused:
        # Keep the last checkpoint. Never turn a failed request into an empty page.
        with memory.transaction() as query:
            status = read(query, "store_sales_sync")
        batch.clear()
        status["state"] = "unavailable"
    with memory.transaction() as query:
        memory.require_running(query)
        before = read(query, "store_sales_sync")
        stored = previous(query)
        if full_scan and status["state"] == "partial":
            memory.audit(query, "store_sales_page", start=job["start"], keys=sorted(batch))
        if full_scan and status["state"] == "complete":
            seen = set(batch)
            if before.get("continuation"):
                for row in query("select detail from events where name='store_sales_page' and created_at>=?",
                                 job["start"]):
                    page = json.loads(row["detail"])
                    if page["start"] == job["start"]:
                        seen.update(page["keys"])
            for key in stored.keys() - seen:
                batch[key] = dict(stored[key], state="missing")
        delta = {k: v for k, v in batch.items() if v != stored.get(k)}
        if delta:
            memory.audit(query, "store_sales_delta", changes=delta)
        memory.audit(query, "store_sales_sync", **status)
    notes = []
    if delta:
        notes.append(f"Ventas nuevas o modificadas · {len(delta)}. Contrastar /shop y /finance pending.")
    if status["state"] != before.get("state") and (before or status["state"] != "complete"):
        notes.append("Lectura de ventas · " + status["state"] + ". Consultar /shop.")
    return notes


def reconcile(query, sales, complete):
    counts, gross = Counter(), Counter()
    pending, settled, reversed_keys = {}, set(), set()
    for row in query("select name, detail from events where name in "
                     "('finance_pending','finance_settled','finance_void','finance_refund')"):
        data = json.loads(row["detail"])
        key = data["sale"]
        if row["name"] == "finance_pending":
            pending[key] = data
        elif row["name"] == "finance_settled":
            settled.add(key)
        else:
            reversed_keys.add(key)
    for key, sale in sales.items():
        state = sale["state"]
        other = pending.get(key)
        if state == "sale" and sale["amount_minor"]:
            gross[sale["currency"]] += sale["amount_minor"]
        if other and any(other[k] != sale[k] for k in ("platform_product", "currency", "amount_minor")):
            counts["mismatch"] += 1
        elif state == "missing":
            counts["missing_on_platform"] += 1
        elif state in ("unknown", "disputed_or_partial", "test") or not sale["amount_minor"]:
            counts["review" if other or state != "test" else "test"] += 1
        elif state == "refunded":
            counts["reversed" if key in reversed_keys else "review_refund"] += 1
        elif key in reversed_keys:
            counts["mismatch"] += 1
        else:
            counts["settled" if key in settled else "pending" if other else "unmatched"] += 1
    if complete and pending.keys() - sales.keys():
        counts["missing_on_platform"] += len(pending.keys() - sales.keys())
    return dict(observed=len(sales), gross_minor=dict(gross), finance=dict(counts), booked=False)
