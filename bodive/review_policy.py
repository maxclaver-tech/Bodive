"""Versioned rubric and non-compensable independent gates. No publishing or execution authority."""
from .memory import Refused
from . import review_audit

POLICY = 2
MAX_CORRECTIONS = 2
WEIGHTS = dict(demand=25, quality=20, profit=20, differentiation=15, marketing=10, ux=10)
BANDS = ((90, "priority"), (80, "approved"), (65, "improve"), (50, "research"), (0, "rejected"))
DOMAIN = {"studio": set(), "trading": {"supplier_identity", "transfer", "liquidity", "fees"},
          "gaming": {"platform", "distribution"}}
ISSUES = {"critical", "misleading", "risk", "denied", "defect"}
ATTESTATIONS = {"sources", "security", "license", "rights", "economics", "demand", "fit", "claims", "risk_clear",
                "advantage", "channel", "ux"}
ACTIONS = {
    "sources": "Contrastar autoría y ofertas vigentes con referencias independientes.",
    "redundant": "Dos alternativas cubren la ventaja. Justificar una necesidad desatendida.",
    "security": "Documentar la prueba de seguridad y privacidad de la versión.",
    "usability": "Acreditar que el usuario completa el ejercicio sin ayuda.",
    "support": "Revisar incidencia privada y documentar el resultado con su referencia.",
    "rights": "Acreditar titularidad o licencia y alcance comercial.",
    "critical": "Corregir el defecto crítico y repetir las pruebas.",
    "misleading": "Retirar o justificar las afirmaciones engañosas.",
    "risk": "Resolver los riesgos relevantes y documentar controles.",
    "demand": "Contrastar necesidad e intención de pago en fuentes independientes.",
    "profit": "Justificar precio, costes, comisiones y volumen de equilibrio.",
    "fit": "Contrastar el uso real con los requisitos de Research.",
    "claims": "Verificar la exactitud de las afirmaciones del producto.",
    "defect": "Corregir la incidencia documentada.",
    "postmarket": "Investigar pérdidas, devoluciones o falta de conversión.",
}


def classify(points, blocks):
    if set(points) != set(WEIGHTS) or any(type(v) is not int or not 0 <= v <= WEIGHTS[k]
                                          for k, v in points.items()):
        raise Refused("Puntuación inválida")
    score = sum(points.values())
    band = next(name for floor, name in BANDS if score >= floor)
    return dict(points=points, score=score, band=band, decision="blocked" if blocks and score >= 50 else band,
                approved=not blocks and score >= 80, blocks=sorted(blocks))


def evaluate(domain, report, technical, notes, outcomes, version):
    facts = {n["kind"] for n in notes if n["applicable"]}
    d = report["demand"]
    h = report["hypotheses"]
    e = report["estimates"]
    sources = report["reported_sources"]
    active = [s for s in sources if s["current"]]
    offers = [s for s in active if s["kind"] == "offer"]
    gaps = report["underserved_hypothesis"]
    missing = DOMAIN[domain] - facts
    audit = review_audit.evaluate(domain, report, technical, notes, outcomes)
    blocks = set(audit["blocks"])
    margin, scenario = e["margin_cents"], e["scenarios_cents"]["5"]
    if "gaming" in technical:
        blocks.update(technical["gaming"]["blocks"])
        missing.update(set(technical["gaming"]["checks"]) - facts)
    if "trading" in technical and report["model"] == "resale":
        trade = technical["trading"]
        blocks.update(trade["blocks"])
        margin = trade.get("finance", {}).get("net_cents", 0)
        scenario = trade.get("stress_minus_20_cents", 0)
    if ("rights" not in facts or "denied" in facts or any(s["kind"] == "denied" for s in sources)
            or report["supplier_screen"] in {"restricted", "missing_identity_or_rights"}):
        blocks.add("rights")
    if technical["defects"] or "critical" in facts:
        blocks.add("critical")
    if "misleading" in facts or audit["unsupported_promises"]:
        blocks.add("misleading")
    elif "claims" not in facts:
        blocks.add("claims")
    if ("risk" in facts or missing or "risk_clear" not in facts
            or any(s["kind"] == "risk" for s in sources)):
        blocks.add("risk")
    if "fit" not in facts:
        blocks.add("fit")
    if "support" in facts:
        blocks.add("support")
    if "defect" in facts:
        blocks.add("defect")
    if not (d["recurring"] and d["sites"] >= 2 and d["intent_reported"] and "demand" in facts):
        blocks.add("demand")
    if margin <= 0 or "economics" not in facts:
        blocks.add("profit")
    if any(row["alert"] for row in outcomes):
        blocks.add("postmarket")

    points = dict(
        demand=5 * sum((d["recurring"], d["sites"] >= 2, d["intent_reported"],
                        "demand" in facts, d["distinct_links"] >= 3)),
        quality=10 * int(not technical["defects"] and not missing and "critical" not in facts)
                + 5 * int("fit" in facts) + 5 * int("claims" in facts and not facts & ISSUES),
        profit=5 * int(margin > 0) + 5 * int(scenario > 0)
               + 10 * int("economics" in facts and "postmarket" not in blocks),
        differentiation=5 * sum((any(s["coverage"] != "unknown" for s in offers), gaps,
                                 "advantage" in facts)),
        marketing=5 * (int(bool(offers and h["channels"])) + int("channel" in facts)),
        ux=5 * int(technical["instructions"]) + 5 * int("ux" in facts))
    result = classify(points, blocks)
    actions = [ACTIONS[b] for b in sorted(blocks)]
    if not gaps:
        actions.append("Comparar la ventaja propuesta con alternativas que cubran el mismo uso.")
    if "ux" not in facts and "usability" not in blocks:
        actions.append("Observar una prueba de uso sin asistencia.")
    repair = domain == "studio" and (bool(blocks & {"critical", "misleading", "defect"})
                                     or (result["decision"] == "improve" and "support" not in blocks))
    if repair and version > MAX_CORRECTIONS:
        actions.append("Límite de correcciones alcanzado. Elevar al propietario.")
    return {**result, "audit": audit, "missing_domain_checks": sorted(missing), "actions": actions,
            "request_correction": repair and version <= MAX_CORRECTIONS,
            "escalate": repair and version > MAX_CORRECTIONS,
            "comparison": {"offers": offers, "proposed": h["differentiator"], "possible_gap": gaps},
            "demand": d, "estimates": e, "outcomes": outcomes, "publication_authorized": False}
