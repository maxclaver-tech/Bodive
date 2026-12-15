"""Private, deterministic learning from Research, isolated UTM cohorts and Finance."""
from collections import Counter, defaultdict
from datetime import date
import re
from urllib.parse import urlsplit

from . import finance, organic, pilot_metrics, review, settlements, tasks
from .memory import Refused, now

PRODUCT = {"compatibility", "usability", "missing_feature"}
REASONS = PRODUCT | {"price", "checkout", "listing"}
STOP = set("from this that with have need want como para desde este esta sobre pero con una the and que por los las evidence evidencia source fuente".split())


def discovery(market):
    """Terms from buyer notes are editorial leads. Never copy a note to public text."""
    latest = {}
    for entry in sorted(market["evidence"], key=lambda e: e["observed"]):
        if entry["current"]:
            latest[entry["kind"], entry["url"]] = entry
    vendors = {e["origin"] for e in latest.values() if e["kind"] in {"offer", "supplier"}}
    terms, communities = defaultdict(set), {}
    for entry in latest.values():
        domain, kind = entry["origin"], entry["kind"]
        if kind not in {"need", "intent", "channel"} or domain in vendors:
            continue
        if kind != "channel":
            words = [w for w in re.findall(r"\b[^\W\d_]{4,24}\b", entry["note"].casefold()) if w not in STOP]
            for phrase in words + [a+" "+b for a, b in zip(words, words[1:])]:
                terms[phrase].add(domain)
        group = re.match(r"^/r/([a-zA-Z0-9_]{2,30})(?:/|$)", urlsplit(entry["url"]).path)
        if kind == "channel" or (group and domain == "reddit.com"):
            name = entry["series"] if kind == "channel" else "r/"+group[1]
            communities[name, domain] = dict(name=name, host=domain, observed=entry["observed"])
    top = sorted(terms, key=lambda t: (-len(t.split()), -len(terms[t]), t))
    return dict(terms=[dict(term=t, sites=len(terms[t])) for t in top if len(terms[t]) >= 2][:6],
                communities=list(communities.values())[:4], segments=market["segments"][:4],
                search_volume=None, use="Pistas internas. Contrastar lenguaje, reglas y encaje en Research.")


def pricing(market, currency, minor):
    prices = market["prices"].get(currency, []) if currency in {"EUR", "USD"} else []
    position = None
    if prices:
        position = "below" if minor < min(prices) else "above" if minor > max(prices) else "within"
    return dict(currency=currency, minor=minor, asking_range=[min(prices), max(prices)] if prices else None,
                observations=len(prices), position=position, automatic_change=False)


def market_for(q, study):
    from . import intelligence
    return intelligence.evaluate(dict(study, as_of=now().date().isoformat()),
                                 intelligence.history(q)[study["dossier_id"]])


def brief(q, item, study, channels):
    market = market_for(q, study)
    choice = next((r for r in channels if not r["paused"]), None)
    if not choice:
        raise Refused("Sin variantes disponibles. Consulta /marketing channels")
    draft = organic.content(item, study, choice["channel"], choice["next_strategy"])
    estimate = study["estimates"]
    leads = discovery(market)
    terms = [t["term"] for t in leads["terms"] if " " in t["term"]]
    if terms:
        leads["seo_check"] = [t for t in terms if t not in draft["seo"]["title"].casefold()][:2]
    return dict(product=item["product"], version=item["version"], research=study["report_id"],
                buyer=dict(audience=draft["audience"], need=draft["problem"], positioning=draft["positioning"]),
                leads=leads, listing_draft=draft["seo"], organic_draft=draft["copy"],
                hypothetical_price=pricing(market, estimate["currency"], estimate["price_cents"]),
                launch=dict(channel=choice["channel"], strategy=choice["next_strategy"], cost_cents=0,
                            hypothesis=draft["hypothesis"], checkpoints=organic.PILOT["checkpoints"],
                            goal=organic.PILOT["goal"], authorization=False,
                            checks=["Verificar canal propio, idioma, precio y descarga",
                                    "Contrastar UTM exclusivo y pedir autorización exacta",
                                    "Contrastar pedidos y devoluciones con Finance"]),
                retention="Incluir el ejemplo inicial y la guía de actualización en el producto. Medir devoluciones.")


