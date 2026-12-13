"""Gumroad store adapter. Never sends buyer data to Telegram or memory."""
from hashlib import sha256
import os
import re
from collections import Counter
from datetime import timedelta
from urllib.parse import urlencode
from .memory import Refused, canonical, now

PRODUCT_ID = r"[A-Za-z0-9_=-]{1,120}"


def product_price(item):
    currency = item.get("currency")
    amount = item.get("price")
    if (isinstance(currency, str) and re.fullmatch("[A-Za-z]{3}", currency)
            and type(amount) is int and amount >= 0):
        return {"minor": amount, "currency": currency.upper()}
    return None


def sale_state(item):
    """Fail closed for accounting and refunds, including both chargeback spellings."""
    tests = [item[k] for k in ("test", "is_test") if k in item]
    charge = [item[k] for k in ("chargedback", "chargebacked") if k in item]
    if any(v is True for v in tests):
        return "test"
    if (item.get("disputed") is True or any(v is True for v in charge)
            or item.get("partially_refunded") is True):
        return "disputed_or_partial"
    if (not tests or not charge or any(v is not False for v in tests + charge)
            or item.get("disputed") is not False or type(item.get("refunded")) is not bool
            or item.get("partially_refunded", False) is not False):
        return "unknown"
    if "refunded_cents" in item and (type(item["refunded_cents"]) is not int or
            item["refunded_cents"] != (item.get("price") if item["refunded"] else 0)):
        return "unknown"
    return "refunded" if item["refunded"] else "sale"


def metadata(item):
    result = {}
    for key in ("sales_count", "sales_usd_cents"):
        value = item.get(key)
        result[key] = value if type(value) is int and value >= 0 else None
    public = item.get("short_url")
    if isinstance(public, str) and re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.gumroad\.com/l/[a-zA-Z0-9_-]{1,100}", public):
        result["destination"] = public
    # Never retain signed URLs, raw file identifiers or arbitrary file fields.
    result["files"] = None
    files = item.get("files")
    if isinstance(files, list) and len(files) <= 100:
        manifest = []
        for f in files:
            if not isinstance(f, dict) or not isinstance(f.get("name"), str):
                return result
            manifest.append(canonical([f.get(k) for k in ("id", "name", "size", "filetype")]))
        result["files"] = dict(count=len(files),
                               fingerprint=sha256(canonical(sorted(manifest)).encode()).hexdigest())
    return result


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

    def products(self, *, include_price=False, detailed=False):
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
            if detailed:
                row.update(metadata(item))
            rows.append(row)
        return {"rows":rows,"returned":len(data["products"]),
                "limited":len(rows)!=len(data["products"]) or
                bool(data.get("next_page_url") or data.get("next_page_key"))}

    def product(self, identifier, *, include_price=False, detailed=False):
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
        if detailed:
            row.update(metadata(product))
            row["copy_hash"] = sha256(canonical(product.get("description")).encode()).hexdigest()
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
            elif item.get("refunded") is True or item.get("disputed") is True or sale_state(item) == "disputed_or_partial":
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
                    or sale_state(item) != "sale"):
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
