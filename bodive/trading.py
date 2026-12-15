"""One-unit digital resale simulations. No payment, listing or messaging adapters."""
from datetime import timedelta
from hashlib import sha256
import json
from urllib.parse import urlsplit

from . import finance, research, resale, review, settlements, tasks
from .memory import BUDGET_CENTS, BoundMemory, Refused, canonical, now

CATEGORIES = {"license", "resale", "resource", "domain", "white_label", "tool", "other", "graphics", "education", "software"}
RISKS = {"low", "medium", "high", "unknown"}
HELP = """Trading · solo simulación de reventa digital. Sin compras ni publicación.
/trading categories · guide CATEGORÍA · benchmark · sources DOSIER
/trading analyze ID · trace ID · compare ID ID [hasta 5] · portfolio
/trading assess DOSIER CATEGORÍA URL_PROVEEDOR URL_DERECHOS URL_COSTE PB FIJO MÍNIMO FRAUDE PÉRDIDA DERECHOS VENDIDOS OFERTADOS REF | alcance, territorio y canal
/trading list · show ID · prices DOSIER · inventory · results
/director audit trading DOSIER · /audit help · /director trading ID
/director next trading · /trading enter ID TURNO
/trading sell ID PRECIO DÍAS · /trading writeoff ID DÍAS
Importes en céntimos EUR. Un único lote virtual por evaluación."""


def _host(url):
    return urlsplit(url).hostname.removeprefix("www.")


def _events(q, name):
    return finance._events(q, "trading_" + name)


def _get(q, key):
    row = q("select detail from events where name='trading_quote' and id=?", "trade-"+key).fetchone()
    if not row:
        raise Refused("Evaluación de reventa desconocida")
    item = json.loads(row["detail"])
    payload = {k: v for k, v in item.items() if k not in {"id", "revision", "digest", "research_id", "created"}}
    digest = sha256(canonical(payload).encode()).hexdigest()
    expected = sha256(canonical([digest, item["revision"]]).encode()).hexdigest()[:24]
    if expected != key or item["id"] != key or item["digest"] != digest:
        raise Refused("Huella de oferta incorrecta")
    return item


def _latest(q, dossier):
    return max((r for r in _events(q, "quote") if r["dossier_id"] == dossier),
               key=lambda r: r["revision"], default=None)


def _sources(report):
    if report["model"] != "resale":
        raise Refused("Define la justificación comercial con /research brief en modo resale")
    return [s for s in report["reported_sources"] if s["current"]]


def suppliers(report):
    rows = _sources(report)
    result = []
    for source in rows:
        if source["kind"] != "supplier":
            continue
        same = [r for r in rows if _host(r["url"]) == _host(source["url"])]
        terms = [r for r in same if r["kind"] == "rights"]
        offers = [r for r in same if r["kind"] == "offer"]
        restricted = any(r["kind"] in {"denied", "risk"} for r in report["reported_sources"])
        prices = [r["price_cents"] for r in offers if r["currency"] == "EUR" and r["price_cents"] > 0]
        stage = "blocked" if restricted else "check_documents" if terms and prices else "missing_evidence"
        result.append(dict(supplier=source, terms=terms, offers=offers, stage=stage,
                           lowest_asking_eur_cents=min(prices, default=None),
                           status=report["supplier_screen"], verified=False))
    result.sort(key=lambda r: (r["stage"] != "check_documents", r["lowest_asking_eur_cents"] or 10**12))
    return dict(candidates=result, demand=report["demand"], risks=report["risks"])


