import json
import re

from .discovery import recent
from .memory import Refused, now


def research(topic, connector=None):
    topic = " ".join(topic.split())
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]{1,59}", topic):
        raise Refused("Use a 2–60 character English topic with letters, spaces, digits or hyphens")
    evidence = (connector.search(topic) if connector else {
        "source": "Offline simulation", "incomplete": True, "observations": [],
    })
    return {"topic": topic, "collected_at": now().isoformat(), **evidence}


def cached(memory, topic):
    normalized = " ".join(topic.split()).casefold()
    with memory.transaction() as query:
        memory.require_running(query)
        for row in query("select dossier from opportunities order by created_at desc limit 50"):
            evidence = json.loads(row["dossier"]).get("evidence", {})
            if (evidence.get("source") == "GitHub REST repository search"
                    and evidence.get("topic", "").casefold() == normalized and recent(evidence)):
                return evidence
    return None
