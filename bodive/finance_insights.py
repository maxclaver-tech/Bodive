"""Deterministic cash analytics. No network, bank balance assumptions or investment execution."""
import json
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from . import optimization, settlements, store_sync
from .memory import Refused


def bps(numerator, denominator):
    if denominator <= 0:
        return None
    return int((Decimal(numerator*10000)/denominator).to_integral_value(rounding=ROUND_HALF_UP))


def forecast(price, units, fee_bps, fixed, unit):
    """Three volume hypotheses with the operator's original price, costs and fee rate."""
    if not price or not 0 <= units <= 1_000_000:
        raise Refused("Precio positivo y volumen central entre 0 y 1000000")
    result = optimization.scenarios([price], units, fee_bps, fixed, unit)
    row = result["rows"][0]
    fee = price-unit-row["unit_margin_cents"]
    cases = {}
    for label, count in (("adverse", units//2), ("central", units), ("optimistic", (3*units+1)//2)):
        gross, fees, costs = price*count, fee*count, fixed+unit*count
        profit = gross-fees-costs
        cases[label] = dict(units=count, gross_cents=gross, fees_cents=fees, costs_cents=costs,
                            hypothetical_profit_cents=profit, roi_bps=bps(profit, costs),
                            margin_bps=bps(profit, gross))
    return dict(result, basis="forecast", units=units, scenarios=cases, booked=False, authorized=False,
                break_even_units=row["break_even_units"], fixed_cents=fixed, unit_cost_cents=unit,
                fee_bps=fee_bps, fee_per_sale_cents=fee)


def mapping(q, paid):
    """Only explicit campaign matches can credit an acquisition channel."""
    lines = {}
    campaigns = {}
    matches = {}
    for entry in q("select name,detail from events where name in "
                   "('research_brief','gaming_check','marketing_campaign','marketing_match') order by created_at,id"):
        row = json.loads(entry["detail"])
        if entry["name"] == "research_brief":
            lines.setdefault(row["dossier_id"], row["brief"]["model"])
        elif entry["name"] == "gaming_check":
            lines[row["dossier_id"]] = "gaming"
        elif entry["name"] == "marketing_campaign":
            campaigns[row["id"]] = row
        else:
            if row["sale"] in matches:
                raise Refused("Doble atribución de canal")
            matches[row["sale"]] = row["campaign"]
    channels = {}
    sales = {r["sale"]: r for r in paid.values()}
    for key, campaign in matches.items():
        item = campaigns.get(campaign)
        if (not item or key not in item["matches"] or key not in sales
                or sales[key]["review_id"] != item["task"]
                or sales[key]["platform_product"] != settlements._token(item["listing"]["product"])):
            raise Refused("Atribución sin campaña y liquidación coincidentes")
        channels[key] = item["channel"]
    return lines, channels


class Flow:
    """Dated EUR payments. Refunds belong to their own posting month."""
    def __init__(self):
        self.months = defaultdict(lambda: dict(inflows_cents=0, refunds_cents=0, expenses_cents=0))

    def post(self, date, kind, amount):
        if amount:
            self.months[date[:7]][kind+"_cents"] += amount

    def close(self, company):
        running = 0
        result = []
        for month, totals in sorted(self.months.items()):
            delta = totals["inflows_cents"]-totals["refunds_cents"]-totals["expenses_cents"]
            result.append(dict(month_utc=month, **totals, change_cents=delta, cumulative_cents=running+delta))
            running += delta
        if running != company["profit_cents"]:
            raise Refused("El flujo de caja no coincide con el libro")
        return result


def platform(q):
    state = store_sync.read(q, "store_sales_sync")
    data = None
    if state.get("through") or state.get("continuation"):
        data = store_sync.reconcile(q, store_sync.previous(q), state.get("state") == "complete")
    counts = data["finance"] if data else {}
    problems = {k: v for k, v in counts.items() if k in
                ("mismatch", "review", "missing_on_platform", "review_refund", "unmatched")}
    return dict(status=state.get("state", "unknown"), through=state.get("through"),
                snapshot=data, discrepancies=problems, booked=False)


def warnings(data):
    flags = list(data["budget"]["alerts"])
    if data["pending_sales"]:
        flags.append("pending_not_cash")
    if data["excluded_legacy_income_cents"]:
        flags.append("legacy_unverified")
    if data["platform"]["discrepancies"]:
        flags.append("platform_reconciliation")
    for group in ("products", "channels", "lines"):
        for key, row in data[group].items():
            if key in {"shared", "unattributed", "unclassified"}:
                continue
            if row["payouts"] and row["profit_cents"] < 0:
                flags.append(f"{group}.{key}.negative_cash")
            if row["expenses_cents"] and not row["payouts"]:
                flags.append(f"{group}.{key}.cost_without_payout")
            if row["payouts"] and 5*row["refund_count"] >= row["payouts"]:
                flags.append(f"{group}.{key}.refund_rate")
    return sorted(flags)
