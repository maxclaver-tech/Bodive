"""Portfolio policy for the existing Director. No provider or approval executor."""
from collections import Counter
import json

from . import (campaigns, company_reports as reports, exchange, finance, optimization,
               pilot_metrics, review, shop, tasks, trading)
from .memory import Refused

GROWTH = {"build", "draft", "trade", "gaming", "improve"}
HELP = """/company board · /company portfolio [DOSIER]
/company invest DOSIER CÉNTIMOS UNIDADES · solo escenario
/company cancel|reopen DOSIER REVISIÓN CONFIRMO · cartera interna"""


def controls(q):
    latest = {}
    for row in finance._events(q, "strategy_control"):
        key = row["dossier_id"]
        if key not in latest or row["revision"] > latest[key]["revision"]:
            latest[key] = row
    return latest


def linked(q, task):
    link = task.get("binding", {})
    if link.get("quote"):
        return trading._get(q, link["quote"])["dossier_id"]
    if link.get("dossier_id") or link.get("dossier"):
        return link.get("dossier_id") or link["dossier"]
    if link.get("report_id"):
        row = q("select detail from events where id=? and name='research_report'",
                "research-"+link["report_id"]).fetchone()
        if row:
            return json.loads(row["detail"])["dossier_id"]


def cancelled(q, task):
    if task["department"] in {"review", "finance"} or not task.get("binding"):
        return False
    states = controls(q)
    return bool(states and states.get(linked(q, task), {}).get("cancelled"))


def control(db, q, args, actor):
    db.require_running(q)
    if len(args) != 4 or args[3] != "CONFIRMO":
        raise Refused(HELP)
    action, key, revision, _ = args
    db.load(key)
    prior = controls(q).get(key, dict(cancelled=False, revision=0))
    cancel = action == "cancel"
    if str(prior["revision"]) != revision or prior["cancelled"] == cancel:
        raise Refused("Estado desactualizado. Consulta /company portfolio "+key)
    if cancel and any(t["state"] == "claimed" and linked(q, t) == key
                      for t in tasks._tasks(q).values()):
        raise Refused("Hay un turno activo. Espera al cierre o recuperación")
    item = dict(dossier_id=key, revision=prior["revision"]+1, cancelled=cancel, actor=actor)
    review._save(q, "strategy_control", key+"-"+str(item["revision"]), item)
    return item


