"""Supervised handoffs and read-back for Gumroad dashboard operations."""
from datetime import timedelta
import json
import re

from .memory import Refused, STORE_DASHBOARD, now
from .store import PRODUCT_ID, Store, product_price, sale_state

PRODUCTS = "https://gumroad.com/products"
SALES = "https://gumroad.com/customers"


def summary(scope):
    kind = scope["operation"]
    if kind == "draft":
        return (f"Preparar borrador sin publicar · {scope['target']} v{scope['version']} · "
                f"{scope['amount']} unidades menores {scope['currency']}\n"
                f"{scope['title']}\n{scope['description']}\nCandidato · {scope['sha256']}")
    if kind == "update":
        return (f"Actualizar solo título y descripción de {scope['name']} ({scope['target']})"
                f"\n{scope['title']}\n{scope['description']}")
    if kind == "discount":
        return (f"Descuento de un uso · {scope['percent']}% en {scope['name']} ({scope['target']}) "
                f"· código {scope['code']} · caduca {scope['end']} 00:00 UTC. No difundir.")
    if kind == "price":
        current = scope["before"]
        return (f"Cambiar precio de {scope['name']} ({scope['target']}): "
                f"{current['minor']} → {scope['amount']} unidades menores ({current['currency']}).")
    if kind == "file":
        return (f"Añadir {scope['filename']} a {scope['name']} ({scope['target']}). "
                f"SHA-256: {scope['sha256']}.")
    amount = scope["before"]
    return (f"Reembolso completo de la venta {scope['target']}: "
            f"{amount['minor']} unidades menores ({amount['currency']}).")


