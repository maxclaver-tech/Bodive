"""Transactional internal messages. Only typed domain handlers can perform work."""
from collections import Counter
import json

from . import campaigns, finance, organic, research, review, studio, tasks
from .memory import Refused, now

GOAL = "first_retained_profitable_order"
TEAMS = ("director", *tasks.DEPARTMENTS)
# Senders/recipients are internal roles. No routing from Telegram text, URLs or evidence.
ROUTES = {
    "conversion": ("marketing", "studio"),
    "investigate": ("director", "research"),
    "build": ("research", "studio"),
    "revise": ("review", "studio"),
    "check_product": ("studio", "review"),
    "check_trade": ("trading", "review"),
    "check_game": ("gaming", "review"),
    "game_proposal": ("review", "gaming"),
    "simulation": ("review", "trading"),
    "game_simulation": ("gaming", "trading"),
    "refresh": ("review", "research"),
    "repair": ("review", "studio"),
    "margin": ("marketing", "finance"),
    "alternatives": ("marketing", "research"),
    "eligibility": ("marketing", "review"),
    "arbitrate": ("marketing", "director"),
    "prepare": ("finance", "marketing"),
}


def _request(q, topic, thread, subject, dependencies=()):
    if topic not in ROUTES:
        raise Refused("Solicitud interna desconocida")
    sender, recipient = ROUTES[topic]
    message = dict(protocol=1, goal=GOAL, topic=topic, sender=sender, recipient=recipient,
                   thread=thread, subject=subject, dependencies=sorted(dependencies), authorized_cents=0)
    key = review._digest([thread, topic])
    previous = review._get(q, "team_request", key)
    if previous:
        if previous != message:
            raise Refused("Conflicto de mensaje")
    else:
        review._save(q, "team_request", key, message)
    return key


def _reply(q, key, result):
    request = review._get(q, "team_request", key)
    if not request:
        raise Refused("Falta solicitud")
    previous = review._get(q, "team_reply", key)
    reply = dict(protocol=1, request=key, thread=request["thread"], sender=request["recipient"],
                 recipient=request["sender"], result=result, authorized_cents=0)
    if previous and previous != reply:
        raise Refused("Respuesta incompatible")
    if not previous:
        review._save(q, "team_reply", key, reply)
    return result


def receiver(action):
    return {"build": "studio", "improve": "studio", "draft": "marketing",
            "escalate": "director", "evaluate": "review"}.get(
                action["action"], action["departments"][0])


def _topic(job):
    link = job["binding"]
    role = link["role"]
    if role == "trading" and any(d.startswith("audit-gaming-") for d in job["dependencies"]):
        return "game_simulation"
    if role == "review":
        if link.get("studio_task"):
            return "check_product"
        return {"trading": "check_trade", "gaming": "check_game"}[link["domain"]]
    return {"conversion": "conversion", "research": "investigate", "signal": "investigate",
            "studio": "revise" if link.get("defect") else "build",
            "gaming": "game_proposal", "trading": "simulation"}[role]


def delegate(q, job):
    """The queue is the outbox. Write the envelope and task under the same lock."""
    try:
        topic = _topic(job)
    except KeyError:
        raise Refused("Tipo de delegación desconocido") from None
    if job["approval"] or ROUTES[topic][1] != job["department"]:
        raise Refused("Solo delegación interna sin permisos")
    return _request(q, topic, job["id"], job["id"], job["dependencies"])


def validate(q, job):
    if not job.get("dispatch"):  # Tasks created before phase 13 and manual work.
        return
    row = review._get(q, "team_request", job["dispatch"])
    if (not row or row["protocol"] != 1 or row["goal"] != GOAL or row["thread"] != job["id"]
            or row["topic"] != _topic(job) or row["subject"] != job["id"]
            or (row["sender"], row["recipient"]) != ROUTES[row["topic"]]
            or row["recipient"] != job["department"] or row["dependencies"] != job["dependencies"]
            or job["approval"] or row["authorized_cents"] != 0
            or review._get(q, "team_reply", job["dispatch"])):
        raise Refused("Entrega no vigente")


