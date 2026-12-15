"""Bounded event-driven coordination. No provider, payment or approval execution."""
from collections import Counter
from datetime import timedelta
import json

from . import (campaigns, company_reports as reports, director, discovery, exchange, experiments, finance, gaming, intelligence,
               research, review, review_audit, settlements, strategy, studio, tasks, trading)
from .memory import BoundMemory, Refused, now

STEP_LIMIT = 4
DAILY_LIMIT = 32
ATTEMPTS = 3
WINDOW = 16
HELP = """Director · coordinación interna
/company status · /company run · /company pending
/company memory [departamento] · /company report day|week|month
/company team · /company inbox EQUIPO · /company cases · /company seen ID
/company alerts on|off · informes y avisos privados
Sin pagos, IA, publicación ni contacto comercial. /stop detiene el ciclo.\n""" + strategy.HELP
SOURCES = ("studio_issue", "research_signal", "strategy_control", "dossier_saved", "discovery_snapshot", "research_brief", "research_source", "research_report",
           "local_queue_state", "studio_version", "review_note", "review_outcome", "review_report",
           "finance_limits", "finance_use", "finance_settled", "finance_refund", "finance_pending", "finance_void", "marketing_campaign", "marketing_evidence",
           "trading_quote", "trading_exit", "gaming_check", "gaming_proposal", "approval_requested",
           "approved", "rejected", "operation_completed", "operation_claimed", "hosting_recorded",
           "research_limits", "company_alerts", "shop_dashboard", "resume", "community_snapshot", "competition_snapshot")


def _bound(memory, q):
    db = BoundMemory(q)
    db.mode = memory.mode
    return db


def _signal(q, day):
    # Events are append-only. A quiet worker does not rebuild reports or replay jobs.
    marks = ",".join("?" for _ in SOURCES)
    count = q(f"select count(*) as n from events where name in ({marks})", *SOURCES).fetchone()["n"]
    return [day, count, 20]


def _action(departments, action, subject, priority, reason, version):
    key = review._digest([action, subject, version])
    return dict(key=key, departments=departments.split(), action=action, subject=subject,
                priority=max(0, min(12, priority)), reason=reason)


def _strategy(cash, catalog, records, results):
    """Learn by audience. Cash is partitioned by product, never by unverified claims."""
    weights = Counter()
    for dossier, product in catalog.items():
        bucket = cash["products"][dossier]
        if not bucket["payouts"]:
            continue
        positive = bucket["profit_cents"] > 0 and not bucket["refunds_cents"]
        weights[product["audience"].casefold()] += 2 if positive else -3
    for row in records.values():
        if results[row["id"]]["action"] in {"retire", "pause"}:
            weights[row["audience"].casefold()] -= 1
    return {k: max(-3, min(2, n)) for k, n in weights.items()}