def _liquidity(sold, listed):
    if (sold, listed) == ("-", "-"):
        return dict(window_days=30, sold=None, listed=None, sell_through_bps=None)
    sold, listed = map(finance._number, (sold, listed))
    if not 0 <= sold <= listed <= 1_000_000 or listed == 0:
        raise Refused("Usa ventas y ofertas de la misma cohorte de 30 días")
    return dict(window_days=30, sold=sold, listed=listed, sell_through_bps=sold*10_000//listed)


def _quote(db, q, args, scope):
    (dossier, category, provider, terms, cost, rate, flat, minimum, fraud, loss,
     rights, sold, listed, ref) = args
    if (category not in CATEGORIES or fraud not in RISKS or loss not in RISKS
            or rights not in ("explicit", "unknown", "denied")):
        raise Refused("Categoría, riesgo o declaración de derechos incorrectos")
    report = research._build(db, dossier, q)
    rows = _sources(report)
    links = {(s["kind"], s["url"]): s for s in rows}
    try:
        supplier = links["supplier", research._url(provider)]
        license_row = links["rights", research._url(terms)]
        offer = links["offer", research._url(cost)]
    except KeyError:
        raise Refused("Faltan referencias vigentes de Research del proveedor, licencia o coste") from None
    if len({_host(r["url"]) for r in (supplier, license_row, offer)}) != 1:
        raise Refused("Las tres referencias deben corresponder al mismo proveedor")
    if offer["currency"] != "EUR":
        raise Refused("Sin conversión implícita. Usa una oferta documentada en EUR")
    schedule = dict(bps=finance._number(rate), flat=finance._number(flat), minimum=finance._number(minimum))
    price = report["estimates"]["price_cents"]
    # Research's unit assumption already includes fees. Preserve any unexplained
    # excess as a conservative allowance, never deduct the same fee twice.
    base = finance.trade_estimate(price, offer["price_cents"], 0, **schedule)
    extra = max(0, report["estimates"]["unit_cost_cents"] - base["acquisition_cents"] - base["fee_cents"])
    overhead = report["estimates"]["fixed_cents"] + extra
    estimate = finance.trade_estimate(price, offer["price_cents"], overhead, **schedule)
    stress = finance.trade_estimate(max(1, price*80//100), offer["price_cents"], overhead, **schedule)
    peers = [r for r in rows if r["kind"] == "offer" and r["currency"] == "EUR"
             and not resale.related(_host(r["url"]), _host(provider)) and 0 < r["price_cents"] <= 1_000_000]
    demand, flags = resale.screen(report, supplier, license_row, offer, scope)
    market = sorted(p["price_cents"] for p in peers)
    comparison = dict(count=len(market), low_cents=min(market, default=None),
                      high_cents=max(market, default=None),
                      below_low_cents=market[0]-price if market else None)
    liquidity = _liquidity(sold, listed)
    reasons = []
    if "restricted_channel" in flags or rights != "explicit" or report["supplier_screen"] != "manual_verification_required":
        reasons.append("rights")
    if flags or fraud != "low" or loss not in {"low", "medium"} or any(
            s["kind"] in {"risk", "denied"} for s in report["reported_sources"]):
        reasons.append("risk")
    if (not liquidity["sold"] or not report["priority"] or report["confidence"] != "medium"
            or len({_host(r["url"]) for r in demand}) < 2 or not any(r["kind"] == "intent" for r in demand)):
        reasons.append("demand")
    if (not market or price > market[-1]
            or not estimate["within_ceiling"] or estimate["net_cents"] <= 0):
        reasons.append("profit")
    item = dict(screen_version=2, flags=flags, dossier_id=dossier, category=category, product=report["product"], supplier=supplier,
                terms=license_row, rights=rights, scope=research._text(scope), offer=offer,
                evidence=review._reference(ref), fraud=fraud, loss=loss, liquidity=liquidity,
                comparables=peers, comparison=comparison, demand=demand, schedule=schedule, finance=estimate,
                stress_minus_20_cents=stress["net_cents"], blocks=reasons, priority=report["priority"],
                research_context=review._context(report), review_task="audit-trading-"+dossier,
                provenance="operator_reported", simulated=True, booked=False, authorized_cents=0)
    from . import gaming
    profile = gaming.quote_profile(q, report, item)
    if profile:
        item.update(gaming=profile, review_task="audit-gaming-"+dossier)
    previous = _latest(q, dossier)
    digest = sha256(canonical(item).encode()).hexdigest()
    if previous and previous["digest"] == digest and _current(previous, report):
        return previous
    revision = previous["revision"]+1 if previous else 1
    key = sha256(canonical([digest, revision]).encode()).hexdigest()[:24]
    saved = research._persist(q, report)
    item.update(id=key, revision=revision, digest=digest, research_id=saved["report_id"],
                created=now().isoformat())
    q("insert into events values (?,?,?,?)", "trade-"+key, item["created"], "trading_quote", canonical(item))
    review.order(db, "gaming" if profile else "trading", dossier)
    return item


def _current(row, report):
    return (row.get("screen_version") == 2 and report["model"] == "resale" and row["research_context"] == review._context(report)
            and row["created"] >= (now()-timedelta(days=30)).isoformat())


def review_scope(q, report):
    """Pin each verdict and its attestations to one exact commercial revision."""
    row = _latest(q, report["dossier_id"])
    if not row:
        return dict(quote=None, blocks=["risk"], current=False)
    current = _current(row, report)
    return dict(quote=row["id"], blocks=row["blocks"] if current else ["risk"],
                current=current, finance=row["finance"], schedule=row["schedule"], simulated=True,
                stress_minus_20_cents=row["stress_minus_20_cents"])


def _authorized(db, q, item):
    task = item["review_task"]
    verdict = review._latest(q, task)
    report = research._build(db, item["dossier_id"], q)
    from . import gaming
    if gaming.latest(q, item["dossier_id"]):
        verdict = gaming.approved(q, report)
        scope = verdict["gaming"]["trading"]
    else:
        context, scope = review.assessment_context(q, "trading", report)
        if (not verdict or verdict["domain"] != "trading" or not verdict["approved"]
                or verdict.get("trading") != scope
                or verdict["fingerprint"] != review._fingerprint(context, None, *review._inputs(q, task, context))):
            raise Refused("Falta dictamen vigente de Review sobre la oferta exacta y Finance")
    if not scope or scope["quote"] != item["id"] or not scope["current"] or item["blocks"]:
        raise Refused("Oferta bloqueada o desactualizada")
    f = item["finance"]
    if (finance.trade_estimate(f["sale_cents"], f["acquisition_cents"], f["overhead_cents"],
                               **item["schedule"]) != f or f["net_cents"] <= 0 or not f["within_ceiling"]):
        raise Refused("Recalcula Finance antes de simular")
    return verdict["id"]


def _positions(q):
    lots = {r["id"]: r for r in _events(q, "entry")}
    for result in _events(q, "exit"):
        lots[result["id"]].update(result)
    return lots


def _reserved(q, exclude=None):
    return sum(job["binding"]["exposure_cents"] for job in tasks._tasks(q).values()
               if job["state"] in tasks.ACTIVE and job.get("binding", {}).get("role") == "trading"
               and job["binding"]["quote"] != exclude)


def _capacity(q, item):
    lots = _positions(q)
    if item["id"] in lots or any(l["status"] == "open" for l in lots.values()):
        raise Refused("Solo un lote virtual abierto y una entrada por evaluación")
    used = sum(l["exposure_cents"] for l in lots.values())
    if used + _reserved(q, item["id"]) + item["finance"]["exposure_cents"] > BUDGET_CENTS:
        raise Refused("Superado el límite acumulado de la simulación")


def propose(memory, key):
    with memory.transaction() as q:
        memory.require_running(q)
        db = BoundMemory(q)
        item = _get(q, key)
        from .strategy import controls
        if controls(q).get(item["dossier_id"], {}).get("cancelled"):
            raise Refused("Dosier cancelado")
        verdict = _authorized(db, q, item)
        _capacity(q, item)
        return tasks.add(db, "trade-"+key, "trading", "Simular una unidad de "+item["product"],
                         item["priority"], "Una entrada virtual sin pago ni compra real", [item["review_task"]],
                         binding=dict(role="trading", quote=key, verdict=verdict,
                                      exposure_cents=item["finance"]["exposure_cents"], simulated=True))


def _enter(db, q, item, turn):
    key = item["id"]
    job = tasks.report(db, "trade-"+key)
    verdict = _authorized(db, q, item)
    if (job["department"] != "trading" or job.get("binding", {}).get("verdict") != verdict
            or job["binding"].get("quote") != key or job["approval"] or job["waiting_for"]):
        raise Refused("Propuesta simulada inexistente o desactualizada")
    _capacity(q, item)
    lot = dict(id=key, entered=now().isoformat(), quote_digest=item["digest"], product=item["product"], status="open", quantity=1, verdict=verdict,
               exposure_cents=item["finance"]["exposure_cents"], simulated=True, booked=False)
    db.audit(q, "trading_entry", **lot)
    tasks.update(db, job["id"], turn, "done", key)
    return lot


def _exit(db, q, item, price, days):
    lot = _positions(q).get(item["id"])
    if not lot or lot["status"] != "open" or days > 3650:
        raise Refused("Falta lote virtual abierto o plazo inválido")
    f = item["finance"]
    if price is None:
        status, price, fee, net = "written_off", 0, 0, -lot["exposure_cents"]
    else:
        _authorized(db, q, item)
        sale = finance.trade_estimate(price, f["acquisition_cents"], f["overhead_cents"], **item["schedule"])
        status, fee, net = "sold", sale["fee_cents"], sale["net_cents"]
    lot.update(exited=now().isoformat(), status=status, quantity=0, simulated_days=days, sale_cents=price, fee_cents=fee,
               net_cents=net, variance_cents=net-f["net_cents"])
    db.audit(q, "trading_exit", **lot)
    return lot


def report(q):
    lots = list(_positions(q).values())
    opened = [r for r in lots if r["status"] == "open"]
    sold = [r for r in lots if r["status"] == "sold"]
    return dict(simulated=True, booked=False, currency="EUR", authorized_cents=0, inventory=opened,
                operations=lots, sales=len(sold), writeoffs=sum(r["status"] == "written_off" for r in lots),
                exposure_cents=sum(r["exposure_cents"] for r in opened),
                used_cents=sum(r["exposure_cents"] for r in lots), ceiling_cents=BUDGET_CENTS,
                net_cents=sum(r.get("net_cents", 0) for r in lots),
                mean_days_to_sell=sum(r["simulated_days"] for r in sold)/len(sold) if sold else None)


def _prices(q, dossier):
    history, last = [], {}
    for e in finance._events(q, "research_source"):
        r = e["record"]
        if e["dossier_id"] != dossier or r["kind"] != "offer":
            continue
        k = (r["url"], r["currency"])
        history.append(dict(url=k[0], currency=k[1], observed=r["observed"], price_cents=r["price_cents"],
                            change_cents=r["price_cents"]-last[k] if k in last else None))
        last[k] = r["price_cents"]
    return history


def _history(q):
    return resale.performance({r["id"]: r for r in _events(q, "quote")}, _positions(q).values())


def _portfolio(q):
    metrics = report(q)
    reserved = _reserved(q)
    return dict(simulated=True, booked=False, authorized_cents=0, history=_history(q),
                open_cents=metrics["exposure_cents"], reserved_cents=reserved,
                committed_cents=metrics["exposure_cents"]+reserved, used_cents=metrics["used_cents"],
                remaining_cents=BUDGET_CENTS-metrics["used_cents"]-reserved, net_cents=metrics["net_cents"])


def _inspect(db, q, row):
    try:
        approval = _authorized(db, q, row)
    except Refused:
        approval = None
    capacity = False
    if approval:
        from .strategy import controls
        if controls(q).get(row["dossier_id"], {}).get("cancelled"):
            approval = None
    if approval:
        try:
            _capacity(q, row)
            capacity = True
        except Refused:
            pass
    return dict(id=row["id"], rights=row["rights"], fraud=row["fraud"], loss=row["loss"],
                supplier=_host(row["supplier"]["url"]), category=row["category"],
                review=approval, flags=row.get("flags", ["refresh"]), blocks=row["blocks"],
                simulation_eligible=capacity, verified_for_purchase=False, **resale.analysis(row))


def _compare(db, q, ids):
    if not 2 <= len(ids) <= 5 or len(set(ids)) != len(ids):
        raise Refused("Compara entre dos y cinco ofertas distintas")
    history = _history(q)
    rows = []
    for key in ids:
        item = _get(q, key)
        view = _inspect(db, q, item)
        rows.append(dict(id=key, eligible=view["simulation_eligible"], supplier=view["supplier"],
                         category=view["category"], stress_cents=view["stress_cents"], roi_bps=view["roi_bps"],
                         **resale.rank(item, history)))
    rows.sort(key=lambda r: (not r["eligible"], -r["priority"], -r["stress_cents"], -r["roi_bps"], r["id"]))
    best = next((r for r in rows if r["eligible"]), None)
    alternative = next((r for r in rows if r["eligible"] and r["supplier"] != best["supplier"]
                        and r["category"] != best["category"]), None)
    return dict(ranking=rows, first=best and best["id"], diversify=alternative and alternative["id"],
                simulated=True, authorized_cents=0)


def command(memory, instruction, actor="simulation"):
    head, _, scope = instruction.partition("|")
    args = head.split()
    if not args or args == ["help"]:
        return HELP
    settlements.operator(memory, actor)
    with memory.transaction() as q:
        db = BoundMemory(q)
        action, *a = args
        if args == ["categories"]:
            return sorted(resale.GUIDES)
        if args == ["benchmark"]:
            return resale.benchmark()
        if action == "guide" and len(a) == 1:
            return resale.guide(a[0])
        if args == ["portfolio"]:
            return _portfolio(q)
        if action == "compare":
            return _compare(db, q, a)
        if action == "analyze" and len(a) == 1:
            return _inspect(db, q, _get(q, a[0]))
        if action == "trace" and len(a) == 1:
            row = _get(q, a[0])
            return dict(quote={k: row[k] for k in ("id", "digest", "revision", "research_id", "supplier",
                        "terms", "rights", "scope", "offer", "evidence", "schedule", "review_task")},
                        lot=_positions(q).get(a[0]), current_review=_inspect(db, q, row)["review"],
                        simulated=True, booked=False, authorized_cents=0)
        if args == ["results"]:
            return report(q)
        if args == ["inventory"]:
            return dict(simulated=True, inventory=report(q)["inventory"])
        if args == ["list"]:
            rows = {}
            for row in sorted(_events(q, "quote"), key=lambda r: r["revision"]):
                rows[row["dossier_id"]] = row
            for dossier, row in rows.items():
                current = research._build(db, dossier, q)
                if not _current(row, current):
                    row["blocks"] = ["stale"]
            return [dict(id=r["id"], product=r["product"], priority=r["priority"],
                         net_cents=r["finance"]["net_cents"], blocks=r["blocks"], review_task=r["review_task"])
                    for r in sorted(rows.values(), key=lambda r: (bool(r["blocks"]), -r["priority"]))]
        if action == "prices" and len(a) == 1:
            db.load(a[0])
            return _prices(q, a[0])
        if action == "sources" and len(a) == 1:
            return suppliers(research._build(db, a[0], q))
        if action == "show" and len(a) == 1:
            item = _get(q, a[0])
            try:
                verdict = _authorized(db, q, item)
            except Refused:
                verdict = None
            return dict(item, current_approval=verdict)
        db.require_running(q)
        if action == "assess" and len(a) == 14:
            return _quote(db, q, a, scope.strip())
        if action == "enter" and len(a) == 2:
            return _enter(db, q, _get(q, a[0]), a[1])
        if action == "sell" and len(a) == 3:
            return _exit(db, q, _get(q, a[0]), finance._number(a[1]), finance._number(a[2]))
        if action == "writeoff" and len(a) == 2:
            return _exit(db, q, _get(q, a[0]), None, finance._number(a[1]))
    raise Refused(HELP)