class StoreTasks:
    def __init__(self, memory, http):
        if memory.mode != "live":
            raise Refused("Gumroad requiere modo live")
        self.memory = memory
        self.client = Store(http)

    def sale(self, identifier):
        self.memory.store_query_slot()
        sale = self.client.sale(identifier)
        state = sale_state(sale)
        return state == "refunded", product_price(sale), state not in ("refunded", "sale")

    def product(self, identifier):
        self.memory.store_query_slot()
        return self.client.product(identifier, include_price=True, detailed=True)

    def prepare(self, instruction):
        from .shop import day
        parts = [v.strip() for v in instruction.split("|")]
        args = parts[0].split()
        if len(args) < 2 or not re.fullmatch(PRODUCT_ID, args[1]):
            raise Refused("Consulta /shop help")
        operation, target, *extra = args
        if operation in ("draft", "update") and len(parts) == 3:
            _, title, description = parts
            if (not 1 <= len(title) <= 120 or not 1 <= len(description) <= 900
                    or not (title + description).isprintable()):
                raise Refused("Comprueba el título y la descripción")
            copy = dict(title=title, description=description)
            if operation == "update" and not extra:
                return self.propose(operation, target, copy)
            if (operation == "draft" and len(extra) == 3 and extra[1] in ("USD", "EUR")
                    and re.fullmatch("[1-9][0-9]{0,7}", extra[2])):
                from . import studio
                record = studio.lookup(self.memory, target, extra[0])
                return self.memory.propose("publish", dict(
                    purpose=STORE_DASHBOARD, operation="draft", target=target, **copy,
                    version=record["version"], amount=int(extra[2]), currency=extra[1],
                    dossier_id=record["dossier_id"], sha256=record["candidate_sha256"]), 0)
        if (operation == "discount" and len(parts) == 1 and len(extra) == 3
                and re.fullmatch("[1-9][0-9]?", extra[0])
                and re.fullmatch("[A-Za-z0-9_-]{3,30}", extra[1])
                and now().date() < day(extra[2]) <= now().date() + timedelta(days=30)):
            return self.propose(operation, target, dict(percent=int(extra[0]), code=extra[1], end=extra[2]))
        raise Refused("Consulta /shop help")

    def propose(self, operation, target, details):
        if not re.fullmatch(PRODUCT_ID, target):
            raise Refused("ID de Gumroad inválido")
        scope = {"purpose": STORE_DASHBOARD, "operation": operation, "target": target}
        if operation == "refund":
            refunded, price, blocked = self.sale(target)
            if refunded or blocked or not price or not price["minor"]:
                raise Refused("No es apta para reembolso. Investiga con /shop checkrefund VENTA")
            scope["before"] = price
        else:
            product = self.product(target)
            scope["name"] = product["name"]
            scope["baseline"] = product
            if operation == "price":
                amount = int(details[0])
                if not product["price"] or not 1 <= amount <= 100_000_000 or amount == product["price"]["minor"]:
                    raise Refused("Precio nuevo inválido o igual al precio actual")
                scope.update(before=product["price"], amount=amount)
            elif operation in ("update", "discount"):
                if operation == "discount" and (not product["price"] or not product["price"]["minor"]):
                    raise Refused("No hay precio base confirmado")
                scope.update(details)
            elif operation == "file":
                scope.update(sha256=details[0], filename=details[1])
            else:
                raise Refused("Operación de Gumroad desconocida")
        return self.memory.propose("publish", scope, 0)

    def handoff(self, identifier):
        row = self.memory.get(identifier)
        scope = json.loads(row["payload"])
        if row["kind"] != "publish" or scope.get("purpose") != STORE_DASHBOARD or row["status"] != "approved":
            raise Refused("Se requiere una autorización vigente para esta operación")
        kind = scope["operation"]
        if kind == "refund":
            refunded, price, blocked = self.sale(scope["target"])
            if refunded or blocked or price != scope["before"]:
                raise Refused("La venta cambió desde la aprobación")
        elif kind != "draft":
            product = self.product(scope["target"])
            if kind == "discount" and scope["end"] <= now().date().isoformat():
                raise Refused("Descuento caducado")
            if "baseline" in scope and any(product[k] != scope["baseline"][k]
                                           for k in ("name", "published", "price", "files", "copy_hash")):
                raise Refused("La ficha cambió desde la aprobación")
            if product["name"] != scope["name"] or (kind == "price" and product["price"] != scope["before"]):
                raise Refused("El producto cambió desde la aprobación")
        self.memory.claim(identifier, {"publish"}, store_dashboard=True)
        self.memory.check_claim(identifier, {"publish"})
        url = SALES if kind == "refund" else PRODUCTS
        if kind in ("draft", "update", "discount"):
            identifier += " " + row["digest"]
        return f"Operación aprobada para el panel de Gumroad.\n{summary(scope)}\n{url}\nConfirmar después: /storecheck {identifier}"

    def verify(self, identifier, digest=None):
        row = self.memory.get(identifier)
        scope = json.loads(row["payload"])
        if row["kind"] != "publish" or scope.get("purpose") != STORE_DASHBOARD or row["status"] != "claimed":
            raise Refused("No hay una operación de panel pendiente de confirmar")
        kind = scope["operation"]
        if kind in ("draft", "update", "discount"):
            if digest != row["digest"]:
                raise Refused("Contrasta el panel y confirma con la huella exacta de la autorización")
            url, result = PRODUCTS, "Comprobación declarada por el operador en el panel."
        elif kind == "file":
            if digest != scope["sha256"]:
                raise Refused(f"Tras comprobar el archivo en Gumroad: /storecheck {identifier} {scope['sha256']}")
            url, result = PRODUCTS, "Carga confirmada por el operador mediante la huella aprobada."
        elif kind == "refund":
            refunded, price, blocked = self.sale(scope["target"])
            if blocked or not refunded or price != scope["before"]:
                raise Refused("Gumroad todavía no muestra el reembolso")
            url, result = SALES, "Gumroad confirma el reembolso."
        else:
            actual = self.product(scope["target"])["price"]
            if actual != {"minor": scope["amount"], "currency": scope["before"]["currency"]}:
                raise Refused("Gumroad todavía no muestra el precio aprobado")
            url, result = PRODUCTS, "Gumroad confirma el precio aprobado."
        proof = "api-verified" if kind in ("refund", "price") else "operator-attested"
        self.memory.finish(identifier, 0, url + "#" + proof, dashboard_checked=True)
        return result
