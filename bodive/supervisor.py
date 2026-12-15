"""Telegram decisions use a dedicated bot and one allowlisted private account."""

import json
import re

from .memory import MANUAL_KINDS, ORGANIC_PLACEMENT, Refused, STORE_DASHBOARD, STORE_VISIBILITY, canonical
from .store import PRODUCT_ID

ID = r"[0-9a-f]{32}"
DIGEST = r"[0-9a-f]{64}"


def button(label, action, row):
    # 2 + 32 + 1 + 24 = 59 ASCII bytes, within Telegram's 64-byte limit.
    return {"text": label, "callback_data": f"{action}:{row['id']}:{row['digest'][:24]}"}


def notify(memory, telegram, identifier):
    row = memory.get(identifier)
    payload = json.loads(row["payload"])
    scope = payload.get("prompt") if row["kind"] == "claude" else None
    summary = (f"BODIVE · {row['kind']} · máximo {row['max_cents'] / 100:.2f} EUR\n"
               f"Estado: {row['status']} · vence {row['expires_at']}\n"
               f"ID: {identifier}")
    if scope and len(scope) <= 2000:
        summary += f"\nModelo: {payload['model']} · tokens: {payload.get('max_tokens', 1600)}\n{scope}"
    if payload.get("purpose") == "finance_cost":
        summary += (f"\n{payload['department']} · {payload['category']} · {payload['units']} unidades"
                    f"\nDosier · {payload['dossier_id'] or 'compartido'}\n{payload['instructions']}")
        if payload.get("channel"):
            summary += f"\nCanal · {payload['channel']}"
    if payload.get("purpose") == ORGANIC_PLACEMENT:
        summary += (f"\nUna publicación manual en {payload['placement']} · sin contacto ni gasto"
                    f"\n{payload['product']} v{payload['version']} · {payload['campaign']}"
                    f"\n{payload['copy']}\n{payload['utm']}")
        if row["status"] == "approved":
            summary += f"\n/marketing handoff {payload['campaign']}"
    if payload.get("purpose") == STORE_VISIBILITY:
        change = "Activar venta" if payload["published"] else "Pausar venta"
        summary += f"\nGumroad · {change}\n{payload['product_name']} ({payload['product_id']})"
        if row["status"] == "approved":
            summary += f"\nPara ejecutar: /storeapply {identifier}"
    if payload.get("purpose") == STORE_DASHBOARD:
        from .store_tasks import summary as store_summary
        summary = f"BODIVE · Gumroad · {row['status']} · vence {row['expires_at']}\n"
        summary += store_summary(payload)
        if row["status"] == "approved":
            summary += f"\nPara abrir la operación aprobada: /storehandoff {identifier}"
    rows = [[button("Revisar contenido", "v", row)]]
    if row["status"] == "pending":
        # Review is always available, and non-Claude proposals may contain long scopes.
        rows.append([button("Aprobar", "a", row), button("Rechazar", "r", row)])
    if row["kind"] == "claude" and row["status"] == "approved":
        rows.append([button("Generar ahora", "g", row)])
    telegram.buttons(summary, rows)
    # Keep full hash commands available for older clients and audits.
    if row["status"] == "pending":
        telegram.send(f"/approve {identifier} {row['digest']}\n/reject {identifier} {row['digest']}")


def on_callback(memory, telegram, callback):
    message = callback.get("message", {})
    chat = message.get("chat", {})
    sender = callback.get("from", {})
    if (chat.get("type") != "private" or chat.get("id") != telegram.operator
            or sender.get("id") != telegram.operator or sender.get("is_bot") is not False):
        return None
    plan_match = re.fullmatch(rf"([xy]):({ID}):([0-9a-f]{{24}})", callback.get("data",""))
    if plan_match:
        action, identifier, prefix = plan_match.groups()
        row = memory.validation(identifier)
        if row["digest"][:24]!=prefix:
            raise Refused("La propuesta no coincide con el botón")
        memory.decide_validation(identifier,row["digest"],action=="x",f"telegram:{telegram.operator}")
        telegram.answer(callback["id"],"Plan aceptado" if action=="x" else "Plan rechazado")
        telegram.send("Decisión registrada. No autoriza gastos, publicaciones ni ejecución automática.")
        return None
    match = re.fullmatch(rf"([avrg]):({ID}):([0-9a-f]{{24}})", callback.get("data", ""))
    if not match:
        return None
    action, identifier, prefix = match.groups()
    row = memory.get(identifier)
    if row["digest"][:24] != prefix:
        raise Refused("La solicitud no coincide con la versión del botón")
    actor = f"telegram:{telegram.operator}"
    if action in ("a", "r"):
        memory.decide(identifier, row["digest"], action == "a", actor)
        telegram.answer(callback["id"], "Aprobado" if action == "a" else "Rechazado")
        notify(memory, telegram, identifier)
    elif action == "v":
        telegram.answer(callback["id"], "Revisión")
        telegram.send(json.dumps(json.loads(row["payload"]), ensure_ascii=False, indent=2))
    elif action == "g":
        if row["kind"] != "claude" or row["status"] != "approved":
            raise Refused("Se requiere una autorización de Claude vigente")
        telegram.answer(callback["id"], "Solicitud recibida")
        return identifier
    return None


