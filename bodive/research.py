"""Commercial research over existing dossiers. Links are references, never HTTP targets."""
import json
import re
from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit

from . import analyst, community, decision, discovery, market
from .memory import BoundMemory, Refused, canonical, now

KINDS = {"need", "intent", "offer", "supplier", "rights", "denied", "risk"}
HELP = """Research · Usa un dosier de /shortlist o /plan.
/research brief ID digital|resale low|medium|high PRECIO UNITARIO FIJO | problema | cliente | canales | motivo comercial | ventaja propuesta
Importes estimados en céntimos EUR.
/research source ID TIPO AAAA-MM-DD URL | nota
Tipos need, intent, supplier, rights, denied, risk. Para ofertas usa
/research source ID offer AAAA-MM-DD URL USD 1200 unknown | competidor
Indica covers, lacks o unknown según cubra la ventaja propuesta.
/research scan ID · /research report ID · /research show INFORME · /research rank
/director research ID · /director limits 30 20 4"""


def _text(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 200 or not value.isprintable():
        raise Refused("Se requieren campos de texto de 1 a 200 caracteres")
    return " ".join(value.split())


def _number(value):
    if not re.fullmatch(r"[0-9]{1,7}", value):
        raise Refused("Importe en céntimos no válido")
    return int(value)


def _records(query, identifier):
    brief, entries = None, {}
    for row in query("select detail from events where name in ('research_brief','research_source') "
                     "order by created_at,id"):
        data = json.loads(row["detail"])
        if data["dossier_id"] != identifier:
            continue
        if "brief" in data:
            brief = data["brief"]
        else:
            item = data["record"]
            entries[item["kind"], item["url"]] = item
    return brief, entries


def register(memory, identifier, model, difficulty, prices, fields):
    if model not in {"digital", "resale"} or difficulty not in {"low", "medium", "high"}:
        raise Refused("Modelo o dificultad incorrectos")
    analyst.analyze({"observations": []}, *prices)
    names = ("problem", "customer", "channels", "justification", "differentiator")
    brief = dict(zip(names, map(_text, fields), strict=True))
    brief.update(model=model, difficulty=difficulty, prices=prices)
    with memory.transaction() as query:
        memory.require_running(query)
        if not query("select id from opportunities where id=?", identifier).fetchone():
            raise Refused("Dosier desconocido")
        previous, _ = _records(query, identifier)
        if previous and previous != brief:
            raise Refused("Usa otro dosier para una hipótesis distinta")
        if not previous:
            memory.audit(query, "research_brief", dossier_id=identifier, brief=brief)
    return "Hipótesis guardada. Añade fuentes o usa /research report " + identifier


def _url(value):
    # Reuse the evidence policy. No credentials, ports, fragments or tracking.
    market.observation("interest", value, "reference")
    parsed = urlsplit(value)
    host = parsed.hostname.lower().removeprefix("www.")
    if (parsed.netloc.lower() != parsed.hostname or not re.fullmatch(
            r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", host)
            or host.endswith((".local", ".internal")) or "\\" in value or not value.isprintable()):
        raise Refused("Se requiere una dirección pública HTTPS")
    return "https://" + parsed.hostname + parsed.path.rstrip("/")


def record(memory, identifier, kind, observed, url, note, offer):
    try:
        day = date.fromisoformat(observed)
    except ValueError:
        raise Refused("Fecha incorrecta") from None
    if day > now().date() or day.isoformat() != observed or kind not in KINDS:
        raise Refused("Tipo o fecha de fuente no válidos")
    entry = dict(kind=kind, observed=observed, url=_url(url), note=_text(note),
                 provenance="operator_reported")
    if kind == "offer":
        if (len(offer) != 3 or offer[0] not in {"EUR", "USD", "GBP", "CAD", "AUD", "$"}
                or offer[2] not in {"covers", "lacks", "unknown"}):
            raise Refused("Indica divisa, céntimos y cobertura de la ventaja")
        entry.update(currency=offer[0], price_cents=_number(offer[1]), coverage=offer[2])
    elif offer:
        raise Refused("Solo las ofertas admiten precio")
    with memory.transaction() as query:
        memory.require_running(query)
        brief, records = _records(query, identifier)
        if not brief:
            raise Refused("Define antes el problema y la justificación comercial con /research brief")
        prior = records.get((kind, entry["url"]))
        if prior:
            if entry == {k: v for k, v in prior.items() if k != "recorded_at"}:
                return "Fuente ya registrada"
            if kind in {"need", "intent"} or observed <= prior["observed"]:
                raise Refused("Fuente duplicada o anterior")
        if not prior and len(records) >= 50:
            raise Refused("Límite de 50 referencias por dosier")
        entry["recorded_at"] = now().isoformat()
        memory.audit(query, "research_source", dossier_id=identifier, record=entry)
    return "Referencia guardada para revisión. No acredita compras ni derechos."


def _trend(days, today):
    ages = [(today - date.fromisoformat(day)).days for day in days]
    recent = sum(0 <= age < 90 for age in ages)
    prior = sum(90 <= age < 180 for age in ages)
    direction = "insufficient"
    if min(recent, prior) >= 2:
        direction = "up" if recent > prior else "down" if recent < prior else "flat"
    return dict(last_90_days=recent, previous_90_days=prior, sample_direction=direction)


def _provider(sources):
    def domains(kind):
        return {urlsplit(item["url"]).hostname.removeprefix("www.")
                for item in sources if item["kind"] == kind and item["current"]}
    if any(item["kind"] == "denied" for item in sources):
        return "restricted"
    if domains("supplier") & domains("rights"):
        return "manual_verification_required"
    return "missing_identity_or_rights"


def _assess(brief, entries, analysis, today, clusters):
    # A problem is defined by the brief. Multiple mentions of a URL count once.
    active = [r for r in entries if r["current"]]
    needs = {r["url"].replace("https://www.", "https://", 1): r for r in active if r["kind"] in {"need", "intent"}}
    offers = [r for r in active if r["kind"] == "offer"]
    intent = any(r["kind"] == "intent" for r in active)
    legacy = {row["url"] for row in analysis["assessment"]["observations"] if row["kind"] in {"interest", "purchase"}}
    indirect = any(len(urls) >= 2 for urls in clusters.values())
    recurring = len(needs) >= 2
    hosts = {urlsplit(url).hostname.removeprefix("www.") for url in needs}
    gap = recurring and len({urlsplit(r["url"]).hostname.removeprefix("www.")
                             for r in offers if r["coverage"] == "lacks"}) >= 2
    gap = gap and not any(r["coverage"] == "covers" for r in offers)
    supplier = _provider(entries) if brief["model"] == "resale" else "not_applicable"
    blocks = []
    a = analysis["assessment"]
    if a["margin"] <= 0:
        blocks.append("Margen estimado no positivo")
    if supplier in {"restricted", "missing_identity_or_rights"}:
        blocks.append("Faltan derechos de reventa o hay restricciones")
    risks = ["Disposición a pagar sin verificar", "Comisiones, cambios de divisa y devoluciones",
             "Sesgo de la muestra y alternativas gratuitas"]
    if brief["model"] == "resale":
        risks.append("Verificar titularidad, licencia, territorio, coste y condiciones del canal")
    risks.extend(r["note"] for r in active if r["kind"] == "risk")
    points = {"recurrence": min(3, len(needs)), "intent": 2 if intent else 0,
              "different_sites": int(len(hosts) > 1), "price_comparison": int(bool(offers)),
              "possible_gap": int(gap), "positive_margin": int(a["margin"] > 0),
              "complexity": -int(brief["difficulty"] == "high")}
    priority = max(0, sum(points.values())) if needs and not blocks else 0
    # Indirect evidence alone can only open a lowest-priority review.
    if not needs and not blocks and (indirect or legacy):
        priority = 1
    confidence = "medium" if recurring and intent and len(hosts) > 1 and offers and not blocks else "low"
    return dict(priority=priority, factors=points, confidence=confidence, blocks=blocks,
                demand=dict(distinct_links=len(needs), sites=len(hosts), recurring=recurring,
                            intent_reported=intent, payment_verified=False,
                            recurring_discussion_hint=indirect, legacy_links=len(legacy),
                            trend=_trend([r["observed"] for r in needs.values()], today)),
                underserved_hypothesis=gap, supplier_screen=supplier, risks=risks,
                decision="validate_without_spending" if priority else "hold")


def scan(memory, identifier, http, *, require_brief=True):
    """One bounded public discussion sample. The URLs supplied by users are never fetched."""
    memory.check_running()
    if require_brief:
        with memory.transaction() as query:
            if not _records(query, identifier)[0]:
                raise Refused("Indica la justificación comercial con /research brief")
    topic = memory.load(identifier)["evidence"]["topic"]
    snapshot = memory.latest_community(identifier)
    if discovery.recent(snapshot, topic):
        return snapshot
    if memory.mode != "live" or http is None:
        raise Refused("La búsqueda externa requiere modo live")
    memory.research_slot()
    snapshot = community.search(http, topic)
    memory.record_community(identifier, snapshot)
    return snapshot


def report(memory, identifier):
    with memory.transaction() as query:
        memory.require_running(query)
        result = _build(BoundMemory(query), identifier, query)
        return _persist(query, result)


def _persist(query, result):
    # Stable ID for the same day and evidence, including across worker retries.
    payload = canonical(result)
    key = sha256(payload.encode()).hexdigest()[:32]
    query("insert into events values (?, ?, ?, ?) on conflict (id) do nothing",
          "research-" + key, now().isoformat(), "research_report", payload)
    return {"report_id": key, **json.loads(payload)}


def _build(memory, identifier, query):
    brief, sources = _records(query, identifier)
    if not brief:
        raise Refused("Falta /research brief")
    today = now().date()
    entries = []
    for item in sources.values():
        ttl = 365 if item["kind"] in {"need", "intent"} else 30
        age = (today - date.fromisoformat(item["observed"])).days
        entries.append({**item, "current": 0 <= age <= ttl})
    analysis = decision.analyze(memory, identifier, *brief["prices"])
    a = analysis["assessment"]
    sample = memory.latest_community(identifier)
    discussions = None
    clusters = {}
    if decision.fresh(sample):
        rows = sample["observations"]
        clusters = community.problems(rows)
        discussions = dict(source=sample["source"], query=sample["query"], clusters=clusters,
                           collected_at=sample["collected_at"], observations=rows,
                           sample=_trend([r["published_at"][:10] for r in rows], today))
    technical = memory.load(identifier)["evidence"]
    if not decision.fresh(technical):
        technical = None
    result = dict(dossier_id=identifier, as_of=today.isoformat(), product=a["topic"], model=brief["model"],
                  hypotheses={k: v for k, v in brief.items() if k != "prices"},
                  reported_sources=entries, legacy_observations=a["observations"],
                  observed=dict(catalogs=analysis["catalogs"], discussions=discussions,
                                technical=technical, recorded_cost_cents=analysis["direct_cost"],
                                reserved_cents=analysis["reserved"]),
                  estimates=dict(currency="EUR", price_cents=a["price"], unit_cost_cents=a["unit_cost"],
                                 fixed_cents=brief["prices"][2], margin_cents=a["margin"],
                                 exposure_cents=analysis["exposure"],
                                 break_even_units=analysis["stress_break_even"],
                                 scenarios_cents=analysis["stress_scenarios"]),
                  **_assess(brief, entries, analysis, today, clusters))
    return result


def show(memory, key):
    with memory.transaction() as query:
        row = query("select detail from events where name='research_report' and id=?",
                    "research-" + key).fetchone()
        if not row:
            raise Refused("Informe desconocido")
        return {"report_id": key, **json.loads(row["detail"])}


def rank(memory):
    # Read a single snapshot, without issuing requests to providers per dossier.
    items = {}
    changed = set()
    with memory.transaction() as query:
        cycle = query("select detail from events where name='company_cycle' "
                      "order by created_at desc,id desc limit 1").fetchone()
        weights = json.loads(cycle["detail"])["weights"] if cycle else {}
        for row in query("select id,name,detail from events where created_at>=? and name in "
                         "('research_report','research_source','market_observation',"
                         "'competition_snapshot','community_snapshot') order by created_at desc,id desc",
                         now().date().isoformat()):
            data = json.loads(row["detail"])
            key = data["dossier_id"]
            if row["name"] != "research_report":
                changed.add(key)
            elif key not in items and key not in changed:
                items[key] = {field: data[field] for field in
                              ("product", "priority", "confidence", "decision", "dossier_id")}
                shift = weights.get(data["hypotheses"]["customer"].casefold(), 0)
                items[key]["effective_priority"] = adjusted_priority(data["priority"], shift)
    return sorted(items.values(), key=lambda r: (-r["effective_priority"], r["product"], r["dossier_id"]))


def adjusted_priority(priority, shift):
    # Evidence gates and the Director's original binding never change.
    return max(1, min(12, priority + shift)) if priority else 0


def command(memory, instruction, http=None):
    main, *fields = (s.strip() for s in instruction.split("|"))
    args = main.split()
    from . import intelligence
    if not args or args == ["help"]:
        return HELP + "\n" + intelligence.HELP
    if args[0] in {"intel", "signal", "archive", "compare", "library", "pulse"}:
        return intelligence.command(memory, args, fields)
    if args == ["rank"] and not fields:
        return rank(memory)
    if len(args) < 2 or not re.fullmatch("[0-9a-f]{32}", args[1]):
        raise Refused("Usa /research help")
    action, identifier, *rest = args
    if action == "brief" and len(rest) == 5 and len(fields) == 5:
        return register(memory, identifier, *rest[:2], list(map(_number, rest[2:])), fields)
    if action == "source" and len(rest) >= 3 and len(fields) == 1:
        return record(memory, identifier, *rest[:3], fields[0], rest[3:])
    if action == "scan" and not rest and not fields:
        scan(memory, identifier, http)
        return report(memory, identifier)
    if not rest and not fields and action in {"show", "report"}:
        return (show if action == "show" else report)(memory, identifier)
    raise Refused("Usa /research help")


def format_response(data):
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        return "\n".join(f"P{r.get('effective_priority', r['priority'])} · {r['product']} · {r['confidence']} · {r['decision']}\n"
                         f"{r['dossier_id']}" for r in data[:20]) or "Sin informes vigentes de hoy. Usa /research report ID"
    if data.get("schema"):
        from . import intelligence
        return intelligence.summary(data)
    h, e, demand = data["hypotheses"], data["estimates"], data["demand"]
    trend = demand["trend"]
    lines = [f"Research · {data['product']} · {data['as_of']} · P{data['priority']}/9",
             f"Confianza {data['confidence']} · {data['decision']} · sin autorización de gasto",
             f"Informe {data['report_id']} · dosier {data['dossier_id']}",
             f"Hipótesis · {h['problem']} · {h['customer']}",
             f"{h['model']} · dificultad {h['difficulty']} · canales {h['channels']}",
             f"Motivo · {h['justification']}\nVentaja por validar · {h['differentiator']}",
             f"Posible hueco en la muestra · {'sí' if data['underserved_hypothesis'] else 'sin evidencia suficiente'}",
             f"Reventa · {data['supplier_screen']}",
             f"Señales aportadas · {demand['distinct_links']} enlaces de necesidad o intención en "
             f"{demand['sites']} sitios. Sin compras verificadas.",
             f"Últimos 90 días frente a los 90 anteriores · {trend['last_90_days']} frente a "
             f"{trend['previous_90_days']} · {trend['sample_direction']}",
             "Estimación en EUR · precio {:.2f} · coste unitario {:.2f} · fijo {:.2f} · margen {:.2f}".format(
                 *(e[k]/100 for k in ("price_cents", "unit_cost_cents", "fixed_cents", "margin_cents"))),
             f"Equilibrio con reservas · {e['break_even_units'] if e['break_even_units'] is not None else 'inviable'}",
             "Riesgos · " + " · ".join(data["blocks"] + data["risks"]),
             "Referencias declaradas por el operador. Verificar en origen."]
    for item in data["reported_sources"] + data["legacy_observations"]:
        price = f" · {item['price_cents']/100:.2f} {item['currency']}" if "currency" in item else ""
        day = item.get("observed") or item["collected_at"][:10]
        state = " · histórica" if item.get("current") is False else ""
        lines.append(f"{day} · {item['kind']}{price}{state} · {item['note']}\n{item['url']}")
    lines.append("Datos de conectores · referencias de oferta e interés, sin equivalencia comercial confirmada")
    for source, catalog in data["observed"]["catalogs"].items():
        if catalog:
            lines.append(f"{source} · {catalog['collected_at'][:10]} · {catalog['count']} resultados")
            for item in catalog["examples"]:
                lines.append(f"{item['title']} · {item['price_cents']/100:.2f} EUR · {item['url']}")
    if data["observed"]["discussions"]:
        d = data["observed"]["discussions"]
        lines.append("Consultas agrupadas por tema · " + str({k: len(v) for k,v in d["clusters"].items()}))
        lines.append("Evolución de la muestra de conversaciones · " + d["sample"]["sample_direction"])
    for source in ("discussions", "technical"):
        sample = data["observed"][source]
        if sample and sample["observations"]:
            lines.append(f"{sample['source']} · {sample['collected_at'][:10]}")
            lines.extend(row["url"] for row in sample["observations"][:3])
    return "\n".join(lines)
