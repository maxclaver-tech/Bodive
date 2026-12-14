"""Private campaign and department audits. Never mint an approval or modify a task."""
from collections import Counter
from hashlib import sha256

from . import finance, organic, research, review, review_audit, review_policy, tasks
from .memory import BoundMemory, Refused, canonical, now


def _snapshot(q, kind, evidence, compute):
    key = review._digest([review_policy.POLICY, kind, evidence])
    previous = review._get(q, kind, key)
    if previous:
        return previous
    result = dict(id=key, policy=review_policy.POLICY, recorded_at=now().isoformat(),
                  authorized_cents=0, publication_authorized=False, **compute())
    review._save(q, kind, key, result)
    return result


def price_risk(price, verdict):
    estimate = verdict["estimates"]
    if not price or not price.get("minor"):
        return "missing_price"
    if price["currency"] != "EUR":
        return "manual_fx"
    amount = price["minor"]
    deduction = verdict["audit"]["economics"]["calibration"]["deduction_bps"] or 0
    cost = max(estimate["unit_cost_cents"], (amount * deduction + 9999)//10000)
    if amount * 80 // 100 <= cost or 5*(amount-cost) <= estimate["exposure_cents"]:
        return "margin"
    ceiling = verdict["audit"]["sources"]["euro_ceiling"]
    if amount > 2 * estimate["price_cents"] or (ceiling is not None and amount > ceiling):
        return "price_outlier"


def campaign(q, row, *, guard=False):
    from . import campaigns

    task = row["task"]
    verdict = review._latest(q, task)
    if not verdict or verdict["domain"] != "studio":
        raise Refused("Campaña sin dictamen de producto")
    current = review.current_approval(q, task)
    result = campaigns._result(q, row)
    item = review._record(q, task)
    expected = research.show(BoundMemory(q), verdict["research_id"])
    key = sha256(canonical([verdict["id"], row["channel"], row["strategy"]]).encode()).hexdigest()[:16]

    def evaluate():
        blocks = set()
        warnings = []
        if not current or row["verdict"] != verdict["id"]:
            blocks.add("stale_verdict")
        if (row["id"] != key or row["research_id"] != expected["report_id"]
                or row["sha256"] != item["candidate_sha256"] or any(
                    row[k] != item[k] for k in ("product", "product_id", "version"))):
            blocks.add("identity")
        if row.get("cost_cents") != 0 or row.get("goal") != organic.PILOT["goal"]:
            blocks.add("scope")
        content = organic.content(item, expected, row["channel"], row["strategy"])
        if any(row.get(k) != v for k, v in content.items()):
            blocks.add("copy_changed")
        if review_audit.PROMISE.search(row["copy"] + " " + canonical(row["seo"])):
            blocks.add("misleading")
        if row["channel"] not in expected["hypotheses"]["channels"].casefold():
            warnings.append("confirm_channel_fit")
        if row["listing"]:
            issue = price_risk(row["listing"]["price"], verdict) if current else "stale_verdict"
            if issue == "manual_fx":
                warnings.append(issue)
            elif issue:
                blocks.add(issue)
            if row.get("utm") != organic.tracking(key, row["channel"], row["listing"]["destination"]):
                blocks.add("tracking")
        if result["action"] in {"pause", "retire", "reconcile"}:
            blocks.add(result["action"])
        if row["state"] == "closed":
            blocks.add("closed")
        return dict(campaign=row["id"], task=task, version=row["version"], verdict=verdict["id"],
                    state=row["state"], blocks=sorted(blocks), warnings=warnings,
                    matched_retained=result["matched_retained"], action=result["action"],
                    advice=result["advice"], metrics=row["metrics"], booked=False)

    snapshot = _snapshot(q, "review_campaign", [row, verdict["id"], current, result], evaluate)
    if guard and snapshot["blocks"]:
        raise Refused("Review bloquea la campaña · " + ", ".join(snapshot["blocks"]))
    return snapshot


def departments(db, q):
    """Cumulative operating measures. Review decisions are not evidence of revenue."""
    queue = tasks.report(db)
    cash = finance.report(db)
    outcomes = Counter(r["outcome"] for r in finance._events(q, "company_decision"))
    latest = {}
    for verdict in finance._events(q, "review_report"):
        if verdict["revision"] > latest.get(verdict["task"], {}).get("revision", 0):
            latest[verdict["task"]] = verdict
    activity = {}
    for team in ("director", *tasks.DEPARTMENTS):
        counters = queue["departments"].get(team)
        cashflow = cash["departments"].get(team)
        active = [r for r in queue["active"] if r["department"] == team]
        activity[team] = dict(tasks=counters, decisions=dict(outcomes) if team == "director" else None,
                              interrupted=sum(t["interrupted"] for t in active),
                              failed=sum(t["state"] == "failed" for t in active),
                              blocked=sum(bool(t["waiting_for"]) for t in active),
                              attribution={k: cashflow[k] for k in ("payouts", "profit_cents", "expenses_cents")}
                              if cashflow else None)
    decisions = dict(Counter(r["decision"] for r in latest.values()))
    evidence = dict(mode=db.mode, activity=activity, last_decisions=decisions, budget=cash["budget"],
                    outstanding=len(cash["pending_sales"]),
                    stale_policy=sum(r["policy"] != review_policy.POLICY for r in latest.values()))

    def assess():
        flags = {}
        for team, row in activity.items():
            items = [k for k in ("failed", "interrupted", "blocked") if row[k]]
            bucket = row["attribution"]
            if bucket and bucket["profit_cents"] < 0:
                items.append("negative_balance")
            if team == "finance" and (evidence["outstanding"] or cash["budget"]["claimed_cents"]):
                items.append("reconcile")
            if team == "review" and evidence["stale_policy"]:
                items.append("refresh_policy")
            if team == "director" and (outcomes["paused"] or outcomes["retry"]):
                items.append("inspect_history")
            if items:
                flags[team] = items
        return dict(**evidence, flags=flags)

    return _snapshot(q, "review_departments", evidence, assess)


def run(memory, args):
    with memory.transaction() as q:
        memory.require_running(q)
        db = BoundMemory(q)
        db.mode = memory.mode
        if args == ["departments"]:
            return departments(db, q)
        from . import campaigns
        row = campaigns._records(q).get(args[1])
        if not row:
            raise Refused("Campaña desconocida")
        return campaign(q, row)


def guard_store(q, payload):
    """Only enforce version checks on identified Studio listings. Never prevent refunds or hiding."""
    operation = payload.get("operation")
    if operation == "refund" or payload.get("published") is False:
        return
    target = payload.get("target") or payload.get("product_id")
    if review_audit.PROMISE.search(payload.get("title", "")+" "+payload.get("description", "")):
        raise Refused("Review bloquea promesas comerciales injustificadas")
    known = [r["sha256"] for r in finance._events(q, "shop_dashboard")
             if r.get("kind") == "file" and r["product"] == target]
    digest = payload.get("sha256") or (known[-1] if known else None)
    if not digest:
        return
    versions = {v["candidate_sha256"]: v for v in finance._events(q, "studio_version")}
    linked = next((versions[h] for h in reversed(known) if h in versions), None)
    match = versions.get(digest)
    if linked and (not match or match["product_id"] != linked["product_id"]):
        raise Refused("Ficha vinculada a otro candidato de Studio")
    dossier = payload.get("dossier_id") or (match and match["dossier_id"])
    review.check_handoff(q, dict(sha256=digest, dossier_id=dossier))
    if not match:
        return
    if operation in {"draft", "discount", "price"}:
        if operation == "draft":
            price = dict(currency=payload["currency"], minor=payload["amount"])
        elif operation == "price":
            price = dict(currency=payload["before"]["currency"], minor=payload["amount"])
        else:
            base = payload["baseline"]["price"]
            price = dict(currency=base["currency"], minor=base["minor"]*(100-payload["percent"])//100)
        verdict = review._latest(q, match["review_id"])
        if price_risk(price, verdict) not in {None, "manual_fx"}:
            raise Refused("Precio o descuento fuera del margen revisado")
