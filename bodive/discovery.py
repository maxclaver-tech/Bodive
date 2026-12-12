"""Explore a small fixed candidate pool; evidence ranks investigation, not profit."""
from datetime import timedelta

from . import community
from .memory import Refused, now

CANDIDATES = (
    ("Freelancer client onboarding", "Client onboarding toolkit"),
    ("Project management templates", "Project planning workbook"),
    ("Personal budgeting", "Personal budget spreadsheet"),
    ("Job interview preparation", "Interview preparation workbook"),
)


# Existing product families, each tied to a specific testable consumer problem.
REASONS = {
    "Freelancer client onboarding": "Evitar que falten requisitos al iniciar un encargo",
    "Project management templates": "Detectar desviaciones en proyectos de clientes",
    "Personal budgeting": "Comparar gastos reales con el presupuesto mensual",
    "Job interview preparation": "Organizar ejemplos y ensayar respuestas para una entrevista",
}


def discover(memory, http, category="market"):
    memory.check_running()
    candidates = CANDIDATES
    if category == "daily":
        # Rotate the sample if Director has assigned less than the full batch.
        size = memory.research_status()["daily"]["remaining"]
        if not size:
            raise Refused("Sin cuota diaria")
        start = now().date().toordinal() % len(CANDIDATES) if size < len(CANDIDATES) else 0
        candidates = (CANDIDATES + CANDIDATES)[start:start+size]
    rows = []
    # Reserve the complete batch atomically; avoid half-finished searches at quota limit.
    memory.research_slot(category, len(candidates))
    for topic, product in candidates:
        memory.check_running()
        try:
            snapshot = community.search(http, topic)
        except Refused:
            rows.append({"topic":topic,"product":product,"status":"unavailable","signals":[]})
            continue
        hits = snapshot["observations"]
        clusters = community.problems(hits)
        rows.append({"topic":topic,"product":product,"status":"sampled","signals":hits,
                     "justification":REASONS[topic], "potential_problems":clusters,
                     "recurring":any(len(urls) >= 2 for urls in clusters.values()),
                     "discussion_count":len(hits),
                     "comment_count":sum(h["comments"] for h in hits)})
    # Incomplete and empty results are distinct. Neither implies no market.
    rows.sort(key=lambda r:(r["status"]=="sampled",r.get("recurring",False),r.get("discussion_count",0),
                           r.get("comment_count",0)),reverse=True)
    return {"collected_at":now().isoformat(),"source":"Hacker News / Algolia",
            "candidates":rows,"interpretation":"Prioridad de revisión por señales de conversación, no demanda ni rentabilidad verificadas."}


def candidate(snapshot, number):
    if not snapshot or type(number) is not int or not 1<=number<=len(snapshot["candidates"]):
        raise Refused("Selecciona un candidato de una búsqueda guardada")
    row = snapshot["candidates"][number-1]
    if row["status"]!="sampled":
        raise Refused("La búsqueda de este candidato no está disponible")
    return row

def recent(snapshot, topic=None):
    if not snapshot or (topic and snapshot.get("query", "").casefold() != topic.casefold()):
        return False
    current = now()
    return (current-timedelta(hours=24)).isoformat() < snapshot.get("collected_at", "") <= current.isoformat()


def manual(memory, http):
    memory.check_running()
    prior = memory.get_discovery()
    if prior and recent(prior["snapshot"]) and len(prior["snapshot"]["candidates"]) == len(CANDIDATES):
        return prior["discovery_id"], prior["snapshot"]
    snapshot = discover(memory, http)
    return memory.record_discovery(snapshot), snapshot
