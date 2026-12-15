"""Private UTC summaries. Source totals are never posted back to Finance."""
from collections import Counter
from datetime import timedelta
import json

from . import finance, review
from .memory import Refused, now

PERIODS = ("day", "week", "month")


def bounds(day, period):
    """Last completed half-open calendar interval."""
    if period == "day":
        return day-timedelta(days=1), day
    if period == "week":
        end = day-timedelta(days=day.weekday())
        return end-timedelta(days=7), end
    if period == "month":
        end = day.replace(day=1)
        return (end-timedelta(days=1)).replace(day=1), end
    raise Refused("Usa day, week o month")


def pending(q):
    return [dict(row) for row in q(
        "select id,kind,max_cents,expires_at from approvals where status='pending' and blocked=0 "
        "and expires_at>? order by expires_at,id", now().isoformat())]


def recent(q, department=None, limit=8):
    result = []
    for row in q("select detail from events where name='company_decision' order by created_at desc,id desc"):
        item = json.loads(row["detail"])
        if not department or department == "director" or department in item["departments"]:
            result.append(item)
            if len(result) == limit:
                break
    return result


def period_report(q, mode, period, day):
    start, end = (d.isoformat() for d in bounds(day, period))
    key = period+"-"+start
    prior = review._get(q, "company_report", key)
    if prior:
        return prior, False
    totals = finance._amounts()
    actions, teams = Counter(), Counter()
    for entry in q("select name,detail from events where created_at>=? and created_at<? and name in "
                   "('company_decision','finance_settled','finance_refund')", start, end):
        row = json.loads(entry["detail"])
        if entry["name"] == "company_decision":
            actions[row["outcome"]] += 1
            teams.update(row["departments"])
        elif entry["name"] == "finance_refund":
            totals["refunds_cents"] += row["cents"]
        else:
            ledger = q("select cents from ledger where kind='income' and reference=?", row["reference"]).fetchone()
            if not ledger or ledger["cents"] != row["net"]:
                raise Refused("Falta conciliación de Finance")
            totals["payouts"] += 1
            totals["gross_cents"] += row["gross"]
            totals["fees_cents"] += row["fees"]
            totals["other_deductions_cents"] += row["other"]
    totals["expenses_cents"] = q("select coalesce(sum(cents),0) as n from ledger where kind='expense' "
                                  "and created_at>=? and created_at<?", start, end).fetchone()["n"]
    finance._close(totals)
    cash = {k: totals[k] for k in ("payouts", "gross_cents", "fees_cents", "other_deductions_cents",
                                   "net_receipts_cents", "refunds_cents", "expenses_cents", "profit_cents")}
    exchanges = {row["name"]: row["n"] for row in q(
        "select name,count(*) as n from events where created_at>=? and created_at<? and name in "
        "('team_request','team_reply','team_case','team_seen') group by name", start, end)}
    report = dict(id=key, mode=mode, start_utc=start, end_exclusive_utc=end, exchanges=exchanges,
                  cash_cents=cash, decisions=dict(actions), participation=dict(teams))
    review._save(q, "company_report", key, report)
    return report, True


def enabled(q):
    last = q("select detail from events where name='company_alerts' order by created_at desc,id desc limit 1").fetchone()
    return bool(last and json.loads(last["detail"])["enabled"])


def notice(q, reports, decisions, budget):
    """Reserve a single private delivery before I/O, including on uncertain delivery."""
    if not enabled(q):
        return None
    lines = []
    alerts = budget.get("alerts", [])
    previous = q("select detail from events where name='finance_notice' order by created_at desc,id desc limit 1").fetchone()
    if alerts != (json.loads(previous["detail"])["alerts"] if previous else []):
        key = review._digest([alerts, previous["detail"] if previous else None, now().isoformat()])
        review._save(q, "finance_notice", key, dict(alerts=alerts))
        if alerts:
            lines.append("Finance · " + ", ".join(alerts) + " · /finance limits")
    for report in reports:
        cash = report["cash_cents"]
        if report["decisions"] or report.get("exchanges") or any(cash.values()):
            lines.append(f"{report['id']} · {cash['payouts']} liquidaciones · "
                         f"neto {cash['profit_cents']/100:.2f} EUR · {sum(report['decisions'].values())} decisiones")
    for item in pending(q):
        if not review._get(q, "company_notified", item["id"]):
            lines.append(f"{item['kind']} · máximo {item['max_cents']/100:.2f} EUR · /notify {item['id']}")
            review._save(q, "company_notified", item["id"], {"reserved": True})
    for item in decisions:
        if item["outcome"] in {"owner", "paused"}:
            lines.append(item["result"])
    if not lines:
        return None
    return (f"BODIVE · Director · margen presupuestario {budget['available_cents']/100:.2f} EUR\n"
            + "\n".join(lines[:8]) + "\n/company pending · /company cases · /company memory")
