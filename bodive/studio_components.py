"""Offline components. Only reviewed local recipes can supply content or code."""
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

from . import studio_rate
from .memory import Refused

# Fixed assembly order is also the dependency order. A module only consumes
# outputs already present in the same edition. No downloaded dependencies.
COMPONENTS = {
    "guide": ((), ("guide.pdf",)),
    "lesson": (("guide",), ("practice.md",)),
    "book": (("guide",), ("client-tracker.xlsx",)),
    "calculator": (("book",), ("revision-impact.html",)),
    "batch": (("calculator",), ("client_rates.py", "sample.csv")),
    "extension": (("calculator",), ("bodive-rate.js",)),
    "spanish": (("calculator",), ("revisiones.html", "INICIO.txt")),
    "demo": (("batch",), ("demo.svg",)),
    "instructions": (("guide",), ("README.txt",)),
}
BATCH = ("guide", "book", "calculator", "batch", "extension", "demo")
RECIPES = {("practice", "en"): ("guide", "lesson"),
           ("client_profitability", "en"): BATCH,
           ("client_profitability", "dual"): BATCH + ("spanish",)}
BUILD = {"openpyxl": "3.1.5", "reportlab": "4.4.10"}


def plan(recipe, edition):
    modules = RECIPES.get((recipe, edition))
    if not modules:
        raise Refused("Receta o variante no ensayada")
    assembly = {}
    for key in (*modules, "instructions"):
        requires, files = COMPONENTS[key]
        if not set(requires) <= assembly.keys() or key in assembly:
            raise Refused("Dependencia de fabricación inválida")
        assembly[key] = dict(requires=list(requires), files=list(files))
    if any(version(k) != target for k, target in BUILD.items()):
        raise Refused("Dependencias distintas de las probadas")
    return dict(edition=edition, components=assembly, build=BUILD,
                runtime=(["PDF", "Markdown"] if recipe == "practice" else
                         ["PDF", "XLSX", "browser with BigInt", "optional Python 3.10+",
                          "optional Custom Elements"]),
                license=dict(origin="internal", scope="private_review", evidence_required="rights",
                             files=sorted(f for item in assembly.values() for f in item["files"])))


def verify(plan, files):
    if sorted(files) != plan["license"]["files"] or not all(files.values()):
        raise Refused("Entrega distinta del plan de componentes")
    if "calculator" not in plan["components"]:
        return
    if files["revision-impact.html"] != source() or files["bodive-rate.js"] != extension():
        raise Refused("Calculadora o extensión sin verificar")
    if files["demo.svg"] != demo():
        raise Refused("Demostración incoherente")
    if "spanish" in plan["components"] and (
            files["revisiones.html"] != spanish() or files["INICIO.txt"] != START.encode()):
        raise Refused("Variante incompleta")


def source():
    return Path(__file__).with_name("studio_rate.html").read_bytes()


def extension():
    # Bind the embedded calculator to its sibling file, never a caller-provided URL.
    return b"""(() => {
  const page = new URL('revision-impact.html', document.currentScript.src).href;
  if (customElements.get('bodive-rate')) return;
  customElements.define('bodive-rate', class extends HTMLElement {
    connectedCallback() {
      if (this.shadowRoot) return;
      const frame = document.createElement('iframe');
      frame.title = 'Monthly client profitability';
      frame.setAttribute('sandbox','allow-scripts allow-modals');
      frame.style.cssText = 'border:0;width:100%;height:840px';
      frame.src = page;
      this.attachShadow({mode:'open'}).append(frame);
    }
  });
})();
"""


def example():
    return (600, 60, 10, 2, 3, 45)


def demo():
    value, cost, billed, admin, extra, target = example()
    _, before, after, _, gap = studio_rate.calculate(example())
    fee = Decimal(cost) + target * (billed + admin + extra)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img">
<title>Example. Three hours of unpaid revisions on a monthly fee of {value}</title>
<rect width="1200" height="630" fill="#103344"/>
<g font-family="DejaVu Sans, sans-serif" fill="#f3faf5">
<g fill="#89e0cc" font-weight="bold" font-size="21" letter-spacing="3">
<text x="64" y="70">BODIVE</text><text x="640" y="70">MONTHLY CLIENT PROFITABILITY</text></g>
<path d="M64 98H1136" stroke="#47717b"/>
<text x="60" y="185" font-size="50" font-weight="bold">What do three extra hours cost?</text>
<text x="64" y="236" font-size="26">Example with a fee of {value}, direct costs of {cost} and a target of {target} per hour</text>
<g font-size="24"><text x="64" y="326">Before · {billed+admin} hours</text><text x="64" y="409">After · {billed+admin+extra} hours</text></g>
<rect x="319" y="294" width="640" height="44" rx="8" fill="#94e8d0"/>
<rect x="319" y="377" width="{int(640*after/before)}" height="44" rx="8" fill="#ffc78c"/>
<g font-size="30" font-weight="bold"><text x="1000" y="326">{before} / h</text><text x="1000" y="409">{after} / h</text></g>
<rect x="64" y="483" width="1072" height="92" rx="16" fill="#e1f7ed"/>
<text x="94" y="540" font-size="25" fill="#103344">At renewal, a fee of {fee} (+{gap}) would restore {target} per hour at this workload.</text>
</g></svg>""".encode()


START = """BODIVE · RENTABILIDAD MENSUAL POR CLIENTE