def on_message(memory, telegram, message):
    chat = message.get("chat", {})
    sender = message.get("from", {})
    if (chat.get("type") != "private" or chat.get("id") != telegram.operator
            or sender.get("id") != telegram.operator or sender.get("is_bot") is not False
            or "forward_origin" in message or "via_bot" in message):
        return
    text = message.get("text", "").strip()
    actor = f"telegram:{telegram.operator}"
    if text == "/stop":
        memory.stop(actor)
        telegram.send("BODIVE stopped. Pending and approved operations were cancelled.")
        return
    if text.partition(" ")[0] == "/company":
        from . import company
        result = company.command(memory, text.partition(" ")[2], actor if memory.mode == "live" else "simulation")
        telegram.send(result if isinstance(result, str) else json.dumps(result, indent=2, ensure_ascii=False))
        return
    if text.partition(" ")[0] in {"/trading", "/gaming"}:
        from . import gaming, trading
        name, _, instruction = text.partition(" ")
        engine = gaming if name == "/gaming" else trading
        result = engine.command(memory, instruction.strip(), actor if memory.mode == "live" else "simulation")
        telegram.send(result if isinstance(result, str) else name[1:].title() + " · SIMULACIÓN · 0 EUR reales autorizados\n"
                      + json.dumps(result, indent=2, ensure_ascii=False))
        return
    if text == "/marketing" or text.startswith("/marketing "):
        from . import campaigns
        result = campaigns.command(memory, text[10:].strip(), actor if memory.mode == "live" else "simulation")
        if isinstance(result, dict) and result.get("approval") and result.get("status") == "pending":
            notify(memory, telegram, result["approval"])
        else:
            telegram.send(result if isinstance(result, str) else json.dumps(result, indent=2, ensure_ascii=False))
        return
    if text == "/shop" or text.startswith("/shop "):
        from . import shop
        telegram.send(shop.command(memory, telegram, text[5:].strip()))
        return
    if text == "/finance" or text.startswith("/finance "):
        from . import finance
        instruction = text[8:].strip()
        operator = actor if memory.mode == "live" else "simulation"
        result = finance.command(memory, instruction, operator, telegram.http)
        if isinstance(result, dict) and "company" in result:
            result = finance.summary(result)
        telegram.send(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return
    if text == "/audit" or text.startswith("/audit "):
        from . import review
        result = review.command(memory, text[6:].strip(), actor if memory.mode == "live" else "simulation")
        if isinstance(result, dict) and "decision" in result and text[6:].strip().startswith("run "):
            result = review.summary(result)
        telegram.send(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return
    if text == "/studio" or text.startswith("/studio "):
        from . import studio
        result = studio.command(memory, text[7:].strip())
        if isinstance(result, bytes):
            telegram.document(result, "bodive-studio-review.zip")
        else:
            telegram.send(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return
    if text == "/research" or text.startswith("/research "):
        from . import research
        instruction = text[9:].strip()
        if instruction.split()[:1] == ["archive"] and len(instruction.split()) == 2:
            instruction += " 1"
        result = research.command(memory, instruction, telegram.http)
        telegram.send(research.format_response(result))
        return
    if text == "/director" or text.startswith("/director "):
        from . import director
        result = director.command(memory, text[9:].strip(), message.get("message_id"))
        telegram.send(director.format_response(result))
        return
    if text == "/operations":
        from .operations import snapshot
        import json as json_module
        telegram.send(json_module.dumps(snapshot(memory), ensure_ascii=False))
        return
    if match := re.fullmatch(r"/storewatch(?: (on|off))?", text):
        from . import store_watch
        command = match[1]
        status = store_watch.setting(memory, command == "on" if command else None)
        enabled = "activa" if status["enabled"] else "pausada"
        last = status["last_attempt"] or "sin intentos"
        outcome = status["outcome"] or "pendiente"
        telegram.send(f"Vigilancia diaria de Gumroad: {enabled}.\nÚltimo intento: {last}\n"
                      f"Resultado: {outcome}\n/storewatch on · /storewatch off")
        return
    if match := re.fullmatch(rf"/storeinspect ({PRODUCT_ID})", text):
        from .store import Store
        from .store_watch import caption
        if memory.mode != "live":
            raise Refused("Gumroad requiere modo live")
        client = Store(telegram.http)
        memory.store_query_slot()
        telegram.send(caption(client.product(match[1], include_price=True)))
        return
    if match := re.fullmatch(rf"/store(activate|pause) ({PRODUCT_ID})", text):
        from .store_agent import StoreAgent
        action, product_id = match.groups()
        row = StoreAgent(memory, telegram.http).propose(product_id, action == "activate")
        notify(memory, telegram, row["id"])
        return
    if match := re.fullmatch(rf"/storeprice ({PRODUCT_ID}) ([0-9]{{1,9}})|"
                             rf"/storefile ({PRODUCT_ID}) ({DIGEST}) ([A-Za-z0-9][A-Za-z0-9._-]{{0,119}})|"
                             rf"/storerefund ({PRODUCT_ID})", text):
        from .store_tasks import StoreTasks
        price_id, amount, file_id, digest, filename, sale_id = match.groups()
        tasks = StoreTasks(memory, telegram.http)
        if price_id:
            row = tasks.propose("price", price_id, (amount,))
        elif file_id:
            row = tasks.propose("file", file_id, (digest, filename))
        else:
            row = tasks.propose("refund", sale_id, ())
        notify(memory, telegram, row["id"])
        return
    if match := re.fullmatch(rf"/storehandoff ({ID})", text):
        from .store_tasks import StoreTasks
        telegram.send(StoreTasks(memory, telegram.http).handoff(match[1]))
        return
    if match := re.fullmatch(rf"/storecheck ({ID})(?: ({DIGEST}))?", text):
        from .store_tasks import StoreTasks
        telegram.send(StoreTasks(memory, telegram.http).verify(match[1], match[2]))
        return
    if match := re.fullmatch(rf"/store(apply|verify) ({ID})", text):
        from .store_agent import StoreAgent
        action, identifier = match.groups()
        agent = StoreAgent(memory, telegram.http)
        telegram.send(agent.execute(identifier) if action == "apply" else agent.verify(identifier))
        return
    if text == "/storereconcile":
        from .store import Store
        if memory.mode != "live":
            raise Refused("Gumroad requiere modo live")
        client = Store(telegram.http)
        memory.store_query_slot()
        result = client.reconciliation()
        summary = {k: result[k] for k in ("after", "returned", "omitted", "limited", "currencies", "deductions_complete", "booked")}
        summary["conflicts"] = len(result["conflicting_ids"])
        telegram.send("BODIVE · Conciliación provisional (no contabilizada)\n" + json.dumps(summary, ensure_ascii=False))
        return
    if text in {"/store", "/storeproducts", "/storesales"}:
        from .store import Store
        if memory.mode!="live":
            raise Refused("Gumroad requiere modo live")
        client=Store(telegram.http)
        memory.store_query_slot()
        if text=="/storesales":
            data=client.sales()
            telegram.send(f"BODIVE · Gumroad ventas (primera página)\nDesde: {data['after']}\n"
                          f"Registros recibidos: {data['returned']}\n"
                          f"Sin marca de prueba/reembolso/disputa: {data['counts'].get('other',0)}\n"
                          f"Prueba: {data['counts'].get('test',0)}\n"
                          f"Reembolso o disputa: {data['counts'].get('refund_or_dispute',0)}\n"
                          f"Omitidos: {data['skipped']}\n"
                          f"Muestra limitada: {'sí' if data['limited'] else 'no indicada'}\n"
                          "No equivale a cobros ni ingresos netos. No se modifica la contabilidad.")
        else:
            data=client.products()
            telegram.send(f"BODIVE · Gumroad conexión correcta\nProductos recibidos: {data['returned']}\n"
                          f"Muestra limitada: {'sí' if data['limited'] else 'no indicada'}")
            if text=="/storeproducts":
                for row in data["rows"]:
                    state={True:"publicado",False:"no publicado",None:"desconocido"}[row["published"]]
                    telegram.send(f"{row['name']}\nEstado: {state}\nID Gumroad: {row['id']}")
        return
    if text == "/quota":
        labels = {"market":"Mercado manual","catalog":"Catálogos","daily":"Investigación autónoma"}
        status = memory.research_status()
        telegram.send("BODIVE · Consultas externas (día UTC)\n"+"\n".join(
            f"{labels[k]}: {v['used']}/{v['limit']} · disponibles: {v['remaining']}"
            for k,v in status.items())+"\nClaude: límite independiente de 3 generaciones/día y 20 totales.")
        return
    if text == "/budget":
        from . import finance
        telegram.send(finance.summary(finance.report(memory)))
        return
    if match := re.fullmatch(rf"/evidence ({ID}) (competitor|interest|purchase) (\S{{1,350}}) (.{1,300})", text):
        memory.market_observation(*match.groups(), actor)
        telegram.send("Observación aportada por operador guardada. No equivale a verificación independiente.")
        return
    if text in {"/daily on", "/daily off", "/daily"}:
        if text != "/daily":
            memory.daily_setting(text.endswith(" on"))
        status = memory.daily_status()
        state = "activa" if status["enabled"] else "desactivada"
        telegram.send(f"Investigación cada 24 horas: {state}.\n"
                      f"Último intento UTC: {status['last_attempt'] or 'ninguno'}\n"
                      "Sin Claude ni inversiones. /daily on · /daily off")
        return
    if text in {"/discover", "/opportunities"}:
        from . import discovery
        if text == "/discover":
            if memory.mode != "live":
                raise Refused("La búsqueda externa requiere modo live")
            identifier, snapshot = discovery.manual(memory, telegram.http)
        else:
            detail = memory.get_discovery()
            if detail is None:
                telegram.send("Sin oportunidades guardadas. Usa /discover.")
                return
            identifier, snapshot = detail["discovery_id"],detail["snapshot"]
        telegram.send(f"BODIVE · Candidatos comerciales\n{snapshot['collected_at']}\n"
                      f"{snapshot['interpretation']}\nFuente: {snapshot['source']}")
        for n,row in enumerate(snapshot["candidates"],1):
            if row["status"]!="sampled":
                telegram.send(f"{n}. {row['product']} · fuente no disponible")
                continue
            links = "\n".join(f"{h['title']}\n{h['url']}" for h in row["signals"][:2])
            telegram.send(f"{n}. {row['product']}\n"
                          f"Publicaciones de muestra: {row['discussion_count']} · comentarios: {row['comment_count']}\n"
                          f"{links}\n/shortlist {identifier} {n}")
        return
    if match := re.fullmatch(rf"/shortlist ({ID}) ([1-4])", text):
        from . import discovery, director
        detail = memory.get_discovery(match[1])
        row = discovery.candidate(detail["snapshot"] if detail else None, int(match[2]))
        # Creates a local research dossier only. No extra network requests or spending.
        identifier = director.plan(memory, row["product"], 1200, 400, 0, None)
        memory.record_community(identifier, {"source":detail["snapshot"]["source"],
            "query":row["topic"],"collected_at":detail["snapshot"]["collected_at"],
            "observations":row["signals"],"interpretation":detail["snapshot"]["interpretation"]})
        telegram.send(f"Dosier de revisión: {identifier}\n/market {identifier}\n/signals {identifier}\n"
                      "Precio y costes iniciales hipotéticos; demanda no validada.")
        return
    if match := re.fullmatch(rf"/(competitors|prices) ({ID}) (books|etsy)(?: ([A-Za-z0-9 -]{{2,60}}))?", text):
        from .competition import catalog, summarize
        action, identifier, source, topic = match.groups()
        dossier = memory.load(identifier)
        from .discovery import recent
        topic = topic or dossier["evidence"]["topic"]
        snapshot = memory.latest_competition(identifier, source)
        if action == "competitors" and not recent(snapshot, topic):
            if memory.mode != "live":
                raise Refused("La búsqueda externa requiere modo live")
            memory.research_slot("catalog")
            snapshot = catalog(telegram.http, topic, source)
            memory.record_competition(identifier,snapshot)
        if snapshot is None:
            telegram.send("Sin precios guardados. Usa /competitors DOSIER books o etsy.")
            return
        stats = summarize(snapshot)
        msg = (f"BODIVE · Catálogo {source}\nConsulta: {snapshot['query']}\n"
               f"Fecha UTC: {snapshot['collected_at']}\nMuestra en EUR: {stats['count']}\n"
               f"De pago: {stats['paid_count']} · gratuitos: {stats['free_count']}\n"
               f"{snapshot['interpretation']}")
        if stats["paid_count"]:
            msg += (f"\nPrecio mínimo: {stats['minimum']/100:.2f} EUR"
                    f"\nMediana inferior: {stats['median']/100:.2f} EUR"
                    f"\nPrecio máximo: {stats['maximum']/100:.2f} EUR")
        if source=="books":
            msg += "\nLibros digitales, no equivalentes a plantillas."
        telegram.send(msg)
        for row in snapshot["observations"]:
            telegram.send(f"{row['title']}\n{row['price_cents']/100:.2f} EUR\n{row['url']}")
        return
    if match := re.fullmatch(rf"/(scan|signals) ({ID})", text):
        from .research import scan
        action, identifier = match.groups()
        if action == "scan":
            snapshot = scan(memory, identifier, telegram.http, require_brief=False)
        else:
            memory.load(identifier)
            snapshot = memory.latest_community(identifier)
        if snapshot is None:
            telegram.send("Sin búsqueda guardada. Usa /scan DOSIER.")
            return
        telegram.send(f"BODIVE · {snapshot['source']}\nTema: {snapshot['query']}\n"
                      f"Fecha UTC: {snapshot['collected_at']}\n"
                      f"Resultados de muestra: {len(snapshot['observations'])}\n"
                      f"{snapshot['interpretation']}\nNo encontrar resultados no demuestra ausencia de demanda.")
        for item in snapshot["observations"]:
            telegram.send(f"{item['title']}\n{item['url']}\n"
                          f"Puntos: {item['points']} · Comentarios: {item['comments']}\n{item['published_at']}")
        return
    if match := re.fullmatch(rf"/buyerpackage ({ID})",text):
        from .buyer_package import build
        from hashlib import sha256
        data = build(memory, match[1])
        telegram.send("Candidato privado. No autorizado para publicar. SHA256: "+sha256(data).hexdigest())
        telegram.document(data,"bodive-buyer-candidate.zip")
        return
    if match := re.fullmatch(rf"/release ({ID}) (es|en)",text):
        from . import release
        telegram.document(release.package(memory,*match.groups()),"bodive-release-review.zip")
        telegram.send("Paquete localizado con portada de revisión. No publicar el ZIP. No autoriza gasto ni lanzamiento.")
        return
    if match := re.fullmatch(rf"/receipt ({ID}) ([0-9]{{1,9}}) ([0-9]{{1,9}}) ([A-Za-z0-9._-]{{1,100}}) CONFIRMO",text):
        identifier,gross,deductions,reference=match.groups()
        memory.record_product_receipt(identifier,int(gross),int(deductions),reference,actor)
        telegram.send("Recibo declarado registrado una sola vez. Comprueba el justificante; no es una verificación independiente.")
        return
    if match := re.fullmatch(rf"/sales ({ID})",text):
        identifier=match[1]
        if memory.mode == "live":
            from . import finance
            telegram.send(json.dumps(finance.command(memory, "product " + identifier), indent=2))
            return
        r=memory.product_receipts(identifier)
        p=memory.product_report(identifier)
        telegram.send(f"BODIVE · Contabilidad por producto\n{p['topic']}\n"
                      f"Recibos declarados: {r['receipts']}\nBruto: {r['gross']/100:.2f} EUR\n"
                      f"Deducciones: {r['deductions']/100:.2f} EUR\nNeto: {r['net']/100:.2f} EUR\n"
                      f"Costes directos registrados: {p['cost_cents']/100:.2f} EUR\n"
                      f"Resultado directo: {(r['net']-p['cost_cents'])/100:.2f} EUR\n"
                      f"Reservas pendientes: {p['reserved_cents']/100:.2f} EUR\n"
                      "Sin reparto de costes comunes, devoluciones posteriores ni verificación automática. Un recibo no equivale necesariamente a una venta.")
        return
    if text == "/portfolio":
        rows=memory.portfolio()
        if not rows:
            telegram.send("Sin dosieres guardados.")
        for row in rows:
            telegram.send(f"{row['topic']}\n/decision {row['id']}\n/proposal {row['id']}")
        return
    if match := re.fullmatch(rf"/launchkit ({ID})",text):
        from . import launch
        data=launch.prepare(memory,match[1])
        telegram.document(data,"bodive-launch-review.zip")
        telegram.send("Paquete privado: Excel, descripción, checklist y marketing en borrador. No publicar el ZIP. No autoriza gasto ni lanzamiento.")
        return
    if match := re.fullmatch(rf"/feedback ({ID}) ([0-9]{{1,3}}) ([0-9]{{1,3}}) (.{1,300})",text):
        from . import launch
        identifier,total,interested,note=match.groups()
        launch.record_feedback(memory,identifier,int(total),int(interested),note,actor)
        telegram.send("Resumen declarado por operador guardado; no son ventas verificadas. No se autoriza inversión.")
        return
    if match := re.fullmatch(rf"/feedback ({ID})",text):
        data=memory.validation_feedback(match[1])
        if not data:
            telegram.send("Sin resumen de validación registrado.")
        else:
            telegram.send(f"Último resumen declarado: {data['interested']} de {data['participants']} expresaron interés de pago.\n{data['note']}\nNo equivale a compras; no se suman informes.")
        return
    if match := re.fullmatch(rf"/prototype ({ID})",text):
        from .budget_product import from_validation
        data=from_validation(memory,match[1])
        telegram.document(data,"bodive-budget-review.xlsx")
        telegram.send("Prototipo Excel privado. Fórmulas y estructura revisadas; comprobar cálculo y usabilidad en Excel antes de vender. Sin Claude ni publicación.")
        return
    if match := re.fullmatch(rf"/(proposal|validation) ({ID})",text):
        from . import validation
        action, identifier = match.groups()
        if action=="proposal":
            identifier=memory.propose_validation(validation.build(memory,identifier))
        row=memory.validation(identifier)
        telegram.send(validation.report(row["payload"]))
        telegram.send(f"Propuesta: {identifier}\nEstado: {row['status']}\nVence UTC: {row['expires_at']}")
        if row["status"]=="pending":
            telegram.buttons("Aceptar únicamente el plan sin gasto, no una inversión.",[[
                {"text":"Aceptar plan","callback_data":f"x:{identifier}:{row['digest'][:24]}"},
                {"text":"Rechazar","callback_data":f"y:{identifier}:{row['digest'][:24]}"}]])
        return
    if match := re.fullmatch(rf"/decision ({ID})(?: ([0-9]{{1,7}}) ([0-9]{{1,7}}) ([0-9]{{1,5}}))?", text):
        from . import decision
        identifier, price, unit, fixed = match.groups()
        values = [int(x) if x is not None else None for x in (price,unit,fixed)]
        telegram.send(decision.report(decision.analyze(memory,identifier,*values)))
        return
    if match := re.fullmatch(rf"/market ({ID})", text):
        from .market import assessment
        identifier = match[1]
        data = assessment(memory.load(identifier), memory.market_observations(identifier),
                          memory.product_report(identifier)["cost_cents"])
        be = str(data["break_even"]) if data["break_even"] is not None else "no alcanzable"
        telegram.send(f"BODIVE · Viabilidad comercial\n{data['topic']}\n"
                      f"{data['verdict']}\n"
                      f"Precio supuesto: {data['price']/100:.2f} EUR\n"
                      f"Coste unitario supuesto: {data['unit_cost']/100:.2f} EUR\n"
                      f"Margen supuesto: {data['margin']/100:.2f} EUR\n"
                      f"Coste fijo mínimo estimado: {data['fixed_floor']/100:.2f} EUR\n"
                      f"Punto de equilibrio mínimo: {be} ventas\n"
                      "Escenarios (no previsiones): "+", ".join(f"{n} ventas: {v/100:.2f} EUR" for n,v in data["scenarios"].items())+
                      f"\nSeñales GitHub: {data['repository_signals']} (no prueban demanda)\n"
                      f"URLs aportadas últimos 30 días: {data['counts']}\n"
                      "Faltan verificar demanda, precios, comisiones y costes comunes.")
        for item in data["observations"]:
            telegram.send(f"{item['kind']} · {item['url']}\n{item['note']}\nNo verificado")
        return
    if text == "/pending":
        rows = memory.pending_costs()
        if not rows:
            telegram.send("No hay operaciones pendientes de conciliación.")
        for row in rows:
            result = json.loads(row["result"] or "{}")
            usage = result.get("usage", {})
            telegram.send(f"{row['id']} | {row['kind']} | reserva {row['max_cents']/100:.2f} EUR\n"
                          f"UTC: {row['claimed_at']}\nResultado: {result.get('stop_reason', 'sin resultado')}\n"
                          f"Uso: {json.dumps(usage, ensure_ascii=False)}\n"
                          "Verifica la factura del proveedor antes de conciliar.")
        return
    if match := re.fullmatch(rf"/reconcile ({ID}) ([0-9]{{1,5}}) ([A-Za-z0-9._-]{{1,100}}) CONFIRMO", text):
        identifier, cents, reference = match.groups()
        memory.finish(identifier, int(cents), reference, actor=actor)
        telegram.send(f"Coste verificado registrado: {int(cents)/100:.2f} EUR. Reserva conciliada.\n/budget")
        return
    if match := re.fullmatch(r"/hosting ([0-9]{1,5}) ([A-Za-z0-9._-]{1,100}) CONFIRMO", text):
        cents, reference = match.groups()
        memory.hosting_cost(int(cents), reference, actor)
        telegram.send(f"Factura de alojamiento registrada: {int(cents)/100:.2f} EUR.\n/budget")
        return
    if match := re.fullmatch(rf"/product ({ID})", text):
        report = memory.product_report(match[1])
        telegram.send(f"BODIVE · {report['topic']}\n"
                      f"Capítulos completos: {report['completed_chapters']}\n"
                      f"Costes directos registrados: {report['cost_cents']/100:.2f} EUR\n"
                      f"Reservas pendientes: {report['reserved_cents']/100:.2f} EUR\n"
                      f"Consulta /finance product {match[1]} para ver ingresos y margen directo.")
        return
    if match := re.fullmatch(rf"/pdf ({ID})", text):
        from .pdf_export import from_approval
        document = from_approval(memory, match[1])
        telegram.document(document, "bodive-review.pdf")
        telegram.send("PDF para revisión. No implica autorización ni publicación.")
        return
    if match := re.fullmatch(rf"/run ({ID})", text):
        return match[1]
    if match := re.fullmatch(rf"/notify ({ID})", text):
        notify(memory, telegram, match[1])
        return
    if match := re.fullmatch(r"/plan (.{1,120})", text):
        from . import cli
        args = cli.parser().parse_args(["plan", "--", match[1]])
        result = cli.execute(args, memory, telegram.http)
        telegram.send(f"Dosier creado: {result['id']}\n/dossier {result['id']}")
        return
    if match := re.fullmatch(rf"/chapter ({ID}) ([1-6])", text):
        from . import cli
        args = cli.parser().parse_args(["propose-chapter", match[1], match[2]])
        row = cli.proposal(args, memory)
        notify(memory, telegram, row["id"])
        return
    if match := re.fullmatch(rf"/assemble ({ID}) ((?:{ID} ){5}{ID})", text):
        from . import cli
        args = cli.parser().parse_args(["propose-publish", match[1], "--chapter-ids", *match[2].split()])
        row = cli.proposal(args, memory)
        notify(memory, telegram, row["id"])
        return
    if match := re.fullmatch(rf"/dossier ({ID})", text):
        telegram.send(json.dumps(memory.load(match[1]), ensure_ascii=False, indent=2))
        return
    if match := re.fullmatch(rf"/(approve|reject) ({ID}) ({DIGEST})", text):
        verb, identifier, digest = match.groups()
        memory.decide(identifier, digest, verb == "approve", actor)
        telegram.send(f"Recorded: {verb} {identifier}")
        notify(memory, telegram, identifier)
        return
    if match := re.fullmatch(rf"/(review|claim|ready|result) ({ID})", text):
        action, identifier = match.groups()
        if action == "claim":
            payload = memory.claim(identifier, MANUAL_KINDS)
            telegram.send("Manual operation claimed. If delivery fails, review its record before acting.\n"
                          + json.dumps(payload, ensure_ascii=False, indent=2))
        elif action == "ready":
            memory.check_claim(identifier, MANUAL_KINDS)
            telegram.send(f"Active manual claim: {identifier}. Verify immediately before acting.")
        else:
            row = memory.get(identifier)
            value = row["payload" if action == "review" else "result"]
            if value is None:
                raise Refused("No result has been recorded")
            data = json.loads(value)
            if action == "result" and row["kind"] == "claude" and "draft" in data:
                status = "Completo" if data.get("stop_reason") == "end_turn" else "INCOMPLETO: no publicar"
                telegram.send(f"BODIVE · Borrador {identifier}\n{status}\n"
                              + data["draft"])
                telegram.send("Datos de generación\n" + json.dumps(
                    {key: val for key, val in data.items() if key != "draft"},
                    ensure_ascii=False, indent=2))
            else:
                telegram.send(f"{identifier} · {row['kind']} · {row['status']}\n"
                              + json.dumps(data, ensure_ascii=False, indent=2))
        return
    telegram.send("Comandos: /company help, /gaming help, /trading help, /marketing help, /shop help, /finance help, /audit help, /studio help, /research help, /director help, /buyerpackage PROPUESTA, /operations, /storereconcile, /store, /storeproducts, /storesales, /storewatch [on|off], /storeinspect PRODUCTO, /storeprice PRODUCTO UNIDADES_MENORES, /storefile PRODUCTO SHA256 ARCHIVO, /storerefund VENTA, /storehandoff ID, /storecheck ID, /storepause PRODUCTO, /storeactivate PRODUCTO, /storeapply AUTORIZACION, /storeverify AUTORIZACION, /release PROPUESTA es|en, /sales DOSIER, /finance pending, /portfolio, /launchkit PROPUESTA, /feedback PROPUESTA [TOTAL INTERESADOS NOTA], /prototype PROPUESTA, /proposal DOSIER, /validation PROPUESTA, /decision DOSIER [PRECIO COSTE_UNITARIO FIJO en céntimos], /quota, /competitors DOSIER books|etsy [TEMA], /prices DOSIER books|etsy, /daily, /daily on, /daily off, /discover, /opportunities, /shortlist BUSQUEDA N, /scan DOSIER, /signals DOSIER, /market DOSIER, /evidence DOSIER competitor|interest|purchase URL NOTA, /pending, /reconcile ID CENTIMOS RECIBO CONFIRMO, /hosting CENTIMOS RECIBO CONFIRMO, /product DOSIER, /pdf ID, /plan TEMA, /run ID, /notify ID, /chapter DOSIER 1-6, /assemble DOSIER ID1 ID2 ID3 ID4 ID5 ID6, "
                  "/dossier ID, /review ID, /approve ID DIGEST, /reject ID DIGEST, "
                  "/claim ID, /ready ID, /result ID, /budget, /stop")


def poll(memory, telegram):
    with memory.poll_lock() as acquired:
        if not acquired:
            return False
        _poll_locked(memory, telegram)
        return True


def _poll_locked(memory, telegram):
    # Process decisions and stop commands before starting any paid operation.
    # Run at most one explicitly requested generation per poll; never auto-retry.
    requested = []
    for update in telegram.updates(memory.offset()):
        try:
            if "callback_query" in update:
                identifier = on_callback(memory, telegram, update["callback_query"])
            else:
                identifier = on_message(memory, telegram, update.get("message", {}))
            if identifier and identifier not in requested:
                requested.append(identifier)
        except Refused as exc:
            telegram.send(str(exc))
        memory.offset(update["update_id"] + 1)
    if requested:
        from . import cli
        identifier = requested[0]
        if len(requested) > 1:
            telegram.send("Solo una generación por sondeo. Solicita las demás de nuevo explícitamente.")
        try:
            args = cli.parser().parse_args(["run-claude", identifier])
            result = cli.execute(args, memory, telegram.http)
            status = "Completo" if result["complete_draft"] else "INCOMPLETO: no publicar"
            telegram.send(f"Generación guardada: {status}\n/result {identifier}\n"
                          "Conciliación del coste pendiente.")
        except Refused as exc:
            telegram.send(f"No se completó la generación: {exc}. Revisa el estado antes de repetir.")
        except Exception:
            telegram.send("Error de generación. Revisa la solicitud y el coste antes de repetir.")