def finish(q, job):
    validate(q, job)
    # Do not duplicate free-form operator evidence in inboxes.
    _reply(q, job["dispatch"], dict(state=job["state"], evidence_digest=(
        review._digest(job["evidence"]) if job["evidence"] else None)))


def _ask(q, action, topic, handler):
    """Local query and reply share the enclosing decision savepoint. Never dispatch free text."""
    key = _request(q, topic, action["key"], action["subject"])
    reply = review._get(q, "team_reply", key)
    if reply:
        return reply["result"]
    return _reply(q, key, handler())


def follow_up(db, q, action):
    task = action["subject"]
    verdict = review._latest(q, task)
    if not verdict or verdict["approved"]:
        raise Refused("Revisar el dictamen vigente")
    dossier = verdict["dossier_id"]

    def refresh():
        data = research.report(db, dossier)
        return dict(report=data["report_id"], confidence=data["confidence"],
                    demand=data["demand"], blocks=data["blocks"])

    def repair():
        if review.correction(q, task) != verdict["id"]:
            raise Refused("Corrección desactualizada")
        product = studio.lookup(db, verdict["product_id"], verdict["version"])
        if product["generator"] == studio._fingerprint():
            return dict(state="generator_required")
        # A changed generator can receive an order, never an approval or a fabricated fix.
        job = studio.order(db, dossier, revise=True)
        if job["state"] not in {"pending", "claimed"}:
            raise Refused("Revisar el estado de la corrección")
        return dict(state=job["state"], task=job["id"])

    if action["action"] == "improve":
        result = _ask(q, action, "repair", repair)
        if "task" in result:
            return "owner", "Verificar corrección de Studio · /director show "+result["task"]
        return "owner", "Falta corregir y probar el generador · /audit history "+task
    data = _ask(q, action, "refresh", refresh)
    return "owner", action["reason"]+" · /research show "+data["report"]+" · /audit history "+task


def resolve(options, margin, eligible, occupied):
    """Marketing's standard channel and at most one Research counterproposal."""
    first = organic.PILOT["channel"]
    by_channel = {row["channel"]: row for row in options if row["channel"] in organic.CHANNELS}
    ranked = sorted(by_channel, key=lambda name: (-by_channel[name]["priority"], name))
    proposals = [first] + [name for name in ranked if name != first][:1]
    rounds = []
    for channel in proposals:
        option = by_channel.get(channel)
        reason = None
        if not eligible:
            reason = "review"
        elif margin <= 0:
            reason = "margin"
        elif not option or option["paused"] or option["cost_cents"] != 0:
            reason = "unavailable"
        elif channel in occupied:
            reason = "capacity"
        elif not (option["in_research"] or option["historical_click_signal"]):
            reason = "no_evidence"
        rounds.append(dict(proposer="marketing" if channel == first else "research",
                           channel=channel, veto=reason, priority=option["priority"] if option else 0))
    viable = [r for r in rounds if not r["veto"]]
    winner = max(viable, key=lambda r: r["priority"])["channel"] if viable else None
    return dict(rounds=rounds, selected=winner, conflict=winner != first,
                rule="veto_then_evidence_then_default", authorized_cents=0)