def _plan(db, q, jobs, cash, *, focus=None, projects=None):
    catalog = {v["dossier_id"]: v for v in sorted(studio._versions(q), key=lambda v: v["version"])}
    records = campaigns._records(q)
    results = {r["id"]: campaigns._result(q, r) for r in records.values()}
    weights = _strategy(cash, catalog, records, results)
    candidates = []
    if projects is None:
        projects = {}
    states = strategy.controls(q)
    evidence = intelligence.history(q)
    pilots = strategy.campaign_signals(records, results)
    current = None
    failures = Counter(row["subject"] for row in reports.recent(q, limit=64)
                       if row["outcome"] in {"paused", "retry"})

    def add(*args):
        action = _action(*args)
        if strategy.route(current, action):
            candidates.append(action)

    for item in jobs.values():
        if item["state"] == "failed":
            add(item["department"], "escalate", item["id"], 10, "fallo pendiente de diagnóstico", item["revision"])
        if item["state"] == "completed" and item["failures"] + item["recoveries"]:
            add(item["department"], "resolved", item["id"], 5, "recuperación comprobada", item["revision"])

    snapshot = db.get_discovery()
    if snapshot and discovery.recent(snapshot["snapshot"]):
        pulse = intelligence.pulse(q, snapshot)
        if pulse["leads"]:
            leads = [[r["topic"], r["problem"], r["urls"]] for r in pulse["leads"]]
            add("research director", "market_alert", "discovery", 5,
                "Nuevas consultas recurrentes · /research pulse", leads)
        rows = snapshot["snapshot"]["candidates"]
        hits = [r for r in rows if r.get("recurring") and r["status"] == "sampled"]
        hit = next((r for r in hits if "signal-"+review._digest(r["topic"]) not in jobs), None)
        if hit:
            add("research", "shortlist", snapshot["discovery_id"], 3, hit["topic"], hit["topic"])
        elif not hits:
            add("research", "hold", "discovery", 1, "sin recurrencia demostrada",
                [(r["topic"], r["status"], r.get("recurring")) for r in rows])

    for row in records.values():
        result = results[row["id"]]
        if result["action"] not in {"pending", "observe"}:
            add("marketing finance research", "feedback", row["id"], 9,
                result["action"], [result["action"], result["matched_retained"], result["metrics"], result["attribution"]])
    trade_history = trading._history(q)
    for result in finance._events(q, "trading_exit"):
        quote = trading._get(q, result["id"])
        teams = "trading gaming" if quote.get("gaming") else "trading"
        add(teams, "simulation", result["id"], 4,
            f"Solo simulación · neto {result['net_cents']} · desviación {result['variance_cents']} céntimos",
            result["status"])
    for sale in cash["pending_sales"]:
        add("finance", "reconcile", sale["sale"], 10, "cobro sin conciliar", sale["sale"])

    # Active tasks and settled products remain eligible even outside the research window.
    dossiers = list(catalog)
    for task in jobs.values():
        if task["state"] in tasks.ACTIVE:
            linked = strategy.linked(q, task)
            if linked:
                dossiers.append(linked)
    for row in q("select detail from events where name in ('research_brief','research_source',"
                 "'research_report','research_signal','gaming_check','trading_quote') order by created_at desc,id desc limit 128"):
        dossiers.append(json.loads(row["detail"])["dossier_id"])
        if len(set(dossiers)-set(catalog)) >= WINDOW:
            break

    if focus and any(r["dossier_id"] == focus for r in finance._events(q, "research_brief")):
        dossiers.append(focus)
    for key in dict.fromkeys(dossiers):
        study = research._build(db, key, q)
        context = review._context(study)
        product = catalog.get(key)
        game = gaming.latest(q, key)
        quote = trading._latest(q, key) if study["model"] == "resale" else None
        shift = weights.get(study["hypotheses"]["customer"].casefold(), 0)
        penalty = min(2, failures[key])
        market = intelligence.evaluate(study, evidence[key])
        delta = market["shift"]
        if quote:
            penalty += trading.resale.rank(quote, trade_history)["penalty"]
        priority = research.adjusted_priority(study["priority"], shift - penalty + delta)
        reason = f"Research {study['priority']} · resultados {shift:+d} · fallos -{penalty} · mercado {delta:+d}"
        current = projects[key] = strategy.project(
            q, cash, study, product, quote, states.get(key, {}),
            pilots.get(product["product_id"], []) if product else [], priority)
        current["market"] = dict(shift=delta, alerts=sorted(market["alerts"]))
        if market["alerts"] and not current["cancelled"]:
            add("research director", "market_alert", key, 8,
                "Research · "+", ".join(sorted(market["alerts"]))+" · /research intel "+key, market["alerts"])
        if game and not gaming.valid(game):
            current["risks"].append("derechos caducados o revocados")
            add("gaming research", "hold", key, 9, "derechos caducados o revocados", game["id"])
            continue

        if game or quote:
            scope = "gaming" if game else "trading"
            audit = f"audit-{scope}-{key}"
            if study["model"] == "resale" and not quote:
                add("research trading", "hold", key, priority, "falta oferta y licencia", context)
                continue
            if _review_step(q, jobs, study, audit, scope, add):
                continue
            if game:
                verdict = review._latest(q, audit)
                if not review._get(q, "gaming_proposal", verdict["id"]):
                    game_job = jobs.get("gaming-"+review._digest(verdict["id"]))
                    if not game_job or game_job["state"] == "pending":
                        add("gaming", "gaming", key, priority, reason, verdict["id"])
                    continue
            if quote:
                if "trade-"+quote["id"] not in jobs:
                    add("trading finance", "trade", quote["id"], priority, reason,
                        [review._latest(q, audit)["id"], [v["status"] for v in trading._positions(q).values()]])
                continue
        if study["model"] == "resale":
            add("research trading", "hold", key, priority, "verificar oferta de reventa", context)
            continue

        if product:
            task = product["review_id"]
            bucket = cash["products"][key]
            if bucket["payouts"]:
                add("finance review research", "learn", key, 11,
                    f"Neto {bucket['profit_cents']} céntimos · ajuste de audiencia {shift:+d}", bucket)
            if _review_step(q, jobs, study, task, "studio", add, product):
                continue
            if not current["campaigns"]:
                if sum(row["state"] != "closed" for row in records.values()) >= 2:
                    current["next_step"] = "esperar hueco de campaña"
                    continue
                # Reconsider a blocked channel only when relevant evidence or occupancy changes.
                verdict = review._latest(q, task)
                options = campaigns._channels(q, records, study, task)
                occupied = sorted({r["channel"] for r in records.values() if r["state"] != "closed"})
                add("marketing finance research review", "draft", task, priority, reason,
                    [verdict["id"], options, occupied])
            continue

        if (study["confidence"] != "medium" or study["blocks"] or study["priority"] <= 0
                or any(r["kind"] in {"risk", "denied"} for r in study["reported_sources"])):
            add("research", "hold", key, priority, "demanda, precios o riesgos insuficientemente documentados", context)
            continue
        if review_audit.screen(study):
            add("research review", "hold", key, priority, "revisar ventaja, precio o promesas", context)
            continue
        try:
            studio.tools.recipe(study["product"])
        except Refused:
            add("research studio", "hold", key, priority, "formato sin generador verificado", context)
            continue
        # The evidence fingerprint excludes the daily report date. Reuse an existing
        # human validation but never complete an operator's task on their behalf.
        today = review._digest(study)
        research_job = jobs.get("research-"+today)
        if research_job and research_job["state"] != "completed":
            continue
        if any(t.get("binding", {}).get("dossier_id") == key and t["department"] == "studio"
               and t["state"] in {"claimed", "failed", "cancelled"} and t["binding"]["report_id"] == today
               for t in jobs.values()):
            continue
        add("research studio", "build", key, priority, reason,
            [context, studio._fingerprint(), game and game["id"]])
    return candidates, weights


