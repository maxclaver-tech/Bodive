"""Gumroad store adapter. Never sends buyer data to Telegram or memory."""
import os
import re
from collections import Counter
from datetime import timedelta
from urllib.parse import urlencode
from .memory import Refused, now

PRODUCT_ID = r"[A-Za-z0-9_=-]{1,120}"


def product_price(item):
    currency = item.get("currency")
    amount = item.get("price")
    if (isinstance(currency, str) and re.fullmatch("[A-Za-z]{3}", currency)
            and type(amount) is int and amount >= 0):
        return {"minor": amount, "currency": currency.upper()}
    return None

class Store:
    def __init__(self,http):
        self.http=http
        self.token=os.environ.get("GUMROAD_ACCESS_TOKEN","").strip()
        if not self.token or any(c.isspace() for c in self.token):
            raise Refused("Falta GUMROAD_ACCESS_TOKEN válido en Render")

    def get(self, endpoint, params=None):
        if endpoint not in {"products","sales"}:
            raise Refused("Operación de tienda no permitida")
        url="https://api.gumroad.com/v2/"+endpoint
        if params:
            url+="?"+urlencode(params)
        data=self.http.request("Gumroad",url,headers={"Authorization":"Bearer "+self.token})
        if data.get("success") is not True or not isinstance(data.get(endpoint),list):
            raise Refused("Gumroad no confirmó la consulta; revisa permisos del token")
        return data

    def sale(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch(PRODUCT_ID, identifier):
            raise Refused("ID de venta inválido")
        raw = self.http.request(
            "Gumroad", f"https://api.gumroad.com/v2/sales/{identifier}",
            headers={"Authorization": "Bearer " + self.token},
        )
        item = raw.get("sale")
        if raw.get("success") is not True or not isinstance(item, dict) or item.get("id") != identifier:
            raise Refused("Gumroad no confirmó la venta")
        return item

    def products(self, *, include_price=False):
        data=self.get("products")
        rows=[]
        for item in data["products"][:20]:
            if not isinstance(item,dict):
                continue
            name=item.get("name")
            identifier=item.get("id")
            if not isinstance(name,str) or not isinstance(identifier,str) or not re.fullmatch(r"[A-Za-z0-9_=-]{1,120}",identifier):
                continue
            row = {"name":" ".join(name.split())[:180],"id":identifier,
                   "published":item.get("published") if type(item.get("published")) is bool else None}
            if include_price:
                row["price"] = product_price(item)
            rows.append(row)
        return {"rows":rows,"returned":len(data["products"]),
                "limited":len(rows)!=len(data["products"]) or
                bool(data.get("next_page_url") or data.get("next_page_key"))}

    def product(self, identifier, *, include_price=False):
        if not isinstance(identifier, str) or not re.fullmatch(PRODUCT_ID, identifier):
            raise Refused("ID de producto de Gumroad inválido")
        data = self.http.request(
            "Gumroad", f"https://api.gumroad.com/v2/products/{identifier}",
            headers={"Authorization": "Bearer " + self.token},
        )
        product = data.get("product")
        if (data.get("success") is not True or not isinstance(product, dict)
                or product.get("id") != identifier or type(product.get("published")) is not bool
                or not isinstance(product.get("name"), str)):
            raise Refused("Gumroad no confirmó el estado del producto")
        row = {"id": identifier, "name": " ".join(product["name"].split())[:180],
               "published": product["published"]}
        if include_price:
            row["price"] = product_price(product)
        return row

    def set_visibility(self, identifier, published):
        if (not isinstance(identifier, str) or not re.fullmatch(PRODUCT_ID, identifier)
                or type(published) is not bool):
            raise Refused("Cambio de visibilidad inválido")
        action = "enable" if published else "disable"
        data = self.http.request(
            "Gumroad", f"https://api.gumroad.com/v2/products/{identifier}/{action}",
            headers={"Authorization": "Bearer " + self.token}, method="PUT",
        )
        if data.get("success") is not True:
            raise Refused("Gumroad no confirmó el cambio solicitado")

    def sales(self):
        after=(now()-timedelta(days=30)).date().isoformat()
        data=self.get("sales",{"after":after})
        counts=Counter()
        amounts=Counter()
        seen=set()
        skipped=0
        # A first-page observation, not a financial ledger or payout report.
        for item in data["sales"][:100]:
            if not isinstance(item,dict):
                skipped+=1
                continue
            identifier=item.get("id")
            if not isinstance(identifier,str) or not identifier or identifier in seen:
                skipped+=1
                continue
            seen.add(identifier)
            if item.get("test") is True or item.get("is_test") is True:
                counts["test"]+=1
            elif item.get("refunded") is True or item.get("disputed") is True or item.get("chargebacked") is True:
                counts["refund_or_dispute"]+=1
            else:
                counts["other"]+=1
                currency=item.get("currency")
                price=item.get("price")
                if isinstance(currency,str) and re.fullmatch(r"[A-Z]{3}",currency.upper()) and type(price) is int and 0<=price<=100000000:
                    amounts[currency.upper()]+=price
        return {"after":after,"returned":len(data["sales"]),"counts":dict(counts),
                "price_minor_units":dict(amounts),"skipped":skipped,
                "limited":len(data["sales"])>100 or bool(data.get("next_page_url") or data.get("next_page_key"))}


    def reconciliation(self):
        from .reconciliation import preview
        from hashlib import sha256
        after = (now()-timedelta(days=30)).date().isoformat()
        data = self.get("sales", {"after": after})
        events = []
        omitted = 0
        for item in data["sales"][:100]:
            if not isinstance(item, dict):
                omitted += 1
                continue
            identifier, currency, price = item.get("id"), item.get("currency"), item.get("price")
            if (not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_=-]{1,120}", identifier)
                    or not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency.upper())
                    or type(price) is not int or not 0 <= price <= 100000000
                    or any(item.get(flag) is not False for flag in ("refunded", "disputed", "chargebacked"))
                    or not (item.get("test") is False or item.get("is_test") is False)
                    or item.get("test") is True or item.get("is_test") is True):
                omitted += 1
                continue
            key = sha256(identifier.encode()).hexdigest()
            events.append(dict(id=key, sale_id=key, currency=currency.upper(), kind="sale",
                               amount_minor=price, evidence="gumroad:sales:"+key))
        result = preview(events)
        # Gross observations only: absent deductions are unknown, not zero.
        for amounts in result["currencies"].values():
            amounts.update(fee=None, refund=None, net=None)
        result.update(after=after, omitted=omitted, returned=len(data["sales"]),
                      limited=len(data["sales"])>100 or bool(data.get("next_page_url") or data.get("next_page_key")),
                      deductions_complete=False)
        return result
