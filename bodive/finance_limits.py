"""Owner-defined sublimits under one non-renewable ceiling. All writes under Memory's lock."""
import json

from . import settlements, tasks
from .memory import BUDGET_CENTS, Refused, now

TEAMS = ("director", *tasks.DEPARTMENTS, "shared")


def policy(q):
    row = q("select detail from events where name='finance_limits' order by created_at desc,id desc limit 1").fetchone()
    if not row:
        return dict(protected_cents=0, caps={}, revision=0)
    result = json.loads(row["detail"])
    if (not set(result["caps"]).issubset(TEAMS)
            or any(type(n) is not int or not 0 <= n <= BUDGET_CENTS
                   for n in (result["protected_cents"], *result["caps"].values()))):
        raise Refused("Política presupuestaria inválida")
    return result


def configure(memory, target, amount, actor):
    settlements.operator(memory, actor)
    if target not in (*TEAMS, "reserve") or type(amount) is not int or not 0 <= amount <= BUDGET_CENTS:
        raise Refused("Indica un departamento o reserve y un importe de 0 a 10000 céntimos")
    with memory.transaction() as q:
        memory.require_running(q)
        current = policy(q)
        caps = dict(current["caps"])
        protected = current["protected_cents"]
        if target == "reserve":
            protected = amount
        else:
            caps[target] = amount
        if protected != current["protected_cents"] or caps != current["caps"]:
            memory.audit(q, "finance_limits", revision=current["revision"]+1, actor=actor,
                         protected_cents=protected, caps=caps)
            enforce(memory, q, now().isoformat())
        return dict(mode=memory.mode, caps=caps, protected_cents=protected, authorized=False)


def enforce(memory, q, at):
    """Check proposed state before commit, including late task assignment and old claims."""
    from .finance import _position
    if memory.reserved(q, at) > BUDGET_CENTS:
        raise Refused("La reserva y los compromisos superan el presupuesto de 100 EUR")
    caps = policy(q)["caps"]
    if not caps:
        return
    assignments = {t["approval"]: t["department"] for t in tasks._tasks(q).values() if t["approval"]}
    totals = dict.fromkeys(TEAMS, 0)
    totals["shared"] = q("select coalesce(sum(cents),0) n from ledger where kind='expense' "
                         "and approval_id is null").fetchone()["n"]
    for row in q("select a.id,a.payload,a.kind,a.max_cents,a.status,l.cents from approvals a "
                 "left join ledger l on a.id=l.approval_id and l.kind='expense' "
                 "where a.max_cents>0 and (a.status='claimed' or (a.status='approved' and a.expires_at>?) "
                 "or l.cents is not null)", at):
        dept = _position(row, assignments)[1]
        if dept not in totals:
            raise Refused("Centro de coste desconocido")
        totals[dept] += row["cents"] if row["cents"] is not None else row["max_cents"]
    for team, limit in caps.items():
        if totals[team] > limit:
            raise Refused("Supera el límite acumulado de "+team)


def risk(used, cap):
    if used > cap:
        return "exceeded"
    if used == cap:
        return "exhausted" if cap else None
    return "near_limit" if used*5 >= cap*4 else None


def analyze(settings, budget, departments):
    """Caps overlap the same pool. They are never additional authorizations."""
    available = budget["available_cents"]
    alerts = []
    level = risk(BUDGET_CENTS-available, BUDGET_CENTS)
    if level:
        alerts.append("company."+level)
    if budget["claimed_cents"]:
        alerts.append("company.reconcile_claims")
    for team, row in departments.items():
        cap = settings["caps"].get(team)
        used = row["expenses_cents"] + row["held_cents"]
        room = available if cap is None else min(available, cap-used)
        row.update(limit_cents=cap, headroom_cents=max(0, room), committed_cents=used)
        if cap is not None and (level := risk(used, cap)):
            alerts.append(team+"."+level)
    budget.update(protected_cents=settings["protected_cents"], alerts=sorted(alerts),
                  caps=settings["caps"], revision=settings["revision"])
