"""Private market intelligence. Reads evidence, never dereferences operator URLs."""

import json
import re
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlsplit

from . import (
    campaigns,
    discovery,
    finance,
    gaming,
    pilot_metrics,
    research,
    review,
    strategy,
    trading,
)
from .memory import BoundMemory, Refused, now

HELP = """/research intel ID · /research compare ID ID [hasta 5] · /research archive HUELLA [PÁGINA]
/research signal ID TIPO FECHA REGIÓN SERIE VALOR URL | evidencia
Tipos segment, channel, barrier, technology, population, monthly. Ver docs/intelligence.md.
/research library [studio|trading|gaming] · /research pulse · /company cases"""
TTL = {"segment": 365, "channel": 90, "barrier": 90, "technology": 90, "population": 1460}
DAYS = {"need": 365, "intent": 365, **TTL}
LABEL = r"[a-z0-9][a-z0-9_.-]{0,39}"


def host(row):
    return urlsplit(row["url"]).hostname.removeprefix("www.")


def signal(db, q, key, args, note):
    db.require_running(q)
    if len(args) != 6:
        raise Refused(HELP)
    kind, observed, region, series, value, url = args
    brief, sources = research._records(q, key)
    if not brief or kind not in {*TTL, "monthly"}:
        raise Refused("Indica una ficha comercial y un tipo de señal válidos")
    try:
        day = date.fromisoformat(observed)
    except ValueError:
        raise Refused("Fecha incorrecta") from None
    if (
        day > now().date()
        or day.isoformat() != observed
        or not re.fullmatch("[A-Z]{2}", region)
        or not re.fullmatch(LABEL, series)
    ):
        raise Refused("Usa fecha UTC, región de dos letras o ZZ y serie sin espacios")
    url = research._url(url)
    if kind in {"population", "monthly"}:
        if not re.fullmatch("[0-9]{1,10}", value) or (kind == "population" and int(value) == 0):
            raise Refused("Se requiere una magnitud entera válida")
        value = int(value)
        if kind == "monthly" and (day.day != 1 or day >= now().date().replace(day=1)):
            raise Refused("Usa el primer día de un mes completo")
    elif kind == "technology":
        if not re.fullmatch(LABEL, value):
            raise Refused("Versión incorrecta")
    elif value != "-":
        raise Refused("Usa - cuando no hay magnitud")
    if kind == "segment" and not any(
        s["url"] == url and s["observed"] == observed and s["kind"] in {"need", "intent"}
        for s in sources.values()
    ):
        raise Refused("Segmenta solo una necesidad o intención de la misma fecha y URL")
    row = dict(
        kind=kind,
        observed=observed,
        region=region,
        series=series,
        value=value,
        url=url,
        note=research._text(note),
        provenance="operator_reported",
    )
    # Each series has a stable origin. A buyer signal cannot count in two regions.
    identity = [key, kind, url] if kind == "segment" else [key, kind, region, series, observed]
    identifier = review._digest(identity)
    previous = review._get(q, "research_signal", identifier)
    if previous:
        if previous["record"] != row:
            raise Refused("Observación incompatible con la ya registrada")
        return "Señal ya registrada"
    history = [r["record"] for r in finance._events(q, "research_signal") if r["dossier_id"] == key]
    if len(history) >= 150:
        raise Refused("Límite de 150 señales adicionales por dosier")
    if kind != "segment" and any(
        (r["kind"], r["series"], r["region"]) == (kind, series, region) and host(r) != host(row) for r in history
    ):
        raise Refused("Usa una serie distinta para otro origen")
    review._save(q, "research_signal", identifier, dict(dossier_id=key, record=row))
    return "Señal guardada. No acredita compras ni derechos."


def history(q):
    """One pass across the shared log, including prior prices hidden by the latest view."""
    result = defaultdict(list)
    for row in q(
        "select detail from events where name in ('research_source','research_signal') order by created_at,id"
    ):
        data = json.loads(row["detail"])
        result[data["dossier_id"]].append(data["record"])
    return result


def seasonality(rows, today):
    # Compare like series over the last two complete 12-month windows, including observed zeroes.
    series = defaultdict(dict)
    for r in rows:
        day = date.fromisoformat(r["observed"])
        offset = (today.year - day.year) * 12 + today.month - day.month
        series[r["region"], r["series"]][offset] = r["value"]
    out = []
    for (region, name), points in sorted(series.items()):
        complete = set(range(1, 25)).issubset(points)
        peaks = []
        if complete:
            for i in range(1, 13):
                if all(
                    points[i + j] * 12 * 4 >= 5 * sum(points[n + j] for n in range(1, 13)) and points[i + j] > 0
                    for j in (0, 12)
                ):
                    peaks.append((today.month - i - 1) % 12 + 1)
        out.append(dict(region=region, series=name, complete=complete, recurring_peaks=sorted(peaks)))
    return out