def _review_step(q, jobs, study, task, domain, add, product=None):
    """A recalc may lower a verdict. Only the original operator path can add evidence."""
    job = jobs.get(task)
    if not job or job["state"] not in {"pending", "completed"}:
        return True
    prior = review._latest(q, task)
    context, _ = review.assessment_context(q, domain, study)
    if product:
        product = review._record(q, task)
    fingerprint = review._fingerprint(context, product, *review._inputs(q, task, context))
    if not prior or prior["fingerprint"] != fingerprint:
        add("review "+domain, "evaluate", task, 12, "cambio de evidencias o resultados", fingerprint)
        return True
    if not prior["approved"]:
        add("review research "+domain, "improve" if prior["request_correction"] else "hold",
            task, 6, "Review · "+", ".join(prior["blocks"] or [prior["decision"]]),
            [prior["id"], studio._fingerprint()] if prior["request_correction"] else prior["id"])
        return True
    return False


def _claim(db, job):
    turn = tasks.claim(db, target=job["id"])
    if not turn:
        raise Refused("Turno no disponible")
    return turn["claim_id"]


def _execute(db, q, action):
    kind, key = action["action"], action["subject"]
    if kind == "market_alert":
        return "owner", action["reason"]
    if kind == "shortlist":
        detail = db.get_discovery(key)
        row = next(r for r in detail["snapshot"]["candidates"] if r["topic"] == action["reason"])
        # A discussion is not a purchase signal. One open internal validation per topic.
        job = tasks.add(db, "signal-"+review._digest(row["topic"]), "research",
                        "Contrastar "+row["topic"], 3, "Dosier con intención y ofertas verificables",
                        binding=dict(role="signal", snapshot=key))
        return "owner", "/director show "+job["id"]
    if kind == "build":
        report = research.report(db, key)
        source = director.command(db, "research "+key)
        if source["state"] == "pending":
            proof = review._context(report)
            tasks.update(db, source["id"], _claim(db, source), "done",
                         "Control automático de recurrencia, intención declarada y comparables · "+proof)
        job = studio.order(db, key)
        turn = _claim(db, job)
        studio.prototype(db, job["id"], turn)
        item = studio.build(db, job["id"], turn)
        return "done", item["review_id"]
    if kind == "evaluate":
        job = tasks.report(db, key)
        turn = _claim(db, job) if job["state"] == "pending" else None
        result = review._evaluate(db, key, turn, "director:rules")
        return "done", result["id"]
    if kind == "gaming":
        job = gaming.order(db, key)
        proposal = gaming._proposal(db, q, key, _claim(db, job))
        return "done", proposal["verdict"]
    if kind == "trade":
        return "done", trading.propose(db, key)["id"]
    if kind == "draft":
        return exchange.draft(db, q, action)
    if kind == "reconcile":
        return "owner", "Contrastar liquidación · /finance pending"
    if kind == "escalate":
        return "paused", "Revisar fallo · /director show "+key
    if kind == "improve" or (kind == "hold" and action["departments"][0] == "review"):
        return exchange.follow_up(db, q, action)
    if kind == "feedback":
        row = campaigns._records(q)[key]
        return "observed", experiments.record(db, q, row, campaigns._result(q, row))["lesson"]
    return "observed", action["reason"]


