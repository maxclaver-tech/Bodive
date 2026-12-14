"""Gaming-specific commercial screening. References only, never keys or credentials."""
from datetime import date
import re
import unicodedata

from . import research, review, settlements, tasks, trading
from .memory import BoundMemory, Refused, now

CATEGORIES = {"key": "license", "dev": "resource", "player": "resource", "art": "resource",
              "audio": "resource", "community": "tool", "asset": "resale"}
RULES = {
    "itch": ["https://itch.io/docs/legal/terms",
             "https://itch.io/docs/creators/quality-guidelines",
             "https://itch.io/docs/creators/payments"],
    "steam": ["https://store.steampowered.com/subscriber_agreement",
              "https://partner.steamgames.com/doc/features/keys"],
    "direct": [],
}
HELP = """Gaming · Solo propuestas internas. Nunca introduzcas claves o credenciales.
/gaming rules · /gaming rank
/gaming check DOSIER CATEGORÍA CANAL FECHA REGIÓN ORIGEN CONTRATO REF | alcance de los derechos
/gaming show DOSIER · /gaming revoke DOSIER REF | motivo
/director gaming DOSIER · /director next gaming · /gaming propose DOSIER TURNO
Para reventa usa /trading assess tras check. Consulta docs/gaming.md."""


def latest(q, dossier):
    return max(review._series(q, "gaming_check", dossier), key=lambda r: r["revision"], default=None)


def _age(day):
    try:
        return (now().date() - date.fromisoformat(day)).days
    except ValueError:
        raise Refused("Indica la fecha de comprobación AAAA-MM-DD") from None


def _save(q, dossier, previous, row):
    revision = previous["revision"]+1 if previous else 1
    key = review._digest(dossier)+"-"+str(revision)
    row = dict(row, id=key, revision=revision, dossier_id=dossier)
    review._save(q, "gaming_check", key, row)
    return row


def _description(report, scope):
    description = " ".join((report["product"], report["hypotheses"]["channels"], scope))
    normalized = unicodedata.normalize("NFKC", description).casefold()
    if re.search(r"\b(accounts?|cuentas?|logins?|credentials?|credenciales|robado[s]?|stolen|fraudulent[oa]s?)\b",
                 normalized):
        raise Refused("Cuentas, credenciales u origen ilícito excluidos")
    return normalized


def _screen(db, q, args, scope, actor):
    dossier, category, platform, day, territory, origin, contract, proof = args
    report = research._build(db, dossier, q)
    resale = report["model"] == "resale"
    if category not in CATEGORIES or platform not in RULES or not 0 <= _age(day) < 7:
        raise Refused("Se requieren categoría, canal y comprobación vigente de los últimos siete días")
    if not re.fullmatch("[A-Z]{2,8}", territory) or territory in {"UNKNOWN", "NONE", "UNSET"}:
        raise Refused("Especifica territorio en mayúsculas")
    scope = research._text(scope)
    normalized = _description(report, scope)
    if re.search(r"\b(xbox|playstation|nintendo|gog|epic games|roblox|minecraft)\b", normalized):
        raise Refused("Falta política específica para esta plataforma")
    if platform != "itch" and re.search(r"itch[.]io", normalized):
        raise Refused("Canal incompatible con las condiciones declaradas")
    if category == "key":
        if (not resale or platform != "steam" or origin != "publisher_retail"
                or re.search(r"\b(beta|playtest|override|promo|review|press|prensa|test|trial|devcomp)\b", normalized)):
            raise Refused("Solo distribución retail estándar documentada por el editor")
    elif platform == "steam" or re.search(r"\b(steam|keys?|claves?)\b", normalized):
        raise Refused("Las claves requieren el perfil de distribución específico")
    if resale:
        if platform == "itch" or (category != "key" and origin != "licensor"):
            raise Refused("Reventa excluida en este canal o sin cadena directa de derechos")
        contract = research._url(contract)
        if any(("."+trading._host(contract)).endswith("."+domain)
               for domain in ("itch.io", "steampowered.com")):
            raise Refused("Las reglas públicas no acreditan un contrato del titular")
        if not any(t["url"] == contract for candidate in trading.suppliers(report)["candidates"]
                   for t in candidate["terms"]):
            raise Refused("Research requiere identidad y condiciones vigentes del mismo proveedor")
    elif category == "asset" or platform != "itch" or origin != "original" or contract != "own":
        raise Refused("Solo recursos originales propios para Studio")
    if any(s["kind"] in {"denied", "risk"} for s in report["reported_sources"]):
        raise Refused("Riesgo o prohibición documentados")
    prior = latest(q, dossier)
    data = dict(category=category, platform=platform, checked=day, territory=territory,
                origin=origin, contract=contract, reference=review._reference(proof), scope=scope,
                rules=RULES[platform], actor=actor, revoked=False, simulated=True, authorized_cents=0)
    if prior and prior["revoked"]:
        raise Refused("Expediente revocado. Se requiere otro dosier")
    if prior and all(prior[k] == v for k, v in data.items()):
        return prior
    if prior and (day < prior["checked"] or category != prior["category"] or platform != prior["platform"]):
        raise Refused("No retrocedas la fecha ni reclasifiques el producto")
    row = _save(q, dossier, prior, data)
    if not resale:
        review.order(db, "gaming", dossier)
    return row


def valid(profile):
    return (not profile["revoked"] and 0 <= _age(profile["checked"]) < 7
            and profile["rules"] == RULES.get(profile["platform"]))