def offers(primary, other, first, second):
    if (primary["product_id"] == other["product_id"] or primary["recipe"] == other["recipe"]
            or primary["audience"].strip().casefold() != other["audience"].strip().casefold()
            or first["hypotheses"]["problem"].casefold() == second["hypotheses"]["problem"].casefold()):
        raise Refused("Se requieren productos complementarios para el mismo público")
    estimates = [s["estimates"] for s in (first, second)]
    if any(e["margin_cents"] <= 0 or e["currency"] != "EUR" for e in estimates):
        raise Refused("Revisar margen y moneda con Finance")
    return dict(status="hypothesis", audience=primary["audience"], tasks=[primary["review_id"], other["review_id"]],
                cross_sell=dict(after=primary["product"], suggest=other["product"],
                                need=second["hypotheses"]["problem"], placement="guía de uso opcional"),
                bundle=dict(components=[primary["product"], other["product"]],
                            separate_estimates_eur_cents=sum(e["price_cents"] for e in estimates),
                            price=None, checks=["licencias", "utilidad conjunta", "margen", "Review", "permiso"]),
                authorized=False)


def receipts(q, row):
    keys = set(row["matches"])
    if not keys:
        return dict(matched=0, returned=0, net_eur_cents=None)
    paid = [p for p in finance._events(q, "finance_settled") if p["sale"] in keys]
    refunds = [r for r in finance._events(q, "finance_refund") if r["sale"] in keys]
    if (len(keys) != len(row["matches"]) or {p["sale"] for p in paid} != keys
            or len(keys) != len(paid) or any(r["mode"] != row["mode"] for r in refunds)
            or any(p["review_id"] != row["task"] or p["mode"] != row["mode"] or
                   p["platform_product"] != settlements._token(row["listing"]["product"]) for p in paid)):
        raise Refused("Atribución incompatible con Finance")
    return dict(matched=len(keys), returned=len(refunds),
                net_eur_cents=sum(p["net"] for p in paid) - sum(r["cents"] for r in refunds))


def funnel(metrics, cash):
    if not metrics:
        return None
    clicks, starts, orders = (metrics[k] for k in ("clicks", "checkout_starts", "orders"))
    complete = cash["matched"] == orders and cash["returned"] == metrics["refunds"]
    return dict(clicks=clicks, started=starts, ordered=orders, declared_refunds=metrics["refunds"],
                before_checkout=clicks-starts if starts is not None else None,
                abandoned=starts-orders if starts is not None else None,
                checkout_rate=orders/starts if starts else None, declared_conversion=metrics["conversion"],
                reconciled=complete, retained_conversion=metrics["retained_conversion"] if clicks and complete else None,
                return_rate=metrics["refunds"]/orders if orders else None)


def evidence(q, row, reason, ref, actor):
    if not row.get("posted") or reason not in REASONS:
        raise Refused("Se requiere publicación confirmada y motivo conocido")
    key = review._digest(ref.casefold())
    data = dict(campaign=row["id"], reason=reason, ref=ref, actor=actor)
    prior = review._get(q, "marketing_evidence", key)
    if prior == data:
        return
    used = [e["metrics"]["reference"] for e in finance._events(q, "marketing_measurement")]
    used += [e["proof"] for e in finance._events(q, "marketing_match")]
    used += [r.get("publication_proof", "") for r in finance._events(q, "marketing_campaign")]
    if prior or any(r.casefold() == ref.casefold() for r in used):
        raise Refused("Se necesita una evidencia específica distinta")
    review._save(q, "marketing_evidence", key, data)