def _usage(q, day):
    return [json.loads(row["detail"]) for row in q(
        "select detail from events where name='company_decision' and created_at>=?", day)]


def _apply(db, q, action, clock):
    key = action["key"]
    last = review._get(q, "company_failure", key+"-2") or review._get(q, "company_failure", key+"-1")
    attempt = 1 if not last else last["attempt"]+1
    if last and last["retry_at"] > clock.isoformat():
        return None
    q("savepoint internal_step")
    try:
        outcome, result = _execute(db, q, action)
    except Exception as exc:
        q("rollback to savepoint internal_step")
        # No exception bodies, tokens, customer details or approval payloads in memory.
        result = f"{action['action']} · {action['subject']} · {type(exc).__name__}"
        if isinstance(exc, Refused) or attempt >= ATTEMPTS:
            outcome = "paused"
        else:
            outcome = "retry"
            retry_at = clock+timedelta(minutes=5*attempt)
            review._save(q, "company_failure", key+"-"+str(attempt),
                         dict(attempt=attempt, retry_at=retry_at.isoformat()))
    finally:
        q("release savepoint internal_step")
    item = dict(action, outcome=outcome, result=result, attempt=attempt, mode=db.mode,
                recorded_at=clock.isoformat(), authorized_cents=0)
    review._save(q, "company_decision", key if outcome != "retry" else f"{key}-{attempt}", item)
    exchange.escalate(q, item)
    return item


def _cycle(memory, delivery):
    with memory.transaction() as q:
        clock = now()
        day = clock.date().isoformat()
        db = _bound(memory, q)
        idle = dict(processed=0, decisions=[], mode=memory.mode)
        if q("select stopped from control where id=1").fetchone()["stopped"]:
            return dict(idle, stopped=True), None
        signal = _signal(q, day)
        previous = q("select detail from events where name='company_cycle' order by created_at desc,id desc limit 1").fetchone()
        state = json.loads(previous["detail"]) if previous else {}
        if state.get("signal") == signal and state["wake"] > clock.isoformat():
            return idle, None
        jobs = tasks._tasks(q)
        recovered = tasks.recover(db, q, jobs, clock.isoformat())
        cash = finance.report(db)
        generated = []
        for period in reports.PERIODS:
            data, fresh = reports.period_report(q, memory.mode, period, clock.date())
            if fresh:
                generated.append(data)
        usage = _usage(q, day)
        capacity = max(0, min(STEP_LIMIT, DAILY_LIMIT-len(usage)))
        projects = {}
        agenda, weights = (_plan(db, q, jobs, cash, projects=projects) if capacity
                           else ([], state.get("weights", {})))
        for job in recovered:
            agenda.append(_action(job["department"], "recovered", job["id"], 12, job["error"], job["revision"]))
        decisions = []
        builds = sum(d["action"] == "build" and d["outcome"] == "done" for d in usage)
        busy = sum(t["state"] == "claimed" for t in jobs.values()) >= tasks.MAX_CLAIMED
        backlog = False
        # Redistribute spare slots. A department cannot starve the others in a burst.
        assigned = Counter(t["department"] for t in jobs.values() if t["state"] == "claimed")
        while agenda and capacity:
            action = max(agenda, key=lambda a: strategy.order(a, assigned))
            agenda.remove(action)
            if review._get(q, "company_decision", action["key"]):
                continue
            if busy and action["action"] in {"build", "evaluate", "gaming"}:
                continue
            if builds and action["action"] == "build":
                continue
            if len(decisions) >= capacity:
                backlog = True
                break
            item = _apply(db, q, action, clock)
            if not item:
                backlog = True
                continue
            decisions.append(item)
            assigned[exchange.receiver(item)] += 1
            backlog |= item["outcome"] == "retry"
            builds += int(item["action"] == "build" and item["outcome"] == "done")
        # Record changes in scarce capacity allocation, never a repeated narrative.
        plan_id = state.get("strategy_id")
        if capacity:
            priorities = {k: {f: p[f] for f in ("priority", "impact_cents", "hold", "next_step", "cancelled")}
                          for k, p in projects.items()}
            plan_id = review._digest(priorities)
            if plan_id != state.get("strategy_id") and not review._get(q, "strategy_plan", plan_id):
                review._save(q, "strategy_plan", plan_id, dict(projects=priorities, authorized_cents=0))
        wake = min([t["lease_until"] for t in jobs.values() if t["state"] == "claimed"]
                   + [(clock+timedelta(minutes=5 if backlog else 1440)).isoformat()])
        db.audit(q, "company_cycle", signal=signal, wake=wake, processed=len(decisions), at=clock.isoformat(),
                 weights=weights, strategy_id=plan_id, recovered=len(recovered))
        message = reports.notice(q, generated, decisions, cash["budget"]) if delivery else None
        return dict(idle, processed=len(decisions), decisions=decisions, recovered=len(recovered),
                    reports=[r["id"] for r in generated]), message


