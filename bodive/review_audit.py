"""Independent, deterministic challenges to Research, Studio and Finance assumptions."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

from . import finance

# Conservative pilot policy. No runtime switches or parameters supplied by Director.
MIN_BPS = 1000
MIN_PAYOUTS = 10
PROMISE = re.compile(
    r"\b(?:guaranteed (?:income|profit|returns?|sales|earnings)|risk[- ]free|"
    r"(?:profit|sales|returns?) guaranteed|double your money|100\s*%\s*(?:safe|effective)|"
    r"(?:beneficios?|ventas|ingresos|rentabilidad) garantizad[oa]s?|sin riesgo|dinero seguro)\b", re.I)


def publisher(row):
    """Group subdomains conservatively. This is a proxy, not ownership verification."""
    host = urlsplit(row["url"]).hostname.lower().rstrip(".")
    parts = host.split(".")
    size = 3 if len(parts[-1]) == 2 and parts[-2] in {"co", "org", "com", "gov", "net", "ac"} else 2
    return ".".join(parts[-size:])


def sources(study):
    active = [s for s in study["reported_sources"] if s["current"]]
    vendors = {publisher(s) for s in active if s["kind"] in {"supplier", "rights", "offer"}}
    interest = [s for s in active if s["kind"] in {"need", "intent"}]
    buyers = [s for s in interest if publisher(s) not in vendors]
    hosts = sorted({publisher(s) for s in buyers})
    intent = any(s["kind"] == "intent" for s in buyers)
    offers = [s for s in active if s["kind"] == "offer"]
    prices = defaultdict(list)
    for offer in offers:
        prices[offer["currency"]].append(offer["price_cents"])
    covers = {publisher(s) for s in offers if s["coverage"] == "covers"}
    lacks = {publisher(s) for s in offers if s["coverage"] == "lacks"}
    providers = {publisher(s) for s in active if s["kind"] in {"supplier", "rights"}}
    peers = [s for s in offers if s["currency"] == "EUR" and publisher(s) not in providers]
    comparable = [s["price_cents"] for s in peers]
    price = study["estimates"]["price_cents"]
    # Repeated listings from one seller cannot establish a market range.
    independent_prices = len({publisher(s) for s in peers})
    high = independent_prices >= 2 and price > 2 * max(comparable)
    return dict(buyer_sites=hosts, independent_intent=intent,
                excluded_vendor_links=sorted({s["url"] for s in interest if publisher(s) in vendors}),
                stale=sorted({s["url"] for s in study["reported_sources"] if not s["current"]}),
                eligible=len(hosts) >= 2 and intent, prices={k: sorted(v) for k, v in prices.items()},
                price_outlier=high, euro_sites=independent_prices, covered_by=sorted(covers),
                euro_ceiling=2*max(comparable) if independent_prices >= 2 else None,
                gap_sites=sorted(lacks-covers), contradictory_sites=sorted(lacks & covers),
                no_gap=len(covers) >= 2 and not lacks-covers, verified_sales=False,
                limitation="Dominio aproximado. Contrastar autoría, vigencia y original en origen.")


def screen(study):
    """Stop obvious duplication and overclaims before consuming a Studio slot."""
    src = sources(study)
    return (src["no_gap"] or src["price_outlier"] or
            bool(PROMISE.search(study["product"]+" "+study["hypotheses"]["differentiator"])))


def calibration(q, task):
    """A downside floor only. Ignore simulated entries, uncollected amounts and operator cohorts."""
    paid = [r for r in finance._events(q, "finance_settled")
            if r["review_id"] == task and r.get("mode") == "live"]
    ids = {r["sale"] for r in paid}
    refunds = sum(r["cents"] for r in finance._events(q, "finance_refund")
                  if r["sale"] in ids and r.get("mode") == "live")
    gross = sum(r["gross"] for r in paid)
    deductions = gross - sum(r["net"] for r in paid) + refunds
    active = len(ids) == len(paid) and len(ids) >= MIN_PAYOUTS and gross > 0
    return dict(live_payouts=len(ids), threshold=MIN_PAYOUTS, applied=active,
                deduction_bps=(deductions * 10000 + gross - 1)//gross if active else None)


def economics(study, technical, outcomes):
    estimate = study["estimates"]
    price, unit, fixed = (estimate[k] for k in ("price_cents", "unit_cost_cents", "exposure_cents"))
    estimated = price - unit
    consistent = (estimate["currency"] == "EUR" and estimate["margin_cents"] == estimated
                  and fixed >= estimate["fixed_cents"]
                  and all(estimate["scenarios_cents"].get(str(n)) == n*estimated-fixed for n in (0, 5, 10, 25)))
    cash = next((r for r in outcomes if r.get("source") == "finance"), {})
    calibration = cash.get("calibration", dict(live_payouts=0, threshold=MIN_PAYOUTS,
                                                applied=False, deduction_bps=None))
    floor = (price * (calibration["deduction_bps"] or 0) + 9999)//10000
    adjusted = max(unit, floor)
    margin = price - adjusted
    adverse = price*80//100 - adjusted
    trade = technical.get("trading", {})
    if trade.get("finance") and study["model"] == "resale":
        f = trade["finance"]
        margin = price - f["acquisition_cents"] - f["overhead_cents"] - f["fee_cents"]
        consistent &= (margin == f["net_cents"] and price == f["sale_cents"] and
                       f["within_ceiling"] and f["simulated"] and not f["booked"])
        costs = (f["acquisition_cents"], f["overhead_cents"])
        adverse = finance.trade_estimate(max(1, price*80//100), *costs, **trade["schedule"])["net_cents"]
        consistent &= (finance.trade_estimate(price, *costs, **trade["schedule"]) == f
                       and adverse == trade["stress_minus_20_cents"])
        fixed = 0  # Quoted overhead is already in the single-unit calculation.
    return dict(currency="EUR", consistent=consistent, unit_margin_cents=margin,
                margin_bps=margin*10000//price, stress_unit_cents=adverse,
                five_unit_scenario_cents=None if trade else 5*margin-fixed,
                break_even=(fixed+margin-1)//margin if margin > 0 else None,
                insufficient=margin*10000 < MIN_BPS*price or adverse <= 0 or
                (not trade and 5*margin <= fixed), calibration=calibration, booked=False)


def evaluate(domain, study, technical, notes, outcomes):
    src = sources(study)
    money = economics(study, technical, outcomes)
    facts = {n["kind"] for n in notes if n["applicable"]}
    refs = defaultdict(set)
    for n in notes:
        if n["applicable"] and n["kind"] in {"rights", "license", "demand", "economics", "ux", "security", "sources"}:
            refs[n["reference"]].add(n["kind"])
    repeated = sorted(ref for ref, kinds in refs.items() if len(kinds) >= 4)
    h = study["hypotheses"]
    promises = [k for k, text in {"product": study["product"], "advantage": h["differentiator"]}.items()
                if PROMISE.search(text)]
    blocks = set()
    if not src["eligible"]:
        blocks.add("demand")
    if not money["consistent"] or money["insufficient"] or src["price_outlier"]:
        blocks.add("profit")
    if not src["prices"] or repeated or "sources" not in facts:
        blocks.add("sources")
    if src["no_gap"] and study["model"] == "digital":
        blocks.add("redundant")
    if promises:
        blocks.add("misleading")
    if "license" not in facts:
        blocks.add("rights")
    if domain == "studio":
        if "security" not in facts:
            blocks.add("security")
        if "ux" not in facts:
            blocks.add("usability")
    return dict(sources=src, economics=money, repeated_evidence=repeated, unsupported_promises=promises,
                control_status={k: k in facts for k in ("ux", "claims", "security", "rights", "license",
                                                       "sources", "economics", "advantage", "fit")},
                blocks=sorted(blocks), authority="review_only")
