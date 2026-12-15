"""One platform sale, one evidenced EUR payout line. Never move money."""
import json
import re
from hashlib import sha256

from .memory import BoundMemory, Refused, canonical, now
from .store import PRODUCT_ID, Store, product_price, sale_state
from . import tasks


def _token(value):
    if not isinstance(value, str) or not re.fullmatch(PRODUCT_ID, value):
        raise Refused("Identificador de plataforma incorrecto")
    return sha256(value.encode()).hexdigest()


def reference(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", value):
        raise Refused("Usa una referencia de justificante sin datos personales")
    return value


def operator(memory, actor):
    if not ((memory.mode == "live" and re.fullmatch(r"telegram:[1-9][0-9]{0,15}", actor))
            or (memory.mode == "simulation" and actor == "simulation")):
        raise Refused("Se requiere el propietario en el supervisor privado")


def _read(query, name, key):
    row = query("select detail from events where name=? and id=?", name, name+"-"+key).fetchone()
    return json.loads(row["detail"]) if row else None


def _write(query, name, key, data):
    if name == "finance_proof" and query(
            "select 1 from ledger where kind='expense' and reference in (?,?,?)",
            key, "hosting:"+key, "claude:"+key).fetchone():
        raise Refused("El justificante ya identifica un gasto")
    if not query("insert into events values (?, ?, ?, ?) on conflict (id) do nothing",
                 name+"-"+key, now().isoformat(), name, canonical(data)).rowcount:
        raise Refused("Referencia ya conciliada")


def _platform(memory, sale, http, refunded=False):
    """Network access is outside the budget lock. Store only opaque digests."""
    memory.check_running()
    client = Store(http)
    memory.store_query_slot()
    item = client.sale(sale)
    price = product_price(item)
    if (not price or not 1 <= price["minor"] <= 100_000_000
            or sale_state(item) != ("refunded" if refunded else "sale")):
        raise Refused("Venta incierta, de prueba, disputada o con devolución incompatible")
    return dict(currency=price["currency"], amount_minor=price["minor"],
                platform_product=_token(item.get("product_id")))


def observe(memory, dossier, version, department, product, sale, *, actor, http=None, sample=None):
    operator(memory, actor)
    key = _token(sale)
    if department not in tasks.DEPARTMENTS:
        raise Refused("Departamento desconocido")
    product_key = _token(product)
    if memory.mode == "live":
        if sample is not None:
            raise Refused("Simulación prohibida en producción")
        evidence = _platform(memory, sale, http)
    else:
        if (not sample or not re.fullmatch("[A-Z]{3}", sample[0])
                or type(sample[1]) is not int or not 1 <= sample[1] <= 100_000_000):
            raise Refused("Se requiere un ejemplo simulado")
        evidence = dict(currency=sample[0], amount_minor=sample[1], platform_product=product_key)
    if evidence["platform_product"] != product_key:
        raise Refused("La venta pertenece a otro producto")
    with memory.transaction() as query:
        memory.require_running(query)
        db = BoundMemory(query)
        db.load(dossier)
        versions = [v for v in (json.loads(row["detail"]) for row in query(
            "select detail from events where name='studio_version'")) if v["dossier_id"] == dossier]
        match = next((v for v in versions if str(v["version"]) == version), None)
        if not match and (version != "-" or versions):
            raise Refused("Indica la versión exacta de Studio o - para un dosier sin catálogo")
        data = dict(evidence, sale=key, dossier_id=dossier, department=department, actor=actor,
                    review_id=match["review_id"] if match else None, platform="gumroad")
        mapping = _read(query, "finance_product", product_key)
        if mapping and mapping["dossier_id"] != dossier:
            raise Refused("El producto ya está vinculado a otro dosier")
        if not mapping:
            _write(query, "finance_product", product_key, dict(dossier_id=dossier))
        prior = _read(query, "finance_pending", key)
        if prior and prior != data:
            raise Refused("Conflicto de venta")
        if _read(query, "finance_settled", key) or _read(query, "finance_void", key):
            raise Refused("Venta ya resuelta")
        if not prior:
            _write(query, "finance_pending", key, data)
        return dict(data, status="pending", booked=False, mode=memory.mode)


def _verify(memory, key, sale, http, refunded):
    with memory.transaction() as query:
        memory.require_running(query)
        row = _read(query, "finance_pending", key)
        if not row or _read(query, "finance_void", key):
            raise Refused("Venta no registrada o anulada")
    if memory.mode == "live":
        facts = _platform(memory, sale, http, refunded)
        if any(row[k] != v for k, v in facts.items()):
            raise Refused("La plataforma ya no coincide con el registro")


def settle(memory, sale, gross, fees, other, net, statement, receipt, *, actor, http=None,
           original=None):
    operator(memory, actor)
    key = _token(sale)
    if (any(type(v) is not int or not 0 <= v <= 100_000_000 for v in (gross, fees, other, net))
            or not gross or gross != net + fees + other or reference(statement) == reference(receipt)):
        raise Refused("El desglose EUR debe cuadrar con el cobro y los dos justificantes")
    _verify(memory, key, sale, http, False)
    with memory.transaction() as query:
        memory.require_running(query)
        row = _read(query, "finance_pending", key)
        if _read(query, "finance_void", key) or _read(query, "finance_settled", key):
            raise Refused("Venta ya resuelta")
        if row["currency"] == "EUR":
            if row["amount_minor"] != gross or original is not None:
                raise Refused("El bruto EUR no coincide con la plataforma")
        elif original != (row["currency"], row["amount_minor"]):
            raise Refused("Comprueba la moneda y el importe original de la línea liquidada")
        for proof in (statement, receipt):
            _write(query, "finance_proof", proof, {"sale": key})
        # Both entries are under the same lock, including the legacy receipt view.
        db = BoundMemory(query)
        db._post_receipt(query, row["dossier_id"], gross, fees + other, receipt, actor)
        data = dict(row, gross=gross, fees=fees, other=other, net=net, statement=statement,
                    reference="sale:"+receipt, confirmed_by=actor, mode=memory.mode)
        _write(query, "finance_settled", key, data)
        return dict(data, status="settled", booked=True)


def refund(memory, sale, cents, proof, *, actor, http=None):
    """Record an already executed refund. Zero cancels an unpaid sale."""
    operator(memory, actor)
    key = _token(sale)
    reference(proof)
    if type(cents) is not int or not 0 <= cents <= 100_000_000:
        raise Refused("Importe de devolución inválido")
    _verify(memory, key, sale, http, True)
    with memory.transaction() as query:
        memory.require_running(query)
        if _read(query, "finance_void", key) or _read(query, "finance_refund", key):
            raise Refused("Devolución ya registrada")
        paid = _read(query, "finance_settled", key)
        if (not paid and cents) or (paid and not 0 < cents <= paid["gross"]):
            raise Refused("Importe incompatible con el cobro")
        _write(query, "finance_proof", proof, {"sale": key})
        data = dict(sale=key, cents=cents, actor=actor, proof=proof, mode=memory.mode,
                    dossier_id=_read(query, "finance_pending", key)["dossier_id"])
        _write(query, "finance_refund" if paid else "finance_void", key, data)
        return dict(data, status="refunded" if paid else "void", moved_money=False)


def reconcile(q, mode):
    """Match immutable observations, settlement proof and receipt before using ledger entries."""
    events = ("finance_pending", "finance_settled", "finance_void", "finance_refund",
              "finance_proof", "product_receipt")
    marks = ",".join("?" for _ in events)
    records = {name: {} for name in events}
    dates = {}
    for row in q(f"select id,created_at,name,detail from events where name in ({marks}) order by created_at,id",
                 *events):
        name = row["name"]
        data = json.loads(row["detail"])
        key = data["reference"] if name == "product_receipt" else row["id"].removeprefix(name+"-")
        if (key in records[name]
                or (name in {"finance_settled", "finance_refund", "finance_void"} and data.get("mode") != mode)
                or (name not in ("product_receipt", "finance_proof") and data.get("sale") != key)):
            raise Refused("Finance detectó una referencia duplicada, incompatible o de otro modo")
        records[name][key] = data
        dates[name, key] = row["created_at"]
    pending, settled, voids, refunds, proofs, receipts = (records[k] for k in events)
    if (settled.keys() & voids.keys() or not (settled.keys() | voids.keys()) <= pending.keys()
            or not refunds.keys() <= settled.keys()):
        raise Refused("Venta pendiente ausente, anulada o con devolución huérfana")
    paid = {}
    for sale, row in settled.items():
        ref = row["reference"]
        bank = ref.removeprefix("sale:")
        receipt = receipts.get(ref, {})
        if (not ref.startswith("sale:") or ref in paid or row["statement"] == bank
                or any(row.get(k) != v for k, v in pending[sale].items())
                or any(proofs.get(k, {}).get("sale") != sale for k in (row["statement"], bank))
                or any(receipt.get(k) != row[k] for k in ("dossier_id", "gross", "net"))
                or any(type(row[k]) is not int or row[k] < 0 for k in ("net", "gross", "fees", "other"))
                or not row["gross"] or row["gross"] != row["net"]+row["fees"]+row["other"]
                or receipt.get("deductions") != row["fees"]+row["other"]
                or (row["currency"] == "EUR" and row["amount_minor"] != row["gross"])):
            raise Refused("Liquidación, venta y justificantes no coinciden")
        paid[ref] = row
    for sale, row in {**refunds, **voids}.items():
        upper = settled[sale]["gross"] if sale in refunds else 0
        if (proofs.get(row["proof"], {}).get("sale") != sale
                or row["dossier_id"] != pending[sale]["dossier_id"]
                or type(row["cents"]) is not int
                or not int(sale in refunds) <= row["cents"] <= upper):
            raise Refused("Devolución o anulación sin respaldo")
    return (paid, {sale: row["cents"] for sale, row in refunds.items()},
            [v for k, v in pending.items() if k not in settled and k not in voids], dates)
