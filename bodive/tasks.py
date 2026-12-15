"""Supervised department work on the existing transactional queue.

A claim assigns work. Only the original provider workflows can execute it.
"""
import json
import re
from datetime import timedelta
from uuid import uuid4

from . import local_queue
from .memory import BUDGET_CENTS, Refused, now

DEPARTMENTS = ("research", "studio", "review", "finance", "marketing", "trading", "gaming")
LEASE = timedelta(hours=2)
MAX_CLAIMED = 3
MAX_RECOVERIES = 2
ACTIVE = {"pending", "claimed", "failed"}
ELIGIBLE = {"internal", "approved", "claimed", "done"}


def _text(value, limit=240):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or not value.isprintable():
        raise Refused("Texto de tarea inválido")
    return " ".join(value.split())


def _tasks(query, jobs=None):
    if jobs is None:
        jobs = local_queue._jobs(query)
    tasks = {key: job for key, job in jobs.items() if job["kind"] == "director"}
    # A stop revokes outstanding leases even if the worker has since resumed.
    # The emergency path itself must never depend on replaying the queue.
    stop = query("select max(created_at) as last_stop from events where name='emergency_stop'").fetchone()["last_stop"]
    if stop:
        for task in tasks.values():
            if task["state"] == "claimed" and task["updated"] <= stop:
                task["lease_until"] = min(task["lease_until"], stop)
    return tasks


def _save(memory, query, task):
    if task.get("dispatch") and task["state"] in {"completed", "cancelled"}:
        from . import exchange
        exchange.finish(query, task)
    task["revision"] = task.get("revision", 0) + 1
    task["updated"] = now().isoformat()
    memory.audit(query, "local_queue_state", **task)


def _approval(query, identifier):
    row = query("select id,kind,status,blocked,expires_at,max_cents,digest,result,payload "
                "from approvals where id=?", identifier).fetchone()
    if row is None:
        raise Refused("Autorización desconocida")
    return row


def _authorization(query, task, timestamp):
    if not task["approval"]:
        return "internal", 0
    row = _approval(query, task["approval"])
    if row["digest"] != task["digest"] or row["blocked"]:
        return "blocked", 0
    status = row["status"]
    if status in {"pending", "approved"} and row["expires_at"] <= timestamp:
        return "expired", 0
    if status == "done" and json.loads(row["result"] or "{}").get("reference", "").startswith("void:"):
        return "void", 0
    return status, row["max_cents"] if status in {"approved", "claimed", "done"} else 0


def _view(query, tasks, task, timestamp):
    status, cents = _authorization(query, task, timestamp)
    waiting = [key for key in task["dependencies"] if tasks[key]["state"] != "completed"]
    expired = task["state"] == "claimed" and task["lease_until"] <= timestamp
    from . import strategy
    suspended = task["state"] == "pending" and strategy.cancelled(query, task)
    return {**task, "project_cancelled": suspended, "authorization": status, "authorized_cents": cents,
            "waiting_for": waiting, "interrupted": expired,
            "ready": task["state"] == "pending" and not waiting
            and not suspended and status in ELIGIBLE}


