"""Private digital resale analysis. All monetary values are virtual EUR cents."""
from collections import defaultdict
from datetime import date
import re
from urllib.parse import urlsplit

from . import finance
from .memory import Refused, now

CHECKED = "2026-12-15"
GUIDES = {
    "domain": ("Verificar titularidad, marcas, bloqueo de transferencia, renovación y tarifa por extensión.",
               "https://sedo.com/es/que-ofrece-sedo/price-list-for-services/"),
    "license": ("Validar edición, factura, cesión del fabricante y baja del anterior titular. Excluir Adobe educativo.",
                "https://helpx.adobe.com/x-productkb/policy-pricing/transfer-product-license.html"),
    "software": ("Verificar versión de GPL, distribución de fuentes, avisos y derechos de cada dependencia.",
                 "https://www.gnu.org/licenses/gpl-3.0.html"),
    "white_label": ("Contrastar contrato, territorio, soporte y depósito inicial. Sin anticipos.",
                    "https://inprod.resellerclub.com/domain-reseller/faq"),
    "graphics": ("Excluir redistribución independiente de archivos de Envato Elements.",
                 "https://help.elements.envato.com/hc/en-us/articles/360000621803-Prohibited-Usage-of-Envato-Items"),
    "education": ("Contrastar CC BY 4.0 por pieza, atribución, modificaciones y materiales de terceros.",
                  "https://creativecommons.org/licenses/by/4.0/"),
    "resale": ("Exigir permiso de reventa del titular y del canal. Excluir Gumroad como canal de reventa.",
               "https://gumroad.com/help/article/155-things-you-cant-sell-on-gumroad"),
}


def guide(category):
    if category not in GUIDES:
        raise Refused("Consulta /trading categories")
    check, source = GUIDES[category]
    age = (now().date()-date.fromisoformat(CHECKED)).days
    return dict(category=category, check=check, source=source, checked=CHECKED,
                refresh=not 0 <= age <= 30, verified_supplier=False, authorized_cents=0)


def benchmark():
    """Reference costs only. No specific asset, demand, title, offer or purchase."""
    rows = []
    for price in (2000, 3000):
        for renewal in (0, 1429):
            rows.append(finance.trade_estimate(price, 849, renewal, 1500, 0, 0))
    return dict(**guide("domain"), registration="https://www.ovhcloud.com/es-es/domains/tld/com/",
                scenario="COM · Hacer oferta · antes de impuestos y costes adicionales",
                hypothetical_prices=True, demand=None, rows=rows, blocked=True, simulated=True, booked=False)


def host(row):
    return urlsplit(row["url"]).hostname.removeprefix("www.")


def related(a, b):
    return a == b or a.endswith("."+b) or b.endswith("."+a)


def screen(report, provider, terms, offer, scope):
    rows = report["reported_sources"]
    seller = host(provider)
    vendors = {host(r) for r in rows if r["kind"] in {"supplier", "offer"}}
    independent = [r for r in rows if r["current"] and r["kind"] in {"need", "intent"}
                   and not any(related(host(r), v) for v in vendors)]
    flags = []
    description = " ".join((report["product"], report["hypotheses"]["channels"], scope)).casefold()
    if re.search(r"gum[\s.-]*road", description) or any(
            related(seller, h) for h in ("gumroad.com", "elements.envato.com")):
        flags.append("restricted_channel")
    if re.search(r"\badobe\b", description) and re.search(r"\b(educational|educativa|educativo)\b", description):
        flags.append("education_restriction")
    if len({r["url"] for r in (provider, terms, offer)}) < 3:
        flags.append("ambiguous_provenance")
    if re.search(r"\b(cracked|keygen|robado|stolen|pirated|cuenta de steam|steam account)\b", description):
        flags.append("unsafe_origin")
    return independent, flags


def break_even(exposure, schedule):
    # Both fee constraints must be covered, including round-up on the percentage.
    keep = 10000-schedule["bps"]
    if not keep:
        return None
    target = max(exposure+schedule["minimum"], ((exposure+schedule["flat"])*10000+keep-1)//keep)
    return target if target <= 1_000_000 else None


def horizon(cohort):
    # Constant 30-day turnover, hypothetical repeated independent windows.
    sold, listed = cohort["sold"], cohort["listed"]
    return (30*listed+sold-1)//sold if sold else None


def analysis(row):
    f, schedule, cohort = row["finance"], row["schedule"], row["liquidity"]
    exposure = f["exposure_cents"]
    days = horizon(cohort)
    markets = []
    for peer in sorted(row["comparables"], key=lambda p: p["price_cents"]):
        price = peer["price_cents"]
        if price > 1_000_000:
            continue
        model = finance.trade_estimate(price, f["acquisition_cents"], f["overhead_cents"], **schedule)
        markets.append(dict(market=host(peer), observed=peer["observed"], asking_cents=price,
                            spread_cents=price-f["acquisition_cents"], hypothetical_net_cents=model["net_cents"]))
    return dict(markets=markets, basis="asking_prices_same_fee_assumption", executable_arbitrage=False,
                sites=len({host(r) for r in row["demand"]}), intent_sites=len({
                    host(r) for r in row["demand"] if r["kind"] == "intent"}),
                estimated_days=days, cohort=cohort, assumptions="constant_turnover_not_a_sale_forecast",
                break_even_cents=break_even(exposure, schedule), writeoff_cents=-exposure,
                net_cents=f["net_cents"], margin_bps=f["margin_bps"], stress_cents=row["stress_minus_20_cents"],
                roi_bps=f["net_cents"]*10000//exposure, simulated=True, booked=False, authorized_cents=0)


def performance(quotes, lots):
    groups = defaultdict(lambda: dict(entries=0, sold=0, losses=0, writeoffs=0, days=0,
                                      used_cents=0, net_cents=0, variance_cents=0))
    for lot in lots:
        row = quotes[lot["id"]]
        for dimension, key in (("supplier", host(row["supplier"])), ("category", row["category"])):
            g = groups[dimension, key]
            g["entries"] += 1
            g["used_cents"] += lot["exposure_cents"]
            if lot["status"] == "open":
                continue
            g["net_cents"] += lot["net_cents"]
            g["variance_cents"] += lot["variance_cents"]
            g["losses"] += lot["net_cents"] < 0
            if lot["status"] == "sold":
                g["sold"] += 1
                g["days"] += lot["simulated_days"]
            else:
                g["writeoffs"] += 1
    result = {"supplier": {}, "category": {}}
    for (dimension, key), g in groups.items():
        days = g.pop("days")
        g["mean_sale_days"] = days//g["sold"] if g["sold"] else None
        g["penalty"] = min(3, g["losses"] + int(g["variance_cents"] < 0))
        result[dimension][key] = g
    return result


def rank(row, history):
    supplier = history["supplier"].get(host(row["supplier"]), {})
    category = history["category"].get(row["category"], {})
    penalty = max(supplier.get("penalty", 0), category.get("penalty", 0))
    days = horizon(row["liquidity"])
    penalty += int(days is None or days > 180) + int(row["loss"] != "low")
    return dict(penalty=penalty, priority=max(0, row["priority"]-penalty),
                new_supplier=not supplier, new_category=not category, estimated_days=days)
