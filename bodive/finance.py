"""Finance uses the existing approvals, ledger and immutable evidence events."""
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal

from . import finance_insights as insights, finance_limits, optimization, settlements, tasks
from .memory import BUDGET_CENTS, BoundMemory, Refused, now

# Reserve at least the full documented context for eligible standard Messages models.
INPUT_BILLING_BOUND = 1_000_000
LEGACY_OUTPUT_LIMIT = 1_600
OUTPUT_BILLING_BOUND = 8_000
RATE_FLOORS = {
    "claude-haiku-4-5-20251001": (200, 1000),
    "claude-sonnet-4-6": (600, 3000),
}


def claude_commitment(model, input_cents_per_million, output_cents_per_million,
                      output_limit=OUTPUT_BILLING_BOUND):
    if type(output_limit) is not int or not 1 <= output_limit <= OUTPUT_BILLING_BOUND:
        raise Refused("Invalid Claude output limit")
    floor = RATE_FLOORS.get(model)
    if floor is None:
        raise Refused("Claude model is outside the supported standard Messages models")
    if input_cents_per_million < floor[0] or output_cents_per_million < floor[1]:
        raise Refused(f"Claude rates must be at least {floor[0]}/{floor[1]} EUR cents per million")
    numerator = (INPUT_BILLING_BOUND * input_cents_per_million
                 + output_limit * output_cents_per_million)
    return (numerator + 999_999) // 1_000_000


def _events(query, name):
    return [json.loads(row["detail"]) for row in query(
        "select detail from events where name=? order by created_at,id", name)]


def _amounts():
    return dict(gross_cents=0, fees_cents=0, other_deductions_cents=0, refunds_cents=0,
                expenses_cents=0, held_cents=0, manufacturing_cents=0, infrastructure_cents=0,
                inventory_cents=0, payouts=0, pending_minor={}, refund_count=0,
                ai_cents=0, ai_held_cents=0, infrastructure_held_cents=0)


def _close(bucket):
    net = bucket["gross_cents"] - bucket["fees_cents"] - bucket["other_deductions_cents"] - bucket["refunds_cents"]
    profit = net - bucket["expenses_cents"]
    gross = bucket["gross_cents"]
    bucket.update(net_receipts_cents=net, profit_cents=profit,
                  margin_bps=insights.bps(profit, gross), fee_bps=insights.bps(bucket["fees_cents"], gross),
                  roi_bps=insights.bps(profit, bucket["expenses_cents"]),
                  refund_bps=insights.bps(bucket["refund_count"], bucket["payouts"]))


def _position(approval, assignments):
    payload = json.loads(approval["payload"])
    dossier = payload.get("dossier_id") or "shared"
    dept = payload.get("department") or assignments.get(approval["id"])
    if not dept:
        dept = {"claude": "studio", "advertise": "marketing"}.get(approval["kind"], "shared")
    category = payload.get("category", "manufacturing" if approval["kind"] == "claude" else "other")
    return dossier, dept, category