def quote_profile(q, report, item):
    profile = latest(q, report["dossier_id"])
    description = _description(report, item["scope"])
    if not profile:
        if re.search(r"\b(steam|playtest|game keys?|claves? de videojuegos?|itch[.]io)\b", description):
            raise Refused("Revisa las condiciones del canal con /gaming check")
        return None
    if (not valid(profile) or item["category"] != CATEGORIES[profile["category"]]
            or item["terms"]["url"] != profile["contract"] or item["rights"] != "explicit"
            or item["scope"] != profile["scope"]):
        raise Refused("La oferta debe coincidir con la licencia y el alcance vigentes de Gaming")
    return profile["id"]


def review_scope(q, report):
    dossier = report["dossier_id"]
    profile = latest(q, dossier)
    if not profile:
        return None
    checks = {"territory", "provenance"}
    blocks = set() if valid(profile) else {"rights"}
    trade = None
    if report["model"] == "resale":
        checks.update(review.policy.DOMAIN["trading"])
        checks.add("retail" if profile["category"] == "key" else "redistribution")
        trade = trading.review_scope(q, report)
        if not trade["quote"] or trading._get(q, trade["quote"]).get("gaming") != profile["id"]:
            blocks.add("rights")
    else:
        checks.update({"originality", "fees"})
    return dict(profile=profile, checks=sorted(checks), blocks=sorted(blocks), trading=trade)


def approved(q, report, *, proposal=True):
    dossier = report["dossier_id"]
    task = "audit-gaming-"+dossier
    context, scope = review.assessment_context(q, "gaming", report)
    verdict = review._latest(q, task)
    if (not scope or scope["blocks"] or not verdict or not verdict["approved"]
            or verdict.get("gaming") != scope
            or verdict["fingerprint"] != review._fingerprint(context, None, *review._inputs(q, task, context))):
        raise Refused("Falta dictamen vigente de Gaming en Review")
    if proposal and not review._get(q, "gaming_proposal", verdict["id"]):
        raise Refused("Falta la propuesta del turno de Gaming")
    return verdict


def order(memory, dossier):
    with memory.transaction() as q:
        memory.require_running(q)
        db = BoundMemory(q)
        report = research._build(db, dossier, q)
        verdict = approved(q, report, proposal=False)
        return tasks.add(db, "gaming-"+review._digest(verdict["id"]), "gaming",
                         "Preparar propuesta interna de "+report["product"], report["priority"],
                         "Simulación de Trading o especificación para Studio", [verdict["task"]],
                         binding=dict(role="gaming", dossier=dossier, verdict=verdict["id"]))


def _summary(q, report):
    scope = review_scope(q, report)
    if not scope:
        raise Refused("Primero documenta las condiciones con /gaming check")
    trade = scope["trading"]
    estimates = report["estimates"]
    offers = [s for s in report["reported_sources"] if s["current"] and s["kind"] == "offer"]
    prices = {}
    for offer in offers:
        prices.setdefault(offer["currency"], []).append(offer["price_cents"])
    comparison = {unit: sorted(values) for unit, values in prices.items()}
    return dict(dossier_id=report["dossier_id"], product=report["product"],
                audience=report["hypotheses"]["customer"], problem=report["hypotheses"]["problem"],
                advantage=report["hypotheses"]["differentiator"], demand=report["demand"],
                priority=report["priority"], confidence=report["confidence"], gaming=scope,
                offers=offers, risks=report["risks"],
                comparison_cents=comparison, economics=trade.get("finance") if trade else estimates,
                next_step="trading" if trade else "studio", simulated=True, authorized_cents=0,
                review_task="audit-gaming-"+report["dossier_id"], publication_authorized=False)


def command(memory, instruction, actor="simulation"):
    head, _, note = instruction.partition("|")
    args = head.split()
    if not args or args == ["help"]:
        return HELP
    settlements.operator(memory, actor)
    if args == ["rules"]:
        return dict(platforms=RULES, resale_categories=CATEGORIES, max_age_days=6)
    if args == ["rank"]:
        with memory.transaction() as q:
            rows = []
            for item in research.rank(BoundMemory(q)):
                profile = latest(q, item["dossier_id"])
                if profile and valid(profile):
                    rows.append(dict(item, category=profile["category"], platform=profile["platform"],
                                     authorized_cents=0))
            return rows
    if len(args) < 2 or not re.fullmatch("[0-9a-f]{32}", args[1]):
        raise Refused(HELP)
    action, dossier, *rest = args
    with memory.transaction() as q:
        db = BoundMemory(q)
        if action == "show" and not rest:
            report = research._build(db, dossier, q)
            summary = _summary(q, report)
            try:
                current = approved(q, report, proposal=False)
            except Refused:
                return dict(summary, approved=False, proposal=None)
            return dict(summary, approved=True, proposal=review._get(q, "gaming_proposal", current["id"]))
        db.require_running(q)
        if action == "check" and len(rest) == 7:
            return _screen(db, q, args[1:], note.strip(), actor)
        if action == "revoke" and len(rest) == 1:
            prior = latest(q, dossier)
            if not prior:
                raise Refused("Dosier Gaming desconocido")
            if prior["revoked"]:
                return prior
            return _save(q, dossier, prior, dict(prior, revoked=True, revoked_by=actor,
                         reason=research._text(note.strip()), revocation=review._reference(rest[0])))
        if action == "propose" and len(rest) == 1:
            return _proposal(db, q, dossier, rest[0])
    raise Refused(HELP)


def _proposal(db, q, dossier, turn):
    report = research._build(db, dossier, q)
    verdict = approved(q, report, proposal=False)
    key = verdict["id"]
    prior = review._get(q, "gaming_proposal", key)
    if prior:
        return prior
    job = "gaming-"+review._digest(key)
    proposal = dict(_summary(q, report), verdict=key, task=job, created=now().isoformat())
    review._save(q, "gaming_proposal", key, proposal)
    tasks.update(db, job, turn, "done", key)
    return proposal