def evaluate(study, history):
    today = date.fromisoformat(study["as_of"])
    groups = defaultdict(list)
    evidence = []
    for r in history:
        kind = r["kind"]
        age = (today - date.fromisoformat(r["observed"])).days
        role = {
            "need": "testimonial",
            "intent": "reported_intent",
            "offer": "asking_price",
            "rights": "terms_to_verify",
            "denied": "restriction",
            "supplier": "vendor_claim",
            "segment": "annotation",
            "population": "population_proxy",
        }.get(kind, kind)
        current = 0 <= age <= DAYS.get(kind, 30)
        rating = (
            "historical"
            if kind != "monthly" and not current
            else "anecdotal"
            if kind in {"need", "intent", "segment"}
            else "interested_party"
            if kind in {"supplier", "offer"}
            else "verify_original"
        )
        row = dict(
            r,
            origin=host(r),
            relevance=role,
            source_class=rating,
            current=current if kind != "monthly" else None,
        )
        evidence.append(row)
        if kind == "segment":
            if current:
                groups[kind, r["url"]].append(row)
        elif kind != "monthly":
            series = (r["region"], r["series"]) if "series" in r else r["url"]
            groups[kind, series].append(row)
    active, prices, changes, stale = defaultdict(list), [], [], []
    for (kind, _), entries in groups.items():
        entries.sort(key=lambda r: r["observed"])
        last = entries[-1]
        if not last["current"]:
            stale.append(dict(kind=kind, url=last["url"], observed=last["observed"]))
            continue
        active[kind].append(last)
        if len(entries) < 2:
            continue
        previous = entries[-2]
        dates = dict(url=last["url"], before=previous["observed"], after=last["observed"])
        if kind == "technology" and previous["value"] != last["value"]:
            changes.append(dict(**dates, series=last["series"], old=previous["value"], new=last["value"]))
        if kind == "offer" and last["currency"] == previous["currency"] and last["currency"] != "$":
            old, new = previous["price_cents"], last["price_cents"]
            if old != new:
                prices.append(
                    dict(
                        **dates,
                        currency=last["currency"],
                        old_cents=old,
                        new_cents=new,
                        material=not old or abs(new - old) * 100 >= old * 15,
                    )
                )
    offers = active["offer"]
    sellers = {r["origin"] for r in offers}
    covered = {r["origin"] for r in offers if r["coverage"] == "covers"}
    crowded = len(covered) >= 3 and 4 * len(covered) >= 3 * len(sellers)
    by_currency = defaultdict(list)
    for r in offers:
        by_currency[r["currency"]].append(r["price_cents"])
    # Vendor testimonials and a second label on the same URL are not independent.
    commercial = sellers | {r["origin"] for r in active["supplier"]}
    buyers = {r["url"]: r for kind in ("need", "intent") for r in active[kind] if r["origin"] not in commercial}
    trend = research._trend([r["observed"] for r in buyers.values()], today)
    intents = {url for url, r in buyers.items() if r["kind"] == "intent"}
    recent = {url for url, r in buyers.items() if (today - date.fromisoformat(r["observed"])).days < 90}
    emerging = (
        len({buyers[url]["origin"] for url in recent}) >= 2
        and bool(recent & intents)
        and trend["previous_90_days"] >= 2
        and trend["last_90_days"] >= 2 * trend["previous_90_days"]
    )
    regions = defaultdict(list)
    for row in active["segment"]:
        if row["url"] in buyers:
            regions[row["region"], row["series"]].append(row)
    segments = []
    for (region, name), rows in sorted(regions.items()):
        sites = len({r["origin"] for r in rows})
        count = sum(r["url"] in intents for r in rows)
        segments.append(
            dict(
                region=region,
                segment=name,
                mentions=len(rows),
                sites=sites,
                intent=count,
                geographic_lead=region != "ZZ" and sites >= 2 and count > 0,
            )
        )
    sizes = [
        dict(
            region=r["region"],
            series=r["series"],
            observed=r["observed"],
            url=r["url"],
            population=r["value"],
            hypothetical_reachable=[r["value"] * bps // 10000 for bps in (1, 10)],
        )
        for r in active["population"]
    ]
    alerts = {}
    if crowded:
        alerts["overlap"] = sorted(covered)
    if emerging:
        alerts["emerging"] = sorted(recent & intents)
    if changes:
        alerts["technology"] = changes
    moves = [p for p in prices if p["material"]]
    if moves:
        alerts["price"] = moves
    if study["supplier_screen"] == "restricted":
        alerts["rights"] = sorted({r["url"] for r in history if r["kind"] == "denied"})
    if any(s["geographic_lead"] for s in segments):
        alerts["region"] = [s for s in segments if s["geographic_lead"]]
    if active["barrier"]:
        alerts["barrier"] = sorted(r["series"] for r in active["barrier"])
    delta = max(
        -3, int(emerging) + int("region" in alerts) - 2 * int(crowded) - 2 * int(bool(active["barrier"]))
    )
    return dict(
        buyer_sites=len({r["origin"] for r in buyers.values()}),
        independent_intent=bool(intents),
        evidence=evidence,
        refresh=stale,
        prices={k: sorted(v) for k, v in by_currency.items()},
        price_changes=prices,
        technology_changes=changes,
        segments=segments,
        sizes=sizes,
        seasonality=seasonality([r for r in history if r["kind"] == "monthly"], today),
        emerging=emerging,
        trend=trend,
        seller_hosts=len(sellers),
        overlapping_hosts=len(covered),
        saturation_risk=crowded,
        reported_gap=study["underserved_hypothesis"],
        supplier_screen=study["supplier_screen"],
        barriers=[r["note"] for r in active["barrier"]],
        channels=[r["series"] for r in active["channel"]],
        alerts=alerts,
        shift=delta,
    )


def assessment(q, study, market, cash, pilots, state):
    key, h = study["dossier_id"], study["hypotheses"]
    product = cash["digital_catalog"].get(key)
    linked = pilots.get(product["product_id"], []) if product else []
    game = gaming.latest(q, key)
    resale = study["model"] == "resale"
    quote = trading._latest(q, key) if resale else None
    item = strategy.project(
        q,
        cash,
        study,
        product,
        quote,
        state,
        linked,
        research.adjusted_priority(study["priority"], market["shift"]),
    )
    barriers = list(item["risks"]) + market["barriers"]
    if h["difficulty"] == "high":
        barriers.append("coste técnico de entrada elevado")
    if market["saturation_risk"]:
        barriers.append("muchas ofertas cubren la misma ventaja")
    if game and not gaming.valid(game):
        barriers.append("condiciones de Gaming sin vigencia")
    if market["buyer_sites"] < 2 or not market["independent_intent"]:
        barriers.append("falta demanda independiente con intención declarada")
    if resale and not quote:
        barriers.append("falta oferta verificada por Trading")
    expired = bool(quote and not trading._current(quote, study))
    if expired:
        barriers.append("oferta de Trading desactualizada")
    economics = item["scenarios"]
    if economics["stress_cents"] <= 0:
        barriers.append("pérdida o equilibrio bajo presión de precio")
    blocked = bool(
        expired
        or study["blocks"]
        or item["cancelled"]
        or item["hold"]
        or (game and not gaming.valid(game))
        or (quote and quote["blocks"])
        or any(r["kind"] in {"risk", "denied"} for r in study["reported_sources"])
    )
    rank = 0 if blocked else max(0, item["priority"] - len(set(barriers)))
    confidence = study["confidence"]
    if (
        blocked
        or market["saturation_risk"]
        or market["barriers"]
        or market["buyer_sites"] < 2
        or not market["independent_intent"]
    ):
        confidence = "low"
    bucket = cash["products"].get(key, {})
    behavior = []
    for row in linked:
        m = row["metrics"]
        behavior.append(
            dict(
                id=row["id"],
                channel=row["channel"],
                state=row["state"],
                next_step=row["advice"],
                matched_retained=row["matched_retained"],
                funnel=None
                if m is None
                else {
                    k: m[k]
                    for k in ("end", "clicks", "checkout_starts", "orders", "refunds", "retained_conversion")
                },
            )
        )
    niche = (
        "blocked"
        if blocked
        else "positive_ledger_sample"
        if item["payouts"] >= pilot_metrics.MIN_RETAINED_ORDERS
        and item["ledger_cents"] > 0
        and not bucket.get("held_cents")
        and not bucket.get("refunds_cents")
        else "test_hypothesis"
        if rank and economics["stress_cents"] > 0
        else "insufficient"
    )
    return dict(
        schema="market-v1",
        mode=cash["mode"],
        dossier_id=key,
        product=study["product"],
        department="gaming" if game else "trading" if resale else "studio",
        relevance=h["justification"],
        hypotheses=h,
        market=market,
        suppliers=trading.suppliers(study)["candidates"] if resale else [],
        assumptions=study["estimates"],
        evidence=dict(
            community=study["observed"]["discussions"],
            catalogs=study["observed"]["catalogs"],
            technical=study["observed"]["technical"],
            legacy=study["legacy_observations"],
        ),
        behavior=behavior,
        finance=dict(
            ledger_cents=item["ledger_cents"],
            payouts=item["payouts"],
            refunds_cents=bucket.get("refunds_cents", 0),
        ),
        scenarios_eur_cents=economics,
        priority=rank,
        confidence=confidence,
        barriers=barriers,
        niche=niche,
        blocked=blocked,
        authorized_cents=0,
        limitations=[
            "Muestra parcial. Una URL declarada no prueba independencia, compra ni derechos.",
            "La población solo ilustra alcances supuestos del 0,01 % y 0,1 %. No son compradores.",
            "Las ofertas son precios solicitados. No se convierten divisas ni se infieren ventas.",
            "La caja por dosier excluye costes comunes. Revisar Finance y Review antes de actuar.",
        ],
    )


def reports(db, q, keys):
    if (
        not 1 <= len(keys) <= 5
        or len(keys) != len(set(keys))
        or any(not re.fullmatch("[0-9a-f]{32}", key) for key in keys)
    ):
        raise Refused("Selecciona de uno a cinco dosieres distintos")
    db.require_running(q)
    cash, states, events = finance.report(db), strategy.controls(q), history(q)
    records = campaigns._records(q)
    results = {r["id"]: campaigns._result(q, r) for r in records.values()}
    pilots = strategy.campaign_signals(records, results)
    output = []
    for key in keys:
        study = research._build(db, key, q)
        market = evaluate(study, events[key])
        row = assessment(q, study, market, cash, pilots, states.get(key, {}))
        fingerprint = review._digest(row)
        cached = review._get(q, "research_intel", fingerprint)
        if not cached:
            row.update(fingerprint=fingerprint, assessed_at=now().isoformat())
            review._save(q, "research_intel", fingerprint, row)
        output.append(cached or json.loads(json.dumps(row)))
    return sorted(
        output,
        key=lambda x: (x["blocked"], -x["priority"], -x["scenarios_eur_cents"]["stress_cents"], x["dossier_id"]),
    )


def reference_card(item, department, today):
    """Apply the same signals to a public snapshot without opening live dossiers."""
    sources = item["sources"]
    suppliers = [dict(r, current=0 <= (today - date.fromisoformat(r["observed"])).days <= 30) for r in sources]
    screen = research._provider(suppliers) if department == "trading" else "not_applicable"
    study = dict(as_of=today.isoformat(), supplier_screen=screen, underserved_hypothesis=False)
    market = evaluate(study, sources)
    return dict(
        schema="library",
        department=department,
        **item,
        assessed=today.isoformat(),
        supplier_screen=screen,
        prices=market["prices"],
        sizes=market["sizes"],
        signals=sorted(market["alerts"]),
        refresh=market["refresh"],
        authorized_cents=0,
    )


def archive_page(item, page):
    # Bound one private reply regardless of the number of sources in the stored report.
    raw = json.dumps(item, ensure_ascii=False, indent=2, sort_keys=True)
    total = (len(raw) + 1299) // 1300
    if not re.fullmatch("[1-9][0-9]{0,4}", page) or int(page) > total:
        raise Refused("Página incorrecta")
    n = int(page)
    more = f"\n/research archive {item['fingerprint']} {n + 1}" if n < total else ""
    return f"Research · {n}/{total}\n" + raw[1300 * (n - 1) : 1300 * n] + more


def command(memory, args, fields):
    if args[0] == "library" and not fields:
        from importlib.resources import files

        items = json.loads(files("bodive").joinpath("market_library.json").read_text(encoding="utf-8"))
        if len(args) == 1:
            return dict(schema="library", research={k: v["product"] for k, v in items.items()})
        if len(args) == 2 and args[1] in items:
            return reference_card(items[args[1]], args[1], now().date())
        raise Refused(HELP)
    with memory.transaction() as q:
        db = BoundMemory(q)
        db.mode = memory.mode
        if args == ["pulse"] and not fields:
            return pulse(q, db.get_discovery())
        if args[0] == "signal" and len(args) == 8 and len(fields) == 1:
            return signal(db, q, args[1], args[2:], fields[0])
        if not fields:
            if args[0] == "archive" and len(args) in (2, 3):
                item = review._get(q, "research_intel", args[1])
                if item:
                    return item if len(args) == 2 else archive_page(item, args[2])
            if args[0] == "intel" and len(args) == 2:
                return reports(db, q, args[1:])[0]
            if args[0] == "compare" and 3 <= len(args) <= 6:
                rows = reports(db, q, args[1:])
                return dict(
                    schema="comparison",
                    mode=db.mode,
                    opportunities=[
                        {
                            k: r[k]
                            for k in (
                                "product",
                                "department",
                                "dossier_id",
                                "priority",
                                "confidence",
                                "niche",
                                "barriers",
                                "scenarios_eur_cents",
                                "fingerprint",
                            )
                        }
                        for r in rows
                    ],
                )
    raise Refused(HELP)


def summary(row):
    if row["schema"] == "comparison":
        return (
            "Research · "
            + row["mode"]
            + " · hipótesis por unidad\n"
            + "\n".join(
                f"{r['department']} · P{r['priority']} · {r['product']} · {r['confidence']} · {r['niche']} · "
                f"{r['scenarios_eur_cents']['stress_cents'] / 100:.2f} EUR bajo presión\n/research intel {r['dossier_id']}"
                for r in row["opportunities"]
            )
        )
    if row["schema"] != "market-v1":
        return json.dumps(row, ensure_ascii=False, indent=2)
    m, h = row["market"], row["hypotheses"]
    lines = [
        f"Research · {row['mode']} · {row['product']} · {row['assessed_at'][:10]}",
        f"{row['department']} · P{row['priority']}/12 · {row['confidence']} · {row['niche']}",
        f"Objetivo · {row['relevance']}",
        f"Hipótesis · {h['customer']} · {h['problem']} · {h['differentiator']}",
        f"Tendencia de la muestra · {m['trend']['sample_direction']} · alertas {list(m['alerts'])}",
        f"Ofertas por divisa · {list(m['prices'])[:6]} · proveedores {m['supplier_screen']}",
        f"Costes y margen · escenario adverso {row['scenarios_eur_cents']['stress_cents'] / 100:.2f} EUR",
        f"Barreras · {str(row['barriers'])[:220]} · actualizar {len(m['refresh'])} referencias",
        f"Canales · {m['channels'][:4]} · {len(row['behavior'])} campañas",
        f"Segmentos {len(m['segments'])} · series mensuales {len(m['seasonality'])}",
        *row["limitations"],
        "Referencias recientes · muestra de hasta cinco",
    ]
    for ref in sorted(m["evidence"], key=lambda r: r["observed"], reverse=True)[:5]:
        lines.append(f"{ref['observed']} · {ref['relevance']} · {ref['note'][:70]}\n{ref['url']}")
    return "\n".join(lines + ["Informe completo · /research archive " + row["fingerprint"]])


def pulse(q, latest):
    """Match only successful observations of the same topic. Daily quotas may rotate."""
    report = dict(
        schema="pulse",
        source="Hacker News / Algolia",
        observations=[],
        leads=[],
        limitation="Muestra tecnológica limitada. Una discusión no acredita disposición a pagar.",
    )
    if not latest or not discovery.recent(latest["snapshot"]):
        return dict(report, status="stale_or_empty")
    prior = defaultdict(list)
    since = (now() - timedelta(days=30)).isoformat()
    for entry in q(
        "select detail from events where name='discovery_snapshot' and created_at>=? "
        "order by created_at desc,id desc limit 32",
        since,
    ):
        data = json.loads(entry["detail"])
        snapshot = data["snapshot"]
        if (
            data.get("discovery_id") == latest.get("discovery_id")
            or not since <= snapshot.get("collected_at", "") < latest["snapshot"]["collected_at"]
        ):
            continue
        for r in snapshot["candidates"]:
            if r["status"] == "sampled" and "signals" in r:
                prior[r["topic"]].append((snapshot["collected_at"], r["signals"]))
    for row in latest["snapshot"]["candidates"]:
        if row["status"] != "sampled":
            continue
        topic = row["topic"]
        known = {hit["url"] for _, batch in prior[topic] for hit in batch if hit.get("url")}
        fresh = {hit["url"] for hit in row.get("signals", []) if hit.get("url")} - known
        report["observations"].append(
            dict(
                topic=topic,
                justification=row.get("justification"),
                baseline_batches=len(prior[topic]),
                distinct_new=len(fresh) if prior[topic] else None,
            )
        )
        for problem, urls in row.get("potential_problems", {}).items():
            links = sorted(set(urls) & fresh)
            if prior[topic] and row.get("justification") and len(links) >= 2:
                report["leads"].append(
                    dict(topic=topic, problem=problem, urls=links, confidence="low", baseline=prior[topic][0][0])
                )
    return dict(report, status="sample", as_of=latest["snapshot"]["collected_at"])