def _inventory(query):
    used = Counter()
    for entry in _events(query, "finance_use"):
        used[entry["lot"]] += entry["units"]
    lots = {}
    for row in query("select a.id,a.payload,l.cents from approvals a join ledger l on l.approval_id=a.id "
                     "where a.kind='expense' and a.status='done' and l.kind='expense' and l.cents>0"):
        p = json.loads(row["payload"])
        if p.get("purpose") != "finance_cost" or p["category"] != "inventory":
            continue
        remaining = p["units"] - used[row["id"]]
        if not 0 <= remaining <= p["units"] or p["units"] <= 0:
            raise Refused("Unidades de inventario incompatibles con la compra")
        lots[row["id"]] = dict(dossier_id=p["dossier_id"], department=p["department"],
                               remaining=remaining, units=p["units"], channel=p.get("channel", "unattributed"),
                               value_cents=row["cents"] * remaining // p["units"])
    if used.keys() - lots.keys():
        raise Refused("Consumo sin lote conciliado")
    return lots


def use(memory, lot, units, proof, actor):
    """Recognize consumption from an existing paid lot, never a new purchase."""
    settlements.operator(memory, actor)
    settlements.reference(proof)
    with memory.transaction() as query:
        memory.require_running(query)
        before = _inventory(query).get(lot)
        if not before or type(units) is not int or not 1 <= units <= before["remaining"]:
            raise Refused("Existencias insuficientes o lote desconocido")
        settlements._write(query, "finance_use", proof, dict(lot=lot, units=units, actor=actor))
        return _inventory(query)[lot]


def propose_cost(memory, dossier, department, category, cents, units, description, actor, channel=None):
    if channel is not None:
        from .organic import CHANNELS
        if channel not in CHANNELS:
            raise Refused("Canal de adquisición desconocido")
    settlements.operator(memory, actor)
    if (department not in (*tasks.DEPARTMENTS, "director") or category not in {"manufacturing", "infrastructure", "ai",
            "inventory", "other"} or type(units) is not int or not 0 <= units <= 1_000_000
            or (category == "inventory") != (units > 0) or not description.strip()
            or len(description) > 400 or not description.isprintable()):
        raise Refused("Revisa departamento, categoría, unidades y concepto")
    if dossier == "-" and category in {"manufacturing", "inventory"}:
        raise Refused("Se requiere dosier para fabricación e inventario")
    if dossier != "-":
        memory.load(dossier)
    payload = dict(purpose="finance_cost", category=category, department=department, units=units,
                   dossier_id=None if dossier == "-" else dossier, instructions=description)
    if channel:
        payload["channel"] = channel
    row = memory.propose("expense", payload, cents)
    return dict(mode=memory.mode, authorized=False,
                **{k: row[k] for k in ("id", "status", "max_cents", "digest", "expires_at")})


def review_cash(query, task):
    """Only cleared sales for this exact version. Never add operator cohorts to cash."""
    receipts = [e for e in _events(query, "finance_settled") if e["review_id"] == task]
    if not receipts:
        return None
    ids = {e["sale"] for e in receipts}
    refunds = [e for e in _events(query, "finance_refund") if e["sale"] in ids]
    net = sum(e["net"] for e in receipts) - sum(e["cents"] for e in refunds)
    return dict(payouts=len(receipts), refunded=len(refunds), net_receipts_cents=net,
                alert=net <= 0 or len(refunds)*5 >= len(receipts))


def report(memory):
    """Read one consistent snapshot. Each axis is a partition of the same ledger."""
    with memory.transaction() as query:
        at = now().isoformat()
        stopped = bool(query("select stopped from control where id=1").fetchone()["stopped"])
        products = defaultdict(_amounts)
        departments = defaultdict(_amounts, {d: _amounts() for d in finance_limits.TEAMS})
        lines, channels = defaultdict(_amounts), defaultdict(_amounts)
        flow = insights.Flow()
        paid, refunds, pending_sales, dates = settlements.reconcile(query, memory.mode)
        business, attributed = insights.mapping(query, paid)
        company = _amounts()
        lots = _inventory(query)

        def buckets(dossier, department, channel="unattributed"):
            business_line = "shared" if dossier == "shared" else business.get(dossier, "unclassified")
            return company, products[dossier], departments[department], lines[business_line], channels[channel]

        assignments = {t["approval"]: t["department"] for t in tasks._tasks(query).values() if t["approval"]}
        pending = []
        for sale in pending_sales:
            pending.append({k: sale[k] for k in ("sale", "dossier_id", "department", "currency",
                                                  "amount_minor", "platform", "review_id")})
            for b in buckets(sale["dossier_id"], sale["department"]):
                totals = b["pending_minor"]
                totals[sale["currency"]] = totals.get(sale["currency"], 0) + sale["amount_minor"]

        approvals = {r["id"]: r for r in query("select id,kind,payload,status,max_cents,expires_at from approvals "
                                               "where status in ('approved','claimed','done')")}
        held = Counter()
        for row in approvals.values():
            if row["status"] == "claimed" or (row["status"] == "approved" and row["expires_at"] > at):
                if not row["max_cents"]:
                    continue
                dossier, dept, category = _position(row, assignments)
                held[row["status"]] += row["max_cents"]
                channel = json.loads(row["payload"]).get("channel", "unattributed")
                for b in buckets(dossier, dept, channel):
                    b["held_cents"] += row["max_cents"]
                    if row["kind"] == "claude" or category == "ai":
                        b["ai_held_cents"] += row["max_cents"]
                    if category == "infrastructure":
                        b["infrastructure_held_cents"] += row["max_cents"]
        historical = 0
        for line in query("select * from ledger"):
            if line["kind"] == "income":
                entry = paid.get(line["reference"])
                if not entry:
                    historical += line["cents"]
                    continue
                if line["cents"] != entry["net"]:
                    raise Refused("Discrepancia entre libro y liquidación")
                key = entry["sale"]
                flow.post(dates["finance_settled", key], "inflows", entry["net"])
                if key in refunds:
                    flow.post(dates["finance_refund", key], "refunds", refunds[key])
                for b in buckets(entry["dossier_id"], entry["department"], attributed.get(key, "unattributed")):
                    b["payouts"] += 1
                    b["refund_count"] += int(key in refunds)
                    b["gross_cents"] += entry["gross"]
                    b["fees_cents"] += entry["fees"]
                    b["other_deductions_cents"] += entry["other"]
                    b["refunds_cents"] += refunds.get(entry["sale"], 0)
            else:
                if not line["cents"]:
                    continue
                flow.post(line["created_at"], "expenses", line["cents"])
                channel, ai = "unattributed", False
                if line["approval_id"]:
                    approval = approvals.get(line["approval_id"])
                    if not approval or approval["status"] != "done" or line["cents"] > approval["max_cents"]:
                        raise Refused("Gasto sin autorización coincidente")
                    dossier, dept, category = _position(approval, assignments)
                    channel = json.loads(approval["payload"]).get("channel", "unattributed")
                    ai = approval["kind"] == "claude" or category == "ai"
                else:
                    dossier, dept, category = "shared", "shared", "infrastructure"
                for b in buckets(dossier, dept, channel):
                    b["expenses_cents"] += line["cents"]
                    if ai:
                        b["ai_cents"] += line["cents"]
                    if category in {"infrastructure", "manufacturing"}:
                        b[category+"_cents"] += line["cents"]

        for lot in lots.values():
            for b in buckets(lot["dossier_id"], lot["department"], lot.get("channel", "unattributed")):
                b["inventory_cents"] += lot["value_cents"]
        # Downloads have no finite stock. Never multiply list prices by hypothetical copies.
        catalog = {}
        for v in _events(query, "studio_version"):
            key = v["dossier_id"]
            if key not in catalog or v["version"] > catalog[key]["version"]:
                catalog[key] = {k: v[k] for k in ("product_id", "version", "review_id")}
                products.setdefault(key, _amounts())
        _close(company)
        for group in (products, departments, lines, channels):
            for b in group.values():
                _close(b)
            for metric in ("profit_cents", "expenses_cents", "held_cents", "gross_cents", "inventory_cents"):
                if sum(b[metric] for b in group.values()) != company[metric]:
                    raise Refused("Descuadre entre informe analítico y libro")
        settings = finance_limits.policy(query)
        reserved = memory.reserved(query, at)
        if (company["held_cents"] + company["expenses_cents"] + settings["protected_cents"] != reserved
                or len(paid) != company["payouts"]):
            raise Refused("Descuadre contable. Revisa el libro antes de actuar")
        budget = dict(limit_cents=BUDGET_CENTS, spent_cents=company["expenses_cents"],
                      approved_cents=held["approved"], claimed_cents=held["claimed"],
                      available_cents=BUDGET_CENTS-reserved)
        finance_limits.analyze(settings, budget, departments)
        surplus = company["profit_cents"] - company["held_cents"] - settings["protected_cents"]
        data = dict(mode=memory.mode, basis="cash", currency="EUR", as_of=at, stopped=stopped,
                    company=company, budget=budget, cash_flow=flow.close(company), bank_balance_cents=None,
                    free_surplus_cents=max(0, surplus), platform=insights.platform(query),
                    channels=dict(channels), lines=dict(lines), products=dict(products),
                    departments=dict(departments), inventory=lots, pending_sales=pending,
                    digital_catalog=catalog, excluded_legacy_income_cents=historical)
        data["platform"].update(matched_ledger_entries=company["payouts"], pending=len(pending),
                                refunds=company["refund_count"], excluded_legacy_income_cents=historical)
        data["alerts"] = insights.warnings(data)
        return data


def reinvest(memory, dossier):
    """A non-binding ceiling. Every expense still needs a separate authorization."""
    from . import review
    with memory.transaction() as query:
        db = BoundMemory(query)
        db.mode = memory.mode
        data = report(db)
        db.load(dossier)
        product = data["products"].get(dossier)
        catalog = data["digital_catalog"].get(dossier)
        reason = "Se requiere dictamen favorable vigente"
        ceiling = 0
        if catalog and product and review.current_approval(query, catalog["review_id"]):
            version = review_cash(query, catalog["review_id"]) or {}
            ceiling = max(0, min(version.get("net_receipts_cents", 0),
                                 data["departments"]["studio"]["headroom_cents"],
                                 data["free_surplus_cents"],
                                 product["profit_cents"] - product["held_cents"]))
            reason = "Límite orientativo sobre caja conciliada" if ceiling else "Sin excedente disponible"
        if data["budget"]["claimed_cents"]:
            ceiling, reason = 0, "Primero concilia los gastos tomados"
        if data["platform"]["discrepancies"]:
            ceiling, reason = 0, "Contrasta las discrepancias con la plataforma"
        if data["stopped"]:
            ceiling, reason = 0, "Parada activa"
        return dict(mode=memory.mode, status="proposal_only", dossier_id=dossier, ceiling_cents=ceiling,
                    reason=reason, authorized=False, committed=False)


HELP = """Finance · Importes de caja en céntimos EUR.
/finance report · pending · product DOSIER · department DEPTO · inventory · reinvest DOSIER
/finance limits · flow · alerts · reconcile · channel CANAL · line LÍNEA
/finance limit DEPTO CÉNTIMOS CONFIRMO · /finance reserve CÉNTIMOS CONFIRMO
/finance forecast PRECIO UNIDADES COMISIÓN_PB FIJO UNITARIO
/finance observe DOSIER VERSIÓN|- DEPTO PRODUCTO_GUMROAD VENTA
/finance settle VENTA BRUTO COMISIÓN OTROS NETO LÍNEA JUSTIFICANTE [DIVISA ORIGINAL] CONFIRMO
/finance refund VENTA DÉBITO JUSTIFICANTE CONFIRMO
/finance propose DOSIER|- DEPTO CATEGORÍA MÁXIMO UNIDADES [CANAL] | concepto
/finance cost AUTORIZACIÓN IMPORTE RECIBO CONFIRMO
/finance use LOTE UNIDADES REFERENCIA CONFIRMO
Solo registra hechos acreditados. No ejecuta pagos ni devoluciones."""


def _number(value):
    if not re.fullmatch(r"[0-9]{1,9}", value):
        raise Refused("Indica un entero no negativo")
    return int(value)


def command(memory, instruction, actor="simulation", http=None):
    raw, _, description = instruction.partition("|")
    args = raw.split()
    if not args or args == ["help"]:
        return HELP
    action, *a = args
    if action in {"limits", "flow", "alerts", "reconcile"} and not a:
        data = report(memory)
        section = {"limits": "budget", "flow": "cash_flow", "alerts": "alerts", "reconcile": "platform"}[action]
        return dict(mode=memory.mode, currency="EUR", basis="cash", **{section: data[section]})
    if action in {"report", "inventory", "pending", "product", "department", "channel", "line"}:
        data = report(memory)
        if action == "report" and not a:
            return data
        if action == "pending" and not a:
            return dict(mode=memory.mode, booked=False, sales=data["pending_sales"])
        if action == "inventory" and not a:
            return {k: data[k] for k in ("mode", "inventory", "digital_catalog")}
        if action in {"product", "department", "channel", "line"} and len(a) == 1:
            rows = data[action+"s"]
            if a[0] not in rows:
                if action != "product":
                    raise Refused("Departamento, canal o línea sin registro")
                memory.load(a[0])
                rows[a[0]] = _amounts()
                _close(rows[a[0]])
            return dict(mode=memory.mode, currency="EUR", key=a[0], **rows[a[0]])
    if action == "reinvest" and len(a) == 1:
        return reinvest(memory, a[0])
    if action == "forecast" and len(a) == 5:
        price, units, fee_bps, fixed, unit = map(_number, a)
        return dict(insights.forecast(price, units, fee_bps, fixed, unit), mode=memory.mode)
    settlements.operator(memory, actor)
    if action == "reserve" and len(a) == 2 and a[-1] == "CONFIRMO":
        return finance_limits.configure(memory, "reserve", _number(a[0]), actor)
    if action == "limit" and len(a) == 3 and a[-1] == "CONFIRMO" and a[0] in finance_limits.TEAMS:
        return finance_limits.configure(memory, a[0], _number(a[1]), actor)
    if action == "propose" and len(a) in (5, 6):
        return propose_cost(memory, *a[:3], _number(a[3]), _number(a[4]), description.strip(), actor,
                            a[5] if len(a) == 6 else None)
    if action == "observe" and len(a) == 5:
        return settlements.observe(memory, *a, actor=actor, http=http)
    if action == "sample" and len(a) == 7 and memory.mode == "simulation":
        return settlements.observe(memory, *a[:5], actor=actor, sample=(a[5], _number(a[6])))
    if a and a[-1] == "CONFIRMO":
        if action == "settle" and len(a) in (8, 10):
            original = (a[7], _number(a[8])) if len(a) == 10 else None
            return settlements.settle(memory, a[0], *map(_number, a[1:5]), *a[5:7],
                                      actor=actor, http=http, original=original)
        if action == "refund" and len(a) == 4:
            return settlements.refund(memory, a[0], _number(a[1]), a[2], actor=actor, http=http)
        if action == "use" and len(a) == 4:
            return use(memory, a[0], _number(a[1]), a[2], actor)
        if action == "cost" and len(a) == 4:
            memory.finish(a[0], _number(a[1]), settlements.reference(a[2]), actor=actor,
                          manual_cost=True)
            return dict(mode=memory.mode, approval=a[0], recorded_cents=int(a[1]))
    raise Refused("Usa /finance help")


def summary(data):
    b, cash = data["budget"], data["company"]
    mode = "SIMULACIÓN" if data["mode"] == "simulation" else "LIBRO REAL"
    lines = ["BODIVE Finance · " + mode]
    for label, amount in (("Bruto liquidado", cash["gross_cents"]),
                          ("Ingresos netos cobrados", cash["net_receipts_cents"]),
                          ("Otras deducciones", cash["other_deductions_cents"]),
                          ("Comisiones retenidas", cash["fees_cents"]),
                          ("Devoluciones", cash["refunds_cents"]),
                          ("Gastos pagados", b["spent_cents"]),
                          ("Resultado de caja", cash["profit_cents"]),
                          ("Reservas aprobadas", b["approved_cents"]),
                          ("Pendientes de conciliar", b["claimed_cents"]),
                          ("Reserva protegida", b["protected_cents"]),
                          ("Margen del presupuesto de 100 EUR", b["available_cents"]),
                          ("Excedente de caja tras reservas", data["free_surplus_cents"]),
                          ("Infraestructura pagada", cash["infrastructure_cents"]),
                          ("IA pagada", cash["ai_cents"]), ("IA reservada", cash["ai_held_cents"]),
                          ("Inventario al coste", cash["inventory_cents"]),
                          ("Ingresos históricos sin validar, excluidos", data["excluded_legacy_income_cents"])):
        lines.append(f"{label} · {Decimal(amount)/100:.2f} EUR")
    lines.append("Pendiente bruto en unidades menores · " + str(cash["pending_minor"] or "ninguno"))
    lines.append("Resultado por departamento en EUR")
    lines.extend(f"{d} · {Decimal(row['profit_cents'])/100:.2f}" for d, row in data["departments"].items())
    lines.append("Saldo bancario desconocido · importes de caja según justificantes")
    lines.append("Ventas Gumroad · " + data["platform"]["status"] + " · /finance reconcile")
    lines.append("Alertas · " + (", ".join(data["alerts"][:5]) or "ninguna"))
    for label, group in (("Canal", "channels"), ("Línea", "lines")):
        lines.extend(f"{label} {key} · {Decimal(row['profit_cents'])/100:.2f} EUR"
                     for key, row in data[group].items())
    lines.append("Consulta /finance product DOSIER y /finance department DEPTO")
    return "\n".join(lines)


def trade_estimate(price, acquisition, overhead, bps, flat, minimum):
    """Single-unit scenario in EUR cents. Does not read or mutate real balances."""
    if any(type(n) is not int or not 0 <= n <= 1_000_000
           for n in (price, acquisition, overhead, bps, flat, minimum)) or not price or not acquisition:
        raise Refused("Precio y adquisición deben ser positivos en céntimos EUR")
    scenario = optimization.scenarios([price], 1, bps, overhead, acquisition)["rows"][0]
    percentage = price - acquisition - scenario["unit_margin_cents"]
    commission = max(minimum, percentage + flat)
    exposure = acquisition + overhead
    net = price - exposure - commission
    return dict(currency="EUR", simulated=True, booked=False, authorized_cents=0,
                acquisition_cents=acquisition, overhead_cents=overhead, sale_cents=price,
                fee_cents=commission, exposure_cents=exposure, net_cents=net,
                margin_bps=net*10_000//price, within_ceiling=exposure <= BUDGET_CENTS)