Abre revisiones.html sin conexión. El ejemplo utiliza una única moneda ficticia.
Cambia las tres horas de revisiones a cero y compara la tarifa antes de renovar.
Con 600 de cuota y 60 de costes, 12 horas dan 45 por hora. Con 15 horas quedan
36 por hora. Para recuperar 45 con la misma carga, la cuota tendría que ser 735.
La diferencia de 135 es un objetivo de planificación. No es una deuda del cliente.
Escribe tu decisión e imprime si necesitas conservarla. No se guardan los datos.

En client-tracker.xlsx (en inglés) usa Example como referencia y Clients para
el mes. Billable hours incluye revisiones cobradas. Other hours incluye las
llamadas y revisiones sin cobrar. No cuentes ninguna hora dos veces. El margen
antes de gastos generales e impuestos no equivale al dinero cobrado.
La guía PDF, la imagen, el complemento y el proceso por lotes están en inglés.
Consulta README.txt para la instalación opcional. Trabaja sobre copias.
"""

ES = {
    'lang="en"': 'lang="es"',
    "Revision impact": "Coste de las revisiones",
    "CLIENT PROFITABILITY": "RENTABILIDAD POR CLIENTE",
    "What do revisions cost you?": "¿Cuánto te cuestan las revisiones?",
    "Check one client for one month. Replace the sample figures with your own.":
        "Analiza un cliente durante un mes. Sustituye las cifras del ejemplo por las tuyas.",
    "Monthly figures": "Datos del mes", "Restore example": "Restaurar ejemplo",
    "Value of work": "Valor del trabajo", "Direct costs": "Costes directos",
    "Billable hours": "Horas facturables", "Admin &amp; calls (h)": "Gestión y llamadas (h)",
    "Unbilled revisions (h)": "Revisiones sin cobrar (h)", "Target per hour": "Objetivo por hora",
    "Use one currency. Enter 0 for unused fields. Count each hour once. Include paid revisions in billable hours.":
        "Usa una moneda y escribe 0 si no hubo actividad. Cuenta cada hora una sola vez. Incluye las revisiones cobradas en las horas facturables.",
    "Contribution per hour": "Margen por hora",
    "Before unbilled revisions": "Antes de revisiones sin cobrar",
    ">Contribution<": ">Margen<", "Revision hours at target": "Revisiones al valor objetivo",
    "Gap to target": "Margen que falta", "Fee needed at target": "Cuota necesaria",
    "My next step at renewal": "Mi decisión para la renovación",
    "Set a revision limit or change the fee": "Limitar revisiones o cambiar la cuota",
    "Print or save PDF": "Imprimir o guardar PDF", "How to read these numbers": "Cómo interpretar las cifras",
    "Contribution is the value of the work less direct costs, before overhead and tax. Divide it by all hours to find your effective rate. The comparison holds the value and costs constant and removes unbilled revision time.":
        "El margen resta los costes directos al valor del trabajo, antes de gastos generales e impuestos. Divídelo por todas las horas. La comparación mantiene el valor y los costes y excluye las revisiones sin cobrar.",
    "The value of revision hours at your target is a planning estimate. The gap is the extra contribution needed to reach the target across all hours. The two numbers overlap. Do not add them together. The fee needed covers direct costs and your target for all hours, rounded up to the nearest cent. Other figures round ties to even. Printing includes your entries.":
        "El valor de las revisiones es una estimación. El margen que falta indica cuánto habría que añadir para llegar al objetivo. No sumes ambos. La cuota necesaria cubre costes y objetivo para todas las horas y se redondea al alza al céntimo. En las demás cifras los empates se redondean al par. La impresión incluye tus datos.",
    "Works offline. Entries are not saved.": "Funciona sin conexión. No guarda datos.",
    "Check all six numbers. Total hours and the target must be positive. Use up to two decimals.":
        "Revisa las seis cifras. Las horas totales y el objetivo deben ser positivos. Usa hasta dos decimales.",
    "Below target. Check the revision limit and fee before renewing.":
        "Por debajo del objetivo. Revisa la cuota y el límite de revisiones antes de renovar.",
    "Target met. Keep this month as a baseline for the next review.":
        "Objetivo alcanzado. Usa este mes como referencia para la próxima revisión.",
    "toLocaleString('en-US')+'.'": "toLocaleString('es-ES')+','",
}


def spanish():
    template = source().decode()
    for en, es in ES.items():
        if template.count(en) != 1:
            raise Refused("Revisar traducción de la calculadora")
        template = template.replace(en, es)
    return template.encode()


def extras(edition):
    files = {"bodive-rate.js": extension(), "demo.svg": demo()}
    if edition == "dual":
        files.update({"revisiones.html": spanish(), "INICIO.txt": START.encode()})
    return files
