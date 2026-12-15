"""Small owned-channel experiments. No network, publishing or spending capability."""
from urllib.parse import urlencode

from . import pilot_metrics
from .memory import Refused

CHANNELS = {"linkedin": "perfil propio de LinkedIn", "website": "artículo en web propia"}
STRATEGIES = {"example": "un ejemplo reproducible", "question": "una pregunta de diagnóstico"}
PILOT = dict(channel="linkedin", strategy="example", placements=1, cost_cents=0,
             observation_days=7, attribution_days=7, goal="1 pedido atribuido, liquidado y retenido",
             product=None, audience="Pendiente del segmento validado por Research", status="template",
             result=None, copy_pattern="Try [one task]. Compare [baseline] with [one change]. "
                                       "Check [measurable result] using [approved product].",
             checkpoints=[2, 7, 14], stop="Sin repetición automática. Retirar al cierre sin pedidos retenidos.",
             hypothesis="Un ejemplo concreto del problema puede atraer compradores del público de Research.",
             metrics=dict(clicks=None, views=None, checkout_starts=None, orders=None, refunds=None))


def tracking(key, channel, destination):
    # Same long-link format as the seller dashboard. Registration stays manual.
    params = dict(utm_campaign="bd_" + key, utm_medium="organic", utm_source=channel)
    return destination + "?" + urlencode(params)


def content(item, study, channel, strategy):
    if channel not in CHANNELS or strategy not in STRATEGIES:
        raise Refused("Solo linkedin o website y example o question")
    h = study["hypotheses"]
    if item["recipe"] == "client_profitability":
        keyword = "client profitability tracker for Excel"
        title = "Client profitability tracker for Excel · hourly rate after revisions"
        sample = item["prototype"]
        example = (f"Example: $600 of work minus $60 of direct costs leaves ${sample['contribution']}. "
                   f"Count all 15 hours, including revisions, and the rate is ${sample['effective_rate']}/hour "
                   "before overhead and tax.")
        question = "Which client looks profitable until you include the time spent on revisions?"
        description = ("Track hours, direct costs, invoices and collections by client. "
                       "Use the Excel workbook and the offline calculator to check the impact of revisions.")
        preview = "Show one example row and its calculation. Exclude client data."
    elif item["recipe"] == "practice":
        keyword = item["product"] + " PDF"
        title = keyword + " · a seven-day experiment"
        question = "How do you tell if a faster workflow creates more corrections?"
        example = ("Try one change for a week. Record hands-on time, waiting time and corrections "
                   "before and after. Keep the change only if quality holds.")
        description = "Use the PDF guide and editable Markdown worksheet to test one change against a baseline."
        preview = "Show a blank experiment table and the decision rule."
    else:
        raise Refused("Falta plantilla verificada para este producto")
    if strategy == "example":
        lead = example
    else:
        lead = question + " Start with one recent project and check the numbers."
    post = f"{lead}\n\n{description}\nSee {item['product']} on Gumroad."
    return dict(audience=h["customer"], problem=h["problem"], positioning=h["differentiator"],
                channel_research=h["channels"], placement=CHANNELS[channel],
                hypothesis=f"Presentar {STRATEGIES[strategy]} en {CHANNELS[channel]} puede generar una compra.",
                seo=dict(keyword=keyword, title=title, description=description, preview=preview),
                copy=post)


def measure(clicks, views, starts, orders, refunds):
    # The denominator of Gumroad link conversion is unique clicks, not product views.
    if views is not None and (type(views) is not int or not 0 <= views <= 1_000_000):
        raise Refused("Vistas incorrectas")
    row = pilot_metrics.summarize([dict(channel="owned", visits=clicks, checkout_starts=starts,
                                        paid_orders=orders, refunded_orders=refunds)])["channels"][0]
    return dict(clicks=clicks, views=views, checkout_starts=starts, orders=orders, refunds=refunds,
                retained=row["retained_orders"], conversion=orders/clicks if clicks else None,
                retained_conversion=row["retained_conversion"])


def diagnosis(m, mature, cleared):
    if m is None:
        return "pending", "Sin corte atribuido. No inferir visitas ni ventas."
    if m["orders"] and m["refunds"] * 5 >= m["orders"]:
        return "pause", "Revisar expectativas, entrega y devoluciones con Review."
    if not mature:
        return "observe", "Esperar al cierre y al plazo de atribución. No repetir el mensaje."
    if m["retained"]:
        if cleared < m["retained"]:
            return "reconcile", "Falta acreditar atribución y liquidación en Finance."
        if cleared < pilot_metrics.MIN_RETAINED_ORDERS:
            return "goal_met", "Objetivo inicial alcanzado. Evidencia limitada para ampliar."
        return "candidate", "Revisar rentabilidad antes de proponer otra prueba."
    if m["clicks"] < pilot_metrics.MIN_VISITS:
        return "retire", "Alcance insuficiente. Retirar esta variante sin inferir un problema de precio."
    if m["checkout_starts"] is None:
        return "retire", "Sin datos del paso a pago. Contrastar público, ficha y proceso de compra."
    if not m["checkout_starts"]:
        return "retire", "Revisar la coincidencia entre el mensaje y la ficha y la claridad del ejemplo."
    return "retire", "Hubo inicios de pago. Comprobar fricción y condiciones finales sin atribuir causalidad."


def channels(study, rows, history):
    """Use prior aggregate signals only for discovery. Never attribute old clicks to a version."""
    options = []
    for channel, label in CHANNELS.items():
        disclosed = channel in study["hypotheses"]["channels"].casefold()
        linked = [r for r in rows if r["channel"] == channel]
        positives = sum(r["action"] in ("goal_met", "candidate") for r in linked)
        retired = sum(r["action"] == "retire" for r in linked)
        previous_signal = any(r.get("channel") == channel and r.get("clicks", 0) > 0 for r in history)
        paused = any(r["action"] in ("pause", "reconcile") for r in linked) or retired >= 2
        options.append(dict(channel=channel, placement=label, cost_cents=0,
                            in_research=disclosed, historical_click_signal=previous_signal,
                            successful_tests=positives, retired_tests=retired, paused=paused,
                            priority=0 if paused else 1 + 4*positives + 2*disclosed + previous_signal))
    return sorted(options, key=lambda x: -x["priority"])


def compare(rows):
    # One row per latest cumulative snapshot. Never add overlapping audiences.
    eligible = [r for r in rows if r["mature"] and r["metrics"] and
                r["metrics"]["clicks"] >= pilot_metrics.MIN_VISITS and
                r["action"] in ("goal_met", "candidate", "retire")]
    pairs = []
    for i, left in enumerate(eligible):
        for right in eligible[i+1:]:
            if (left["listing"] != right["listing"] or left["audience"] != right["audience"]
                    or left.get("days") != right.get("days")):
                continue
            axes = [k for k in ("channel", "strategy") if left[k] != right[k]]
            if len(axes) != 1:
                continue
            delta = left["metrics"]["retained_conversion"] - right["metrics"]["retained_conversion"]
            pair = dict(left=left["id"], right=right["id"], axis=axes[0], difference_pp=round(100*delta, 3))
            if "attribution" in left and "attribution" in right:
                def per_click(r):
                    return (r["attribution"]["net_eur_cents"] or 0) / r["metrics"]["clicks"]
                pair["net_cents_per_click_delta"] = round(per_click(left)-per_click(right), 3)
            pairs.append(pair)
    return dict(campaigns=rows, comparisons=pairs, interpretation="Descriptivo. Sin inferencia causal.")