def scenarios(study, amount=0, units=1):
    e = study["estimates"]
    price, cost = e["price_cents"], e["unit_cost_cents"]
    # Unit cost already includes estimated fees. Stress price, not the fee twice.
    fixed = e["exposure_cents"] + amount
    low, base = optimization.scenarios([price*8//10, price], units, 0, fixed, cost)["rows"]
    return dict(units=units, zero_cents=-fixed, base_cents=base["hypothetical_profit_cents"],
                stress_cents=low["hypothetical_profit_cents"], break_even_units=base["break_even_units"])


def campaign_signals(records, results):
    signals = {}
    for row in records.values():
        result = results[row["id"]]
        signals.setdefault(row["product_id"], []).append({
            k: result[k] for k in ("id", "channel", "state", "action", "advice", "mature", "metrics", "matched_retained")})
    return signals


def project(q, cash, study, product, quote, state, pilots, priority):
    """Risk and economics can only rank or hold already eligible work."""
    key = study["dossier_id"]
    bucket = cash["products"].get(key, {})
    payouts, net = bucket.get("payouts", 0), bucket.get("profit_cents", 0)
    plan = scenarios(study)
    if quote:
        trade = quote["finance"]
        plan = dict(units=1, zero_cents=-trade["exposure_cents"], base_cents=trade["net_cents"],
                    stress_cents=quote["stress_minus_20_cents"], simulated=True)
    expected = None
    if payouts and study["model"] == "digital":
        e = study["estimates"]
        expected = payouts * e["margin_cents"] - e["fixed_cents"]
    risks = list(study["blocks"])
    if quote:
        risks.extend(quote["blocks"])
    if study["confidence"] != "medium":
        risks.append("evidencia insuficiente")
    if any(r["kind"] in {"risk", "denied"} for r in study["reported_sources"]):
        risks.append("riesgo o restricción documentada")
    if product and not review.current_approval(q, product["review_id"]):
        risks.append("falta dictamen vigente de Review")
    failed = sum(p["action"] == "retire" and p["mature"] and
                 p["metrics"]["clicks"] >= pilot_metrics.MIN_VISITS for p in pilots)
    hold = None
    if state.get("cancelled"):
        hold = "cancelado por el propietario"
    elif failed >= 2 and not payouts and not bucket.get("pending_minor"):
        hold = "dos pruebas sin conversión suficiente"
    elif any(p["action"] in {"pause", "reconcile"} for p in pilots):
        hold = "conciliar campaña con Finance y Review"
    elif payouts and (net <= 0 or bucket["refunds_cents"]):
        hold = "revisar pérdidas o devoluciones con Finance"
    elif cash["budget"]["available_cents"] <= 0:
        hold = "presupuesto agotado"
    if hold:
        risks.append(hold)
    upside = plan["stress_cents"]
    adjustment = (2 if upside >= 1000 else 1 if upside > 0 else -2)
    if payouts and net > 0 and not bucket["refunds_cents"]:
        adjustment += 1
    score = max(1, min(12, priority + adjustment)) if priority else 0
    return dict(dossier_id=key, product=study["product"], model=study["model"], priority=score,
                impact_cents=upside, scenarios=plan, risks=risks, hold=hold, revision=state.get("revision", 0),
                cancelled=state.get("cancelled", False), campaigns=pilots, payouts=payouts,
                expected_cents=expected, ledger_cents=net, variance_cents=None if expected is None else net-expected,
                next_step=hold or ("revisar riesgos" if risks else "seguir el flujo del departamento"))


def route(item, action):
    if item is None:
        return True
    action["dossier_id"] = item["dossier_id"]
    kind = action["action"]
    if item["cancelled"] and kind == "hold":
        return False
    if kind in GROWTH:
        if item["hold"] and (kind != "improve" or item["cancelled"]):
            item["next_step"] = item["hold"]
            return False
        action.update(priority=item["priority"], impact_cents=item["impact_cents"])
        action["reason"] += f" · escenario adverso {item['impact_cents']} céntimos"
    if kind not in {"learn", "market_alert"}:
        item["next_step"] = action["reason"] if kind == "hold" else kind
    return True


def order(action, assigned):
    # Incident response and independent controls precede discretionary work.
    return (action["action"] in {"recovered", "escalate", "reconcile", "evaluate", "learn", "feedback"},
            action["priority"] - 3*assigned[exchange.receiver(action)],
            action.get("impact_cents", 0), action["key"])


def invest(db, q, args, projects, cash):
    if (len(args) != 4 or args[1] not in projects or
            any(not v.isascii() or not v.isdigit() or len(v) > 5 for v in args[2:])):
        raise Refused(HELP)
    key = args[1]
    amount, units = map(int, args[2:])
    item = projects[key]
    if not 0 < amount <= 10000 or not 1 <= units <= 1000 or item["model"] != "digital":
        raise Refused("Solo hipótesis digitales de 1–10000 céntimos y 1–1000 unidades")
    from . import research
    plan = scenarios(research._build(db, key, q), amount, units)
    limit = finance.reinvest(db, key)
    reasons = list(item["risks"])
    if cash["company"]["held_cents"] or cash["pending_sales"]:
        reasons.append("conciliar reservas y cobros antes de invertir")
    if amount > limit["ceiling_cents"]:
        reasons.append("supera el techo de Finance")
    if plan["stress_cents"] <= 0:
        reasons.append("sin margen en el escenario adverso")
    return dict(**limit, scenarios=plan, proposed_cents=amount, risks=reasons,
                recommendation="hold" if reasons else "owner_review", authorized_cents=0)


def goals(q, day, cash, jobs, records):
    starts = {p: reports.bounds(day, p)[1].isoformat() for p in reports.PERIODS}
    done = sum(t["state"] == "completed" and t["updated"] >= starts["day"] for t in jobs.values())
    cancelled_keys = {i for i, state in controls(q).items() if state["cancelled"]}
    inactive = {v["product_id"] for k, v in cash["digital_catalog"].items() if k in cancelled_keys}
    drafts = {r["product_id"] for r in records.values() if r["created"] >= starts["week"]
              and r["state"] != "closed" and r["product_id"] not in inactive
              and review.current_approval(q, r["task"])}
    linked_sales = {k for r in records.values() for k in r["matches"]}
    linked_sales.difference_update(r["sale"] for r in finance._events(q, "finance_refund"))
    retained, net = 0, 0
    # finance.report already validated each settlement against the ledger under this lock.
    for row in q("select name,detail from events where created_at>=? and name in "
                 "('finance_settled','finance_refund')", starts["month"]):
        entry = json.loads(row["detail"])
        if row["name"] == "finance_refund":
            net -= entry["cents"]
        else:
            net += entry["net"]
            retained += int(entry["net"] > 0 and entry["sale"] in linked_sales)
    net -= q("select coalesce(sum(cents),0) as n from ledger where kind='expense' and created_at>=?",
             starts["month"]).fetchone()["n"]
    return dict(day=dict(start=starts["day"], completed=done, target=1, met=done >= 1),
                week=dict(start=starts["week"], prepared=len(drafts), target=1, met=bool(drafts)),
                month=dict(start=starts["month"], attributed_retained=retained, target=1,
                           net_cents=net, min_net_cents=1, met=retained >= 1 and net > 0
                           and cash["company"]["profit_cents"] > 0 and not cash["company"]["held_cents"]))


def overview(db, q, cash, projects, jobs, day, usage, limit):
    records = campaigns._records(q)
    queue = tasks.report(db)
    teams = queue["departments"]
    active = queue["active"]
    pending = reports.pending(q)
    store = shop.report(db)
    improvements = []
    for name, row in teams.items():
        work = [t for t in active if t["department"] == name]
        row.update(ready=sum(t["ready"] for t in work), running=sum(t["state"] == "claimed" for t in work),
                   failed=sum(t["state"] == "failed" for t in work),
                   waiting=sum(t["state"] == "pending" and not t["ready"] for t in work),
                   net_cents=cash["departments"][name]["profit_cents"])
        if row["failed"]:
            improvements.append(name+" · diagnosticar fallos en /director status")
        if row["waiting"]:
            improvements.append(name+" · comprobar dependencias, cartera y permisos")
    if cash["stopped"]:
        improvements.insert(0, "Parada activa · revisar la causa antes de reanudar")
    if cash["budget"]["alerts"]:
        improvements.append("Finance · " + ", ".join(cash["budget"]["alerts"]) + " · /finance limits")
    if cash["company"]["held_cents"] or cash["pending_sales"]:
        improvements.append("Finance · contrastar justificantes y cobros en /finance report")
    if pending:
        improvements.append("Propietario · revisar antes de "+pending[0]["expires_at"][:16]+" UTC en /company pending")
    if store["alerts"]:
        improvements.append("Gumroad · revisar incidencias en /shop report")
    for key, row in projects.items():
        if row["next_step"] == "esperar hueco de campaña":
            improvements.append(key[:8]+" · Marketing sin hueco, revisar pilotos activos")
        if row["cancelled"]:
            continue
        if row["hold"]:
            improvements.append(key[:8]+" · "+row["hold"])
        elif row["risks"]:
            improvements.append(key[:8]+" · "+row["risks"][0]+" · /company portfolio")
        elif row["variance_cents"] is not None and row["variance_cents"] < 0:
            improvements.append(key[:8]+" · Finance · contrastar costes y margen previsto")
        elif row["campaigns"] and all(p["state"] == "closed" for p in row["campaigns"]):
            improvements.append(key[:8]+" · Marketing · evaluar otra variante con Review")
    missing = q("select count(*) as n from opportunities").fetchone()["n"]-len(projects)
    if missing:
        improvements.append(f"Research · {missing} dosieres sin evaluación activa en /company portfolio")
    if not projects:
        improvements.append("Research · contrastar recurrencia, intención de compra y ofertas")
    waiting = [p for p in projects.values() if not p["hold"] and p["next_step"] in GROWTH]
    if any(t["action"] == "build" and t["outcome"] == "done" for t in usage):
        for item in waiting:
            if item["next_step"] == "build":
                item["next_step"] = "aplazado por cuota de Studio"
    waiting.sort(key=lambda p: (-p["priority"], -p["impact_cents"], p["dossier_id"]))
    return dict(mode=db.mode, stopped=cash["stopped"], goals=goals(q, day, cash, jobs, records),
                budget=cash["budget"], ledger=cash["company"], teams=teams, active=active,
                approvals=pending, strategy=improvements, catalog=cash["digital_catalog"],
                campaigns=Counter(r["state"] for r in records.values()), store=store,
                team=exchange.metrics(db, q, cash), research=db.research_status(),
                actions_left=max(0, limit-len(usage)), available_turns=max(0, tasks.MAX_CLAIMED -
                sum(t["state"] == "claimed" for t in active)), candidates=waiting)


def board(data):
    g, b, ledger = data["goals"], data["budget"], data["ledger"]
    month, team, store = g["month"], data["team"], data["store"]
    lines = [f"Director · {data['mode']} · UTC · {'DETENIDO' if data['stopped'] else 'supervisado'}",
             f"Día · tareas cerradas {g['day']['completed']}/1 | Semana · productos con campaña vigente "
             f"{g['week']['prepared']}/1",
             f"Mes {month['start'][:7]} · cobros atribuidos y retenidos {month['attributed_retained']}/1 "
             f"· neto {month['net_cents']/100:.2f} EUR · meta {'cumplida' if month['met'] else 'pendiente'}",
             f"Libro EUR · neto {ledger['profit_cents']/100:.2f} · gastos {b['spent_cents']/100:.2f} "
             f"· reservas {ledger['held_cents']/100:.2f} · disponible {b['available_cents']/100:.2f}",
             f"Studio {len(data['catalog'])} · campañas {sum(data['campaigns'].values())} "
             f"· Gumroad en caché {len(store['products'])} ({store['catalog_status']})",
             f"Director · {team['replies']}/{team['requests']} respuestas · {team['unread']} avisos "
             f"· {len(data['approvals'])} autorizaciones pendientes",
             f"Cuotas restantes · {data['actions_left']} pasos · {data['available_turns']} turnos libres",
             "Equipos · cerradas/total · en espera · fallidas · neto EUR"]
    for name, row in data["teams"].items():
        lines.append(f"{name} · {row['completed']}/{row['total']} · {row['waiting']} · "
                     f"{row['failed']} · {row['net_cents']/100:.2f}")
    if data["candidates"] and not data["stopped"] and data["actions_left"]:
        lines.append("Próximos pasos por impacto y capacidad")
    for item in ([] if data["stopped"] or not data["actions_left"] else data["candidates"][:3]):
        lines.append(f"P{item['priority']} · {item['product'][:40]} · {item['next_step']}")
    if not data["candidates"] or data["stopped"] or not data["actions_left"]:
        lines.append("Sin nuevos turnos de crecimiento previstos")
    return "\n".join(lines + data["strategy"][:4] + ["/company portfolio · /company pending · /company cases"])


def portfolio(db, q, projects, cash, key=None):
    states = controls(q)
    briefs = {r["dossier_id"] for r in finance._events(q, "research_brief")}
    rows = []
    for entry in q("select id,dossier from opportunities order by created_at,id"):
        k = entry["id"]
        if key and k != key:
            continue
        item = projects.get(k)
        if not item:
            reason = "fuera de ventana" if k in briefs else "falta /research brief"
            item = dict(dossier_id=k, product=json.loads(entry["dossier"])["evidence"]["topic"],
                        revision=states.get(k, {}).get("revision", 0), cancelled=states.get(k, {}).get("cancelled", False),
                        next_step=reason, priority=0, impact_cents=None)
        if key:
            return dict(item, mode=db.mode, finance=cash["products"].get(k),
                        catalog=cash["digital_catalog"].get(k))
        rows.append({field: item[field] for field in ("dossier_id", "product", "priority", "impact_cents",
                                                     "next_step", "revision", "cancelled")})
    if key:
        raise Refused("Dosier desconocido")
    rows.sort(key=lambda r: (r["cancelled"], -r["priority"], -(r["impact_cents"] or 0)))
    store = shop.report(db)
    return dict(mode=db.mode, projects=rows, catalog_status=store["catalog_status"],
                sales_through=store["through"], gumroad_cache=[
                    {k: p.get(k) for k in ("name", "price", "published", "sales_count", "performance")}
                    for p in store["products"]])