def add(memory, identifier, department, objective, priority, expected, dependencies=(), approval=None, *, binding=None):
    if (not isinstance(identifier, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", identifier)
            or department not in DEPARTMENTS or type(priority) is not int or not 0 <= priority <= 9
            or not isinstance(dependencies, (list, tuple)) or len(dependencies) > 20
            or not all(isinstance(key, str) for key in dependencies)
            or (approval is not None and (not isinstance(approval, str)
                                         or not re.fullmatch(r"[0-9a-f]{32}", approval)))):
        raise Refused("Identificador, departamento, impacto o referencias inválidos")
    spec = {"id": identifier, "kind": "director", "department": department,
            "objective": _text(objective), "priority": priority, "expected": _text(expected),
            "dependencies": sorted(set(dependencies)), "approval": approval}
    if binding is not None:
        spec["binding"] = binding
    elif identifier.startswith(("conversion-", "gaming-", "trade-", "studio-", "review-studio-", "audit-trading-", "audit-gaming-")):
        raise Refused("Identificador reservado a Marketing, Gaming, Trading, Studio o Review")
    with memory.transaction() as query:
        memory.require_running(query)
        jobs = local_queue._jobs(query)
        tasks = _tasks(query, jobs)
        timestamp = now().isoformat()
        if identifier in jobs:
            existing = jobs[identifier]
            if any(existing.get(key) != value for key, value in spec.items()):
                raise Refused("Conflicto de identificador")
            return _view(query, tasks, existing, timestamp)
        # Requiring existing predecessors makes cycles impossible.
        if any(key not in tasks or tasks[key]["state"] == "cancelled" for key in spec["dependencies"]):
            raise Refused("Dependencia inexistente o cancelada")
        for job in tasks.values():
            if approval and job["approval"] == approval:
                raise Refused("Autorización vinculada a otra tarea")
            if (job["state"] in ACTIVE and department == job["department"]
                    and spec["objective"].casefold() == job["objective"].casefold()):
                raise Refused("Objetivo activo duplicado")
        local_queue.check_capacity(jobs)
        task = {**spec, "state": "pending", "created": timestamp, "progress": 0,
                "attempts": 0, "failures": 0, "recoveries": 0, "evidence": None,
                "error": None, "lease_until": None, "claim_id": None, "digest": None}
        if approval:
            row = _approval(query, approval)
            if row["status"] not in {"pending", "approved"} or row["blocked"] or row["expires_at"] <= timestamp:
                raise Refused("Se requiere una propuesta vigente y sin consumir")
            if row["max_cents"]:
                payload = json.loads(row["payload"])
                if payload.get("department") and payload["department"] != department:
                    raise Refused("El departamento autorizado no coincide con la tarea")
            task.update(digest=row["digest"], operation=row["kind"], max_cents=row["max_cents"])
        if binding:
            from . import exchange
            task["dispatch"] = exchange.delegate(query, task)
        _save(memory, query, task)
        tasks[identifier] = task
        if approval and row["max_cents"] and row["status"] == "approved":
            # Recheck the new allocation while rollback can still remove the task.
            from .finance_limits import enforce
            enforce(memory, query, timestamp)
        return _view(query, tasks, task, timestamp)


def check_assignment(query, approval_id, timestamp):
    """Called under the same lock as the original one-shot authorization."""
    for task in _tasks(query).values():
        if task["approval"] == approval_id:
            if (task["state"] != "claimed" or task["lease_until"] <= timestamp
                    or _authorization(query, task, timestamp)[0] != "approved"):
                raise Refused("La tarea del Director requiere una asignación vigente")
            return


def recover(memory, query, jobs, timestamp):
    """Release leases only. Never replay a payment or a consumed authorization."""
    recovered = []
    for task in jobs.values():
        if task["state"] != "claimed" or task["lease_until"] > timestamp:
            continue
        exhausted = task["recoveries"] >= MAX_RECOVERIES
        task.update(state="failed" if exhausted else "pending",
                    recoveries=task["recoveries"] + int(not exhausted),
                    failures=task["failures"] + int(exhausted),
                    claim_id=None, lease_until=None, error="lease_limit" if exhausted else "interrupted")
        _save(memory, query, task)
        recovered.append(task)
    return recovered


def claim(memory, department=None, message_id=None, *, target=None):
    if department is not None and department not in DEPARTMENTS:
        raise Refused("Departamento inválido")
    with memory.transaction() as query:
        memory.require_running(query)
        tasks = _tasks(query)
        current = now()
        timestamp = current.isoformat()
        if message_id is not None:
            # A Telegram delivery may repeat if sending the reply failed before offset persistence.
            previous = query("select detail from events where id=?", "director-next-" + str(message_id)).fetchone()
            if previous:
                key = json.loads(previous["detail"])["task"]
                return _view(query, tasks, tasks[key], timestamp) if key else None
        candidates = []
        recover(memory, query, tasks, timestamp)
        capacity = sum(t["state"] == "claimed" for t in tasks.values()) < MAX_CLAIMED
        for task in tasks.values():
            if not capacity or (target is not None and task["id"] != target):
                continue
            if (department is None or task["department"] == department) and task["state"] == "pending":
                if _view(query, tasks, task, timestamp)["ready"]:
                    candidates.append(task)
        task = min(candidates, key=lambda item: (-item["priority"], item["created"], item["id"]),
                   default=None)
        if message_id is not None:
            query("insert into events values (?, ?, ?, ?)", "director-next-" + str(message_id),
                  timestamp, "director_next", json.dumps({"task": task["id"] if task else None}))
        if task is None:
            return None
        if task.get("dispatch"):
            from . import exchange
            exchange.validate(query, task)
        task.update(state="claimed", attempts=task["attempts"] + 1, claim_id=uuid4().hex,
                    lease_until=(current + LEASE).isoformat())
        _save(memory, query, task)
        return _view(query, tasks, task, timestamp)


def update(memory, identifier, claim_id, action, value):
    with memory.transaction() as query:
        memory.require_running(query)
        tasks = _tasks(query)
        task = tasks.get(identifier)
        current = now()
        timestamp = current.isoformat()
        if (not task or task["state"] != "claimed" or task["claim_id"] != claim_id
                or task["lease_until"] <= timestamp):
            raise Refused("Asignación inexistente o caducada")
        status, _ = _authorization(query, task, timestamp)
        if action == "progress":
            if status not in ELIGIBLE:
                raise Refused("Autorización no vigente")
            if type(value) is not int or not task["progress"] < value < 100:
                raise Refused("El progreso debe avanzar hasta un máximo de 99")
            task.update(progress=value, lease_until=(current + LEASE).isoformat())
        elif action == "done":
            if task.get("binding", {}).get("role") == "gaming":
                from .review import _get
                if value != task["binding"]["verdict"] or not _get(query, "gaming_proposal", value):
                    raise Refused("Se requiere la propuesta vinculada de Gaming")
            if task.get("binding", {}).get("role") == "trading":
                from .trading import _positions
                if value != task["binding"]["quote"] or value not in _positions(query):
                    raise Refused("Solo la entrada simulada permite completar Trading")
            if task.get("binding", {}).get("role") == "review":
                from .review import _latest
                result = _latest(query, identifier)
                if not result or result["id"] != value:
                    raise Refused("Solo Review puede cerrar el dictamen")
            if task.get("binding", {}).get("role") == "studio":
                if not query("select id from events where id=? and name='studio_version'",
                             "version-" + identifier).fetchone():
                    raise Refused("Solo el paquete probado permite cerrar la fabricación")
            if status not in {"internal", "done"}:
                raise Refused("Falta conciliar la operación autorizada")
            task.update(state="completed", progress=100, evidence=_text(value, 500), error=None)
        elif action == "fail":
            task.update(state="failed", error=_text(value), failures=task["failures"] + 1)
        else:
            raise Refused("Acción inválida")
        if action != "progress":
            task.update(claim_id=None, lease_until=None)
        _save(memory, query, task)
        result = _view(query, tasks, task, timestamp)
        if action == "done":
            result["unlocked"] = [
                {"id": other["id"], "department": other["department"]}
                for other in sorted(tasks.values(), key=lambda job: -job["priority"])
                if other["state"] == "pending" and identifier in other["dependencies"]
                and _view(query, tasks, other, timestamp)["ready"]
            ]
        return result


def manage(memory, identifier, action):
    with memory.transaction() as query:
        memory.require_running(query)
        tasks = _tasks(query)
        task = tasks.get(identifier)
        if not task or task["state"] not in ACTIVE:
            raise Refused("Tarea inactiva o desconocida")
        timestamp = now().isoformat()
        status, _ = _authorization(query, task, timestamp)
        if action == "retry" and task["state"] == "failed":
            if status not in ELIGIBLE:
                raise Refused("Revisar la autorización antes de recuperar")
            task["state"] = "pending"
        elif action == "cancel":
            if task.get("binding", {}).get("role") == "review":
                raise Refused("Se conserva la entrega para Review")
            if status in {"claimed", "done"} or (
                    status == "blocked" and _approval(query, task["approval"])["status"] == "claimed"):
                raise Refused("Concilia la operación consumida")
            if task["approval"]:
                changed = query("update approvals set status='cancelled' where id=? and status in ('pending','approved')",
                                task["approval"]).rowcount
                if changed:
                    memory.audit(query, "director_cancelled_approval", id=task["approval"])
            task.update(state="cancelled", claim_id=None, lease_until=None)
        else:
            raise Refused("Transición inválida")
        _save(memory, query, task)
        return _view(query, tasks, task, timestamp)


def report(memory, identifier=None):
    with memory.transaction() as query:
        tasks = _tasks(query)
        timestamp = now().isoformat()
        stopped = bool(query("select stopped from control where id=1").fetchone()["stopped"])
        if identifier is not None:
            if identifier not in tasks:
                raise Refused("Tarea desconocida")
            view = _view(query, tasks, tasks[identifier], timestamp)
            return {**view, "ready": view["ready"] and not stopped, "stopped": stopped}
        committed = memory.reserved(query, timestamp)
        departments = {name: dict(total=0, completed=0, failures=0, recoveries=0)
                       for name in DEPARTMENTS}
        active = []
        for task in tasks.values():
            stats = departments[task["department"]]
            stats["total"] += 1
            stats["completed"] += int(task["state"] == "completed")
            stats["failures"] += task["failures"]
            stats["recoveries"] += task["recoveries"]
            if task["state"] in ACTIVE:
                view = _view(query, tasks, task, timestamp)
                view["ready"] = view["ready"] and not stopped
                active.append({key: view[key] for key in (
                    "id", "department", "priority", "state", "progress", "ready", "waiting_for",
                    "authorization", "authorized_cents", "interrupted", "project_cancelled")})
        return {"stopped": stopped,
                "budget_cents": BUDGET_CENTS, "committed_cents": committed,
                "available_cents": BUDGET_CENTS - committed, "departments": departments,
                "active": sorted(active, key=lambda job: -job["priority"])}
