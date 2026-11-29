"""Supervised handoffs and read-back for Gumroad dashboard operations."""
import json
import re

from .memory import Refused, STORE_DASHBOARD
from .store import PRODUCT_ID, Store, product_price

PRODUCTS = "https://gumroad.com/products"
SALES = "https://gumroad.com/customers"


def summary(scope):
    kind = scope["operation"]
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
        raw = self.client.http.request(
            "Gumroad", f"https://api.gumroad.com/v2/sales/{identifier}",
            headers={"Authorization": "Bearer " + self.client.token},
        )
        sale = raw.get("sale")
        if (raw.get("success") is not True or not isinstance(sale, dict)
                or sale.get("id") != identifier or type(sale.get("refunded")) is not bool):
            raise Refused("Gumroad no confirmó el estado de la venta")
        return sale["refunded"], product_price(sale), any(
            sale.get(flag) is True for flag in ("test", "is_test", "disputed", "chargebacked")
        )

    def product(self, identifier):
        self.memory.store_query_slot()
        return self.client.product(identifier, include_price=True)

    def propose(self, operation, target, details):
        if not re.fullmatch(PRODUCT_ID, target):
            raise Refused("ID de Gumroad inválido")
        scope = {"purpose": STORE_DASHBOARD, "operation": operation, "target": target}
        if operation == "refund":
            refunded, price, blocked = self.sale(target)
            if refunded or blocked or not price or not price["minor"]:
                raise Refused("La venta no es apta para esta solicitud de reembolso")
            scope["before"] = price
        else:
            product = self.product(target)
            scope["name"] = product["name"]
            if operation == "price":
                amount = int(details[0])
                if not product["price"] or not 1 <= amount <= 100_000_000 or amount == product["price"]["minor"]:
                    raise Refused("Precio nuevo inválido o igual al precio actual")
                scope.update(before=product["price"], amount=amount)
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
        else:
            product = self.product(scope["target"])
            if product["name"] != scope["name"] or (kind == "price" and product["price"] != scope["before"]):
                raise Refused("El producto cambió desde la aprobación")
        self.memory.claim(identifier, {"publish"}, store_dashboard=True)
        self.memory.check_claim(identifier, {"publish"})
        url = SALES if kind == "refund" else PRODUCTS
        return f"Operación aprobada para el panel de Gumroad.\n{summary(scope)}\n{url}\nConfirmar después: /storecheck {identifier}"

    def verify(self, identifier, digest=None):
        row = self.memory.get(identifier)
        scope = json.loads(row["payload"])
        if row["kind"] != "publish" or scope.get("purpose") != STORE_DASHBOARD or row["status"] != "claimed":
            raise Refused("No hay una operación de panel pendiente de confirmar")
        kind = scope["operation"]
        if kind == "file":
            if digest != scope["sha256"]:
                raise Refused(f"Tras comprobar el archivo en Gumroad: /storecheck {identifier} {scope['sha256']}")
            url, result = PRODUCTS, "Carga confirmada por el operador mediante la huella aprobada."
        elif kind == "refund":
            refunded, _, _ = self.sale(scope["target"])
            if not refunded:
                raise Refused("Gumroad todavía no muestra el reembolso")
            url, result = SALES, "Gumroad confirma el reembolso."
        else:
            actual = self.product(scope["target"])["price"]
            if actual != {"minor": scope["amount"], "currency": scope["before"]["currency"]}:
                raise Refused("Gumroad todavía no muestra el precio aprobado")
            url, result = PRODUCTS, "Gumroad confirma el precio aprobado."
        self.memory.finish(identifier, 0, url + "#" + ("operator-attested" if kind == "file" else "api-verified"))
        return result