def retention(row, cash, counts):
    first_use = ("Comparar la tarifa de un proyecto antes y después de las revisiones en una copia."
                 if row["seo"]["keyword"] == "client profitability tracker for Excel"
                 else "Registrar una línea base y repetir el ejercicio a los siete días.")
    if counts["compatibility"]:
        follow_up = "Mostrar requisitos y prueba de apertura antes de la compra."
    elif counts["usability"] or cash["returned"]:
        follow_up = "Revisar el inicio rápido y contrastar devoluciones de la próxima versión."
    elif cash["matched"]:
        follow_up = "Proponer un ejemplo reutilizable dentro de la guía y registrar cambios por versión."
    else:
        follow_up = "Validar el primer uso sin ayuda antes de ampliar la oferta."
    return dict(first_use=first_use, next_step=follow_up, repeat_purchase_rate=None, contact=False)


def ticket(task):
    return "conversion-"+review._digest(task)


def record(db, q, row, result):
    """One immutable observation per distinct cut, one Studio investigation per version."""
    counts = Counter(e["reason"] for e in finance._events(q, "marketing_evidence") if e["campaign"] == row["id"])
    cash = result["attribution"]
    stages = funnel(row["metrics"], cash)
    loss = (stages and result["mature"] and stages["reconciled"]
            and stages["clicks"] >= pilot_metrics.MIN_VISITS and stages["retained_conversion"] < .01)
    reason = next((r for r in sorted(PRODUCT) if counts[r] >= 2 and (loss or cash["returned"])), None)
    key = ticket(row["task"])
    job = tasks._tasks(q).get(key)
    if job and job.get("binding", {}).get("review_id") != row["task"]:
        raise Refused("Tarea de conversión incompatible")
    if reason and not job:
        job = tasks.add(db, key, "studio", f"Investigar {reason} en {row['product_id']} v{row['version']} · {row['id']}",
                        7, "Reproducir el problema y proponer mejora a Review o documentar descarte. Sin fabricar.",
                        binding=dict(role="conversion", report_id=row["research_id"], campaign=row["id"],
                                     review_id=row["task"], reason=reason, sha256=row["sha256"]))
    lesson = result["advice"]
    if job and job["state"] != "completed":
        lesson = "Revisar con Studio antes de otro ensayo. No se presupone la causa."
    elif counts["checkout"] and stages and stages["abandoned"]:
        lesson += " Contrastar el paso a pago con las incidencias."
    elif counts["price"]:
        lesson += " Contrastar precio con ofertas comparables sin aplicar descuentos."
    elif counts["listing"]:
        lesson += " Aclarar formato y primer uso en la vista previa."
    entry = dict(campaign=row["id"], task=row["task"], version=row["version"], mode=row["mode"],
                 hypothesis=row["hypothesis"], goal=row["goal"], channel=row["channel"], strategy=row["strategy"],
                 state=row["state"], action=result["action"], mature=result["mature"], funnel=stages,
                 cut=row["metrics"], attributed=cash, reasons=dict(counts), lesson=lesson,
                 studio=job["id"] if job else None, studio_state=job["state"] if job else None,
                 retention=retention(row, cash, counts),
                 authorized=False)
    fingerprint = review._digest(entry)
    previous = review._get(q, "marketing_experiment", fingerprint)
    if previous:
        return previous
    entry.update(at=now().isoformat(), fingerprint=fingerprint)
    review._save(q, "marketing_experiment", fingerprint, entry)
    return entry


def history(q, key):
    rows = [e for e in finance._events(q, "marketing_experiment") if e["campaign"] == key]
    return dict(total=len(rows), latest=[{k: row[k] for k in ("at", "state", "action", "lesson", "attributed")}
                                         for row in rows[-5:]])


def duration(row):
    return (date.fromisoformat(row["metrics"]["end"])-date.fromisoformat(row["posted"][:10])).days
