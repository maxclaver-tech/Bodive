"""Supervised visibility management for existing Gumroad products."""

import json

from .memory import Refused, STORE_VISIBILITY
from .store import Store


class StoreAgent:
    def __init__(self, memory, http):
        if memory.mode != "live":
            raise Refused("Gumroad requiere modo live")
        self.memory = memory
        self.store = Store(http)

    def propose(self, product_id, published):
        self.memory.store_query_slot()
        product = self.store.product(product_id)
        if product["published"] == published:
            raise Refused("El producto ya está en el estado solicitado")
        return self.memory.propose("publish", {
            "purpose": STORE_VISIBILITY,
            "product_id": product["id"],
            "product_name": product["name"],
            "before": product["published"],
            "published": published,
        }, 0)

    def execute(self, identifier):
        row = self.memory.get(identifier)
        scope = json.loads(row["payload"])
        if (row["kind"] != "publish" or scope.get("purpose") != STORE_VISIBILITY
                or row["status"] != "approved"):
            raise Refused("Se requiere una autorización vigente para cambiar la visibilidad")
        self.memory.store_query_slot()
        product = self.store.product(scope["product_id"])
        if product["published"] != scope["before"] or product["name"] != scope["product_name"]:
            raise Refused("El producto cambió desde la revisión. Solicita una nueva aprobación")
        self.memory.claim(identifier, {"publish"}, store_visibility=True)
        self.memory.check_claim(identifier, {"publish"})
        try:
            self.store.set_visibility(scope["product_id"], scope["published"])
        except Refused:
            # The provider may have applied a request whose response was lost.
            pass
        return self.verify(identifier)

    def verify(self, identifier):
        row = self.memory.get(identifier)
        scope = json.loads(row["payload"])
        if (row["kind"] != "publish" or scope.get("purpose") != STORE_VISIBILITY
                or row["status"] != "claimed"):
            raise Refused("No hay un cambio de Gumroad pendiente de verificar")
        try:
            self.memory.store_query_slot()
            actual = self.store.product(scope["product_id"])["published"]
        except Refused:
            actual = None
        if actual != scope["published"]:
            raise Refused(f"Gumroad no confirma el cambio. Revisa el panel o usa /storeverify {identifier}")
        state = "publicado" if actual else "no publicado"
        self.memory.finish(identifier, 0, "https://api.gumroad.com/v2/products/" + scope["product_id"])
        return f"Gumroad confirmó que {scope['product_name']} está {state}."