def run(memory, telegram=None):
    result, message = _cycle(memory, telegram is not None and memory.mode == "live")
    if message:
        memory.check_running()
        telegram.send(message)
    return result


def command(memory, instruction, actor="simulation"):
    args = instruction.split()
    if not args or args == ["help"]:
        return HELP
    settlements.operator(memory, actor)
    if args == ["run"]:
        return run(memory)
    with memory.transaction() as q:
        db = _bound(memory, q)
        if args[0] in {"cancel", "reopen"}:
            return strategy.control(db, q, args, actor)
        if args[0] in {"board", "portfolio", "invest"}:
            cash, jobs = finance.report(db), tasks._tasks(q)
            key = args[1] if len(args) > 1 else None
            projects = {}
            _plan(db, q, jobs, cash, focus=key, projects=projects)
            if args[0] == "invest":
                return strategy.invest(db, q, args, projects, cash)
            if args[0] == "portfolio" and len(args) <= 2:
                return strategy.portfolio(db, q, projects, cash, key)
            if args == ["board"]:
                day = now().date()
                return strategy.board(strategy.overview(db, q, cash, projects, jobs, day,
                                      _usage(q, day.isoformat()), DAILY_LIMIT))
            raise Refused(HELP)
        if args == ["team"]:
            return exchange.metrics(db, q, finance.report(db))
        if args == ["cases"]:
            return exchange.cases(q)
        if args[0] == "inbox" and len(args) == 2:
            return exchange.inbox(q, args[1])
        if args[0] == "seen" and len(args) == 2:
            return exchange.seen(db, q, args[1], actor)
        if args == ["pending"]:
            return reports.pending(q)
        if args[0] == "memory" and len(args) <= 2:
            department = args[1] if len(args) == 2 else "director"
            if department not in (*tasks.DEPARTMENTS, "director"):
                raise Refused(HELP)
            return reports.recent(q, department)
        if args == ["status"]:
            day = now().date().isoformat()
            current = finance.report(db)
            latest = q("select detail from events where name='company_cycle' order by created_at desc,id desc limit 1").fetchone()
            return dict(mode=memory.mode, stopped=current["stopped"], budget=current["budget"],
                        finance=current["company"], pending=len(reports.pending(q)), alerts=reports.enabled(q),
                        departments=tasks.report(db)["departments"], research=db.research_status(),
                        daily_steps=len(_usage(q, day)), daily_limit=DAILY_LIMIT, automated_model_calls=0,
                        simultaneous_limit=tasks.MAX_CLAIMED, attempts_limit=ATTEMPTS,
                        last_cycle=json.loads(latest["detail"]) if latest else None)
        db.require_running(q)
        if args[0] == "report" and len(args) == 2:
            return reports.period_report(q, memory.mode, args[1], now().date())[0]
        if args in (["alerts", "on"], ["alerts", "off"]):
            enabled = args[1] == "on"
            if reports.enabled(q) != enabled:
                db.audit(q, "company_alerts", enabled=enabled, actor=actor)
            return dict(alerts=enabled)
    raise Refused(HELP)