def draft(db, q, action):
    task = action["subject"]
    verdict = review._latest(q, task)
    if not verdict:
        raise Refused("Falta dictamen")
    study = research.show(db, verdict["research_id"])
    estimate = study["estimates"]
    records = campaigns._records(q)

    def estimate_margin():
        row = finance.optimization.scenarios([estimate["price_cents"]], 1, 0,
            estimate["exposure_cents"], estimate["unit_cost_cents"])["rows"][0]
        return dict(hypothetical_cents=row["hypothetical_profit_cents"], currency="EUR")

    valid = _ask(q, action, "eligibility", lambda: dict(current=review.current_approval(q, task),
                                                        verdict=verdict["id"]))
    margin = _ask(q, action, "margin", estimate_margin)
    channels = _ask(q, action, "alternatives", lambda: campaigns._channels(q, records, study, task))
    occupied = {r["channel"] for r in records.values() if r["state"] != "closed"}
    decision = _ask(q, action, "arbitrate", lambda: resolve(
        channels, margin["hypothetical_cents"], valid["current"], occupied))
    if not decision["selected"]:
        reasons = sorted({r["veto"] for r in decision["rounds"]})
        return "owner", "Director · "+", ".join(reasons)+" · /marketing channels "+task

    def prepare():
        # Revalidate the actual handoff even if an earlier consultation was positive.
        channel = decision["selected"]
        strategy = next(r["next_strategy"] for r in channels if r["channel"] == channel)
        row = campaigns._plan(db, q, records, task, channel, strategy)
        return dict(campaign=row["id"], state=row["state"])

    result = _ask(q, action, "prepare", prepare)
    return "owner", "Verificar ficha y solicitar autorización · /marketing show "+result["campaign"]


def escalate(q, item):
    if item["outcome"] in {"owner", "paused"}:
        review._save(q, "team_case", item["key"], dict(id=item["key"], subject=item["subject"],
            source=item["action"], reason=item["result"], at=item["recorded_at"], authorized_cents=0))


def cases(q, limit=8):
    return [json.loads(row["detail"]) for row in q(
        "select e.detail from events e where e.name='team_case' and not exists "
        "(select 1 from events s where s.id='team_seen-' || substr(e.id,11)) "
        "order by e.created_at,e.id limit ?", limit)]


def seen(db, q, key, actor):
    db.require_running(q)
    if not review._get(q, "team_case", key):
        raise Refused("Aviso desconocido")
    if not review._get(q, "team_seen", key):
        review._save(q, "team_seen", key, dict(at=now().isoformat(), actor=actor))
    return dict(seen=key, authorized_cents=0, external_action=False)


def inbox(q, team):
    if team not in TEAMS:
        raise Refused("Departamento inválido")
    result = []
    # Protocol fields have canonical JSON encoding on both backends.
    for row in q("select id,detail,created_at from events where name='team_request' "
                 "and (detail like ? or detail like ?) order by created_at desc,id desc limit 6",
                 '%"sender":"'+team+'"%','%"recipient":"'+team+'"%'):
        message = json.loads(row["detail"])
        if team not in (message["sender"], message["recipient"]):
            continue
        key = row["id"].removeprefix("team_request-")
        reply = review._get(q, "team_reply", key)
        result.append(dict(id=key, at=row["created_at"], **message,
                           answer=reply["result"] if reply else None))
    return result


def metrics(db, q, cash):
    # Recount unique, attributed settlements, never legacy income or virtual exits.
    paid = {r["sale"] for r in finance._events(q, "finance_settled") if r["net"] > 0}
    returned = {r["sale"] for r in finance._events(q, "finance_refund")}
    tracked = {key for row in campaigns._records(q).values() for key in row["matches"]}
    retained = len((tracked & paid) - returned)
    net = cash["company"]["profit_cents"]
    totals = Counter()
    for row in q("select name,count(*) as n from events where name in "
                 "('team_request','team_reply','team_case','team_seen') group by name"):
        totals[row["name"]] = row["n"]
    return dict(goal=GOAL, mode=db.mode, target_retained=1, attributed_retained=retained,
                net_ledger_cents=net, held_cents=cash["company"]["held_cents"],
                target_met=retained >= 1 and net > 0 and not cash["company"]["held_cents"],
                requests=totals["team_request"], replies=totals["team_reply"],
                open_requests=totals["team_request"]-totals["team_reply"],
                unread=totals["team_case"]-totals["team_seen"])
