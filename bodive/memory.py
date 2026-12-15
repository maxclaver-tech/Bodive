"""Transactional memory, audit log, and approvals for both storage backends."""

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

BUDGET_CENTS = 10_000
RESEARCH_LIMITS = {"market": 30, "catalog": 20, "daily": 4}
MANUAL_KINDS = {"publish", "advertise", "expense"}
STORE_VISIBILITY = "gumroad_visibility"
STORE_DASHBOARD = "gumroad_dashboard"
ORGANIC_PLACEMENT = "organic_placement"


class Refused(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def now():
    return datetime.now(UTC)


class Memory:
    def __init__(self, mode, location):
        self.mode = mode
        self.location = location

    @contextmanager
    def transaction(self):
        if self.mode == "live":
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(
                self.location, row_factory=dict_row,
                connect_timeout=8, sslmode="verify-full",
            )
        else:
            path = Path(self.location)
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("pragma foreign_keys=on")
            conn.executescript(Path(__file__).with_name("schema.sql").read_text())

        def query(sql, *args):
            return conn.execute(sql.replace("?", "%s") if self.mode == "live" else sql, args)

        try:
            with conn:
                if self.mode == "live":
                    query("set local search_path = bodive")
                    query("set local statement_timeout = '10s'")
                # Serialize all budget, approval, and stop changes across runners.
                query("update control set stopped=stopped where id=1")
                yield query
        finally:
            conn.close()

    @contextmanager
    def poll_lock(self):
        # A session-level PostgreSQL lock spans network I/O without holding the
        # budget transaction open. All live polling entry points use this lock.
        if self.mode != "live":
            yield True
            return
        import psycopg
        with psycopg.connect(self.location, autocommit=True, connect_timeout=8,
                             sslmode="verify-full") as conn:
            acquired = conn.execute("select pg_try_advisory_lock(183520114, 91731)").fetchone()[0]
            try:
                yield acquired
            finally:
                if acquired:
                    conn.execute("select pg_advisory_unlock(183520114, 91731)")

    def audit(self, query, name, **detail):
        query("insert into events values (?, ?, ?, ?)", uuid4().hex, now().isoformat(),
              name, canonical(detail))

    def require_running(self, query):
        if query("select stopped from control where id=1").fetchone()["stopped"]:
            raise Refused("Emergency stop is active")

    def check_running(self):
        with self.transaction() as query:
            self.require_running(query)

    def stop(self, actor):
        with self.transaction() as query:
            query("update control set stopped=1 where id=1")
            query("update approvals set status='cancelled' where status in ('pending','approved')")
            query("update approvals set blocked=1 where status='claimed'")
            self.audit(query, "emergency_stop", actor=actor)
            self.audit(query, "daily_discovery_setting", enabled=False)

    def resume(self):
        with self.transaction() as query:
            query("update control set stopped=0 where id=1")
            self.audit(query, "resume", actor="operator")

    def _research_counts(self, query):
        since = now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        counts = dict.fromkeys(RESEARCH_LIMITS, 0)
        for row in query("select detail from events where name='research_started' and created_at>=?", since):
            # Legacy events were undifferentiated; preserve them against market quota.
            kind = json.loads(row["detail"]).get("category", "market")
            if kind not in counts:
                kind = "market"
            counts[kind] += 1
        return counts

    def _research_limits(self, query):
        row = query("select detail from events where name='research_limits' "
                    "order by created_at desc,id desc limit 1").fetchone()
        return json.loads(row["detail"])["limits"] if row else RESEARCH_LIMITS

    def set_research_limits(self, limits):
        if (not isinstance(limits, dict) or set(limits) != set(RESEARCH_LIMITS)
                or any(type(n) is not int or not 0 <= n <= RESEARCH_LIMITS[k]
                       for k, n in limits.items())):
            raise Refused("Máximos diarios de consultas gratuitas 30, 20 y 4")
        with self.transaction() as query:
            self.require_running(query)
            if self._research_limits(query) != limits:
                self.audit(query, "research_limits", limits=limits)

    def research_status(self):
        with self.transaction() as query:
            counts = self._research_counts(query)
            limits = self._research_limits(query)
            return {kind: {"used": counts[kind], "limit": limit,
                           "remaining": max(0, limit-counts[kind])}
                    for kind, limit in limits.items()}

    def research_slot(self, category="market", count=1):
        if category not in RESEARCH_LIMITS or type(count) is not int or not 1<=count<=4:
            raise Refused("Categoría o número de consultas no válido")
        with self.transaction() as query:
            self.require_running(query)
            counts = self._research_counts(query)
            limit = self._research_limits(query)[category]
            if counts[category] + count > limit:
                raise Refused(f"Cuota diaria UTC agotada: {category} ({counts[category]}/{limit}). /quota")
            for _ in range(count):
                self.audit(query, "research_started", category=category)

    def operation_failed(self, identifier, error_type):
        with self.transaction() as query:
            self.audit(query, "operation_failed", id=identifier, error_type=error_type)

    def save(self, dossier):
        identifier = uuid4().hex
        with self.transaction() as query:
            self.require_running(query)
            query("insert into opportunities values (?, ?, ?)",
                  identifier, now().isoformat(), canonical(dossier))
            self.audit(query, "dossier_saved", id=identifier)
        return identifier

    def load(self, identifier):
        with self.transaction() as query:
            row = query("select dossier from opportunities where id=?", identifier).fetchone()
            if row is None:
                raise Refused("Unknown dossier")
            return json.loads(row["dossier"])

    def propose(self, kind, payload, cents):
        if (kind not in MANUAL_KINDS | {"claude"} or type(cents) is not int
                or not 0 <= cents <= BUDGET_CENTS
                or (kind in {"claude", "expense"} and cents == 0)
                or (kind == "publish" and cents != 0)):
            raise Refused("Invalid operation or EUR commitment")
        identifier = uuid4().hex
        encoded = canonical(payload)
        digest = hashlib.sha256(canonical([identifier, kind, cents, payload]).encode()).hexdigest()
        timestamp = now()
        with self.transaction() as query:
            self.require_running(query)
            query("""insert into approvals
                  (id,kind,payload,digest,created_at,expires_at,max_cents,status)
                  values (?,?,?,?,?,?,?,'pending')""",
                  identifier, kind, encoded, digest, timestamp.isoformat(),
                  (timestamp + timedelta(hours=24)).isoformat(), cents)
            self.audit(query, "approval_requested", id=identifier, kind=kind, cents=cents)
        return self.get(identifier)

    def get(self, identifier):
        with self.transaction() as query:
            row = query("select * from approvals where id=?", identifier).fetchone()
            if row is None:
                raise Refused("Unknown approval")
            return dict(row)

    def decide(self, identifier, digest, approve, actor):
        if self.mode == "live" and not actor.startswith("telegram:"):
            raise Refused("Live decisions require Telegram")
        with self.transaction() as query:
            self.require_running(query)
            timestamp = now().isoformat()
            row = query("select * from approvals where id=? and digest=? and status='pending' "
                        "and expires_at>?", identifier, digest, timestamp).fetchone()
            if row is None:
                raise Refused("Unknown, expired or already decided approval")
            verdict = "approved" if approve else "rejected"
            query("update approvals set status=?, decided_by=? where id=?", verdict, actor, identifier)
            if approve and row["max_cents"]:
                from .finance_limits import enforce
                enforce(self, query, timestamp)
            self.audit(query, verdict, id=identifier, actor=actor)

    def reserved(self, query, timestamp):
        from .finance_limits import policy
        return policy(query)["protected_cents"] + query("""select coalesce(sum(max_cents),0) as total from approvals
                     where status='claimed' or (status='approved' and expires_at>?)""",
                     timestamp).fetchone()["total"] + query(
            "select coalesce(sum(cents),0) as total from ledger where kind='expense'"
        ).fetchone()["total"]

    def claim(self, identifier, kinds, *, store_visibility=False, store_dashboard=False):
        with self.transaction() as query:
            self.require_running(query)
            timestamp = now()
            row = query("select * from approvals where id=? and status='approved' and expires_at>?",
                        identifier, timestamp.isoformat()).fetchone()
            if row is None or row["kind"] not in kinds:
                raise Refused("Operation lacks a current approval of the required type")
            if row["max_cents"]:
                from .finance_limits import enforce
                enforce(self, query, timestamp.isoformat())
            from .tasks import check_assignment
            check_assignment(query, identifier, timestamp.isoformat())
            payload = json.loads(row["payload"])
            if payload.get("purpose") == ORGANIC_PLACEMENT:
                raise Refused("Usa /marketing handoff para revalidar Review y la ficha")
            is_store_visibility = row["kind"] == "publish" and payload.get("purpose") == STORE_VISIBILITY
            if store_visibility != is_store_visibility:
                raise Refused("Use the Gumroad visibility execution command for this approval")
            is_store_dashboard = row["kind"] == "publish" and payload.get("purpose") == STORE_DASHBOARD
            if store_dashboard != is_store_dashboard:
                raise Refused("Usa /storehandoff para esta operación de Gumroad")
            if is_store_dashboard or is_store_visibility:
                from .review_operations import guard_store
                guard_store(query, payload)
            if row["kind"] == "publish" and not (is_store_visibility or is_store_dashboard) and (
                self.mode == "live" or payload.get("purpose") == "manual_publication_review"
            ):
                raise Refused("Use artifact-handoff with the exact reviewed file")
            if row["kind"] == "claude":
                since = timestamp.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
                counts = query("""select count(*) as lifetime,
                               count(case when claimed_at>=? then 1 end) as today
                               from approvals where kind='claude' and claimed_at is not null""",
                               since).fetchone()
                if counts["today"] >= 3 or counts["lifetime"] >= 20:
                    raise Refused("Claude request quota reached")
            query("update approvals set status='claimed', claimed_at=? where id=?",
                  timestamp.isoformat(), identifier)
            self.audit(query, "operation_claimed", id=identifier)
            return payload

    def check_claim(self, identifier, kinds):
        with self.transaction() as query:
            self.require_running(query)
            row = query("select kind,expires_at from approvals where id=? and status='claimed' "
                        "and blocked=0", identifier).fetchone()
            if row is None or row["kind"] not in kinds or row["expires_at"] <= now().isoformat():
                raise Refused("Claim is inactive or expired")

    def record_draft(self, identifier, draft):
        with self.transaction() as query:
            count = query("update approvals set result=? where id=? and kind='claude' "
                          "and status='claimed' and result is null", canonical(draft), identifier).rowcount
            if count != 1:
                raise Refused("Draft could not be attached to the claim")
            self.audit(query, "claude_draft_saved", id=identifier)

    def daily_setting(self, enabled):
        with self.transaction() as query:
            if enabled:
                self.require_running(query)
            self.audit(query, "daily_discovery_setting", enabled=bool(enabled))

    def daily_status(self):
        with self.transaction() as query:
            setting = query("select detail from events where name='daily_discovery_setting' "
                            "order by created_at desc limit 1").fetchone()
            last = query("select created_at from events where name='daily_discovery_started' "
                         "order by created_at desc limit 1").fetchone()
            return {"enabled":bool(setting and json.loads(setting["detail"])["enabled"]),
                    "last_attempt":last["created_at"] if last else None}

    def claim_daily_discovery(self):
        with self.transaction() as query:
            if query("select stopped from control where id=1").fetchone()["stopped"]:
                return False
            setting = query("select detail from events where name='daily_discovery_setting' "
                            "order by created_at desc limit 1").fetchone()
            if not setting or not json.loads(setting["detail"])["enabled"]:
                return False
            cutoff = (now()-timedelta(hours=24)).isoformat()
            if query("select id from events where name='daily_discovery_started' and created_at>? "
                     "limit 1", cutoff).fetchone():
                return False
            if not self._research_limits(query)["daily"]:
                return False
            # Reserve the attempt before network I/O; no retry after a crash.
            self.audit(query, "daily_discovery_started")
            return True

    def daily_outcome(self, status, identifier=None):
        with self.transaction() as query:
            self.audit(query, "daily_discovery_outcome", status=status, discovery_id=identifier)

    def record_discovery(self, snapshot):
        identifier = uuid4().hex
        with self.transaction() as query:
            self.require_running(query)
            self.audit(query, "discovery_snapshot", discovery_id=identifier, snapshot=snapshot)
        return identifier

    def get_discovery(self, identifier=None):
        with self.transaction() as query:
            for row in query("select detail from events where name='discovery_snapshot' order by created_at desc"):
                detail = json.loads(row["detail"])
                if identifier is None or detail.get("discovery_id")==identifier:
                    return detail
        return None

    def propose_validation(self, payload):
        identifier = uuid4().hex
        digest = hashlib.sha256(canonical([identifier,payload]).encode()).hexdigest()
        with self.transaction() as query:
            self.require_running(query)
            self.audit(query,"validation_proposed",proposal_id=identifier,digest=digest,payload=payload,
                       expires_at=(now()+timedelta(hours=24)).isoformat())
        return identifier

    def _validation(self, query, identifier):
        proposal = None
        verdict = None
        for row in query("select name,detail from events where name in "
                         "('validation_proposed','validation_decided') order by created_at"):
            detail = json.loads(row["detail"])
            if detail.get("proposal_id") != identifier:
                continue
            if row["name"]=="validation_proposed":
                proposal=detail
            else:
                verdict=detail["verdict"]
        if proposal is None:
            raise Refused("Propuesta de validación desconocida")
        return {**proposal,"status":verdict or ("expired" if proposal["expires_at"]<=now().isoformat() else "pending")}

    def validation(self, identifier):
        with self.transaction() as query:
            return self._validation(query,identifier)

    def decide_validation(self, identifier, digest, approve, actor):
        if self.mode=="live" and not actor.startswith("telegram:"):
            raise Refused("Live decisions require Telegram")
        with self.transaction() as query:
            self.require_running(query)
            row=self._validation(query,identifier)
            if row["status"]!="pending" or row["digest"]!=digest:
                raise Refused("Propuesta caducada, decidida o incorrecta")
            self.audit(query,"validation_decided",proposal_id=identifier,
                       verdict="accepted" if approve else "rejected",actor=actor)

    def record_validation_feedback(self, identifier, participants, interested, note, actor):
        with self.transaction() as query:
            self.require_running(query)
            row=self._validation(query,identifier)
            if row["status"]!="accepted":
                raise Refused("Se requiere plan aceptado")
            self.audit(query,"validation_feedback",proposal_id=identifier,participants=participants,
                       interested=interested,note=note,actor=actor)

    def validation_feedback(self, identifier):
        with self.transaction() as query:
            self._validation(query,identifier)
            for row in query("select detail from events where name='validation_feedback' order by created_at desc"):
                detail=json.loads(row["detail"])
                if detail["proposal_id"]==identifier:
                    return detail
        return None

    def portfolio(self):
        with self.transaction() as query:
            return [{"id":row["id"],"topic":json.loads(row["dossier"])["evidence"]["topic"]}
                    for row in query("select id,dossier from opportunities order by created_at desc limit 20")]

    def record_competition(self, identifier, result):
        with self.transaction() as query:
            self.require_running(query)
            if query("select id from opportunities where id=?", identifier).fetchone() is None:
                raise Refused("Unknown dossier")
            self.audit(query, "competition_snapshot", dossier_id=identifier, snapshot=result)

    def latest_competition(self, identifier, source):
        with self.transaction() as query:
            for row in query("select detail from events where name='competition_snapshot' order by created_at desc"):
                detail = json.loads(row["detail"])
                if detail.get("dossier_id")==identifier and detail["snapshot"]["source"]==source:
                    return detail["snapshot"]
        return None

    def record_community(self, identifier, result):
        with self.transaction() as query:
            self.require_running(query)
            if query("select id from opportunities where id=?", identifier).fetchone() is None:
                raise Refused("Unknown dossier")
            self.audit(query, "community_snapshot", dossier_id=identifier, snapshot=result)

    def latest_community(self, identifier):
        with self.transaction() as query:
            for row in query("select detail from events where name='community_snapshot' order by created_at desc"):
                detail = json.loads(row["detail"])
                if detail.get("dossier_id")==identifier:
                    return detail["snapshot"]
        return None

    def market_observation(self, identifier, kind, url, note, actor):
        from .market import observation
        if self.mode == "live" and not actor.startswith("telegram:"):
            raise Refused("Live market observations require Telegram")
        item = observation(kind, url, note)
        with self.transaction() as query:
            self.require_running(query)
            if query("select id from opportunities where id=?", identifier).fetchone() is None:
                raise Refused("Unknown dossier")
            self.audit(query, "market_observation", dossier_id=identifier, observation=item, actor=actor)

    def market_observations(self, identifier):
        with self.transaction() as query:
            return [detail["observation"] for row in query(
                "select detail from events where name='market_observation' order by created_at")
                    if (detail := json.loads(row["detail"])).get("dossier_id")==identifier]

    def pending_costs(self):
        with self.transaction() as query:
            return [dict(row) for row in query(
                "select id,kind,max_cents,claimed_at,result from approvals "
                "where status='claimed' order by claimed_at limit 50")]

    def hosting_cost(self, cents, reference, actor):
        # Record an already incurred invoice, not a new purchase. Do not hide
        # an actual expense even if it takes the budget over its ceiling.
        if (type(cents) is not int or not 1 <= cents <= BUDGET_CENTS
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", reference)):
            raise Refused("Importe o referencia de alojamiento no válido")
        if self.mode == "live" and not actor.startswith("telegram:"):
            raise Refused("Live accounting requires Telegram")
        with self.transaction() as query:
            self.ledger_entry(query, "hosting:"+reference, "expense", cents, None)
            self.audit(query, "hosting_recorded", cents=cents, reference=reference, actor=actor)
            if self.reserved(query, now().isoformat()) > BUDGET_CENTS:
                query("update control set stopped=1 where id=1")
                query("update approvals set status='cancelled' where status in ('pending','approved')")
                query("update approvals set blocked=1 where status='claimed'")
                self.audit(query, "emergency_stop", actor=actor, reason="budget_exceeded")

    def store_query_slot(self):
        with self.transaction() as query:
            self.require_running(query)
            since=now().replace(hour=0,minute=0,second=0,microsecond=0).isoformat()
            count=query("select count(*) as total from events where name='store_query_started' and created_at>=?",since).fetchone()["total"]
            if count>=12:
                raise Refused("Cuota Gumroad agotada (12 consultas/día UTC)")
            self.audit(query,"store_query_started")

    def record_product_receipt(self, identifier, gross, deductions, reference, actor):
        if self.mode == "live":
            raise Refused("Recibo sin verificar. Usa /finance observe y /finance settle")
        with self.transaction() as query:
            self.require_running(query)
            self._post_receipt(query, identifier, gross, deductions, reference, actor)

    def _post_receipt(self, query, identifier, gross, deductions, reference, actor):
        if (type(gross) is not int or type(deductions) is not int
                or not 1<=gross<=100000000 or not 0<=deductions<=gross
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}",reference)):
            raise Refused("Recibo o importes incorrectos")
        reference="sale:"+reference
        if query("select id from opportunities where id=?",identifier).fetchone() is None:
            raise Refused("Unknown dossier")
        self.ledger_entry(query,reference,"income",gross-deductions,None)
        self.audit(query,"product_receipt",dossier_id=identifier,reference=reference,
                   gross=gross,deductions=deductions,net=gross-deductions,actor=actor)

    def _refunds(self, query, dossier=None):
        rows = query("select detail from events where name='finance_refund'")
        return sum(item["cents"] for item in (json.loads(row["detail"]) for row in rows)
                   if dossier is None or item["dossier_id"] == dossier)

    def product_receipts(self, identifier):
        with self.transaction() as query:
            if query("select id from opportunities where id=?",identifier).fetchone() is None:
                raise Refused("Unknown dossier")
            totals={"gross":0,"deductions":0,"net":0,"receipts":0}
            live = getattr(self, "mode", None) == "live"
            if live:
                verified = {json.loads(r["detail"])["reference"] for r in query(
                    "select detail from events where name='finance_settled'")}
            for row in query("select detail from events where name='product_receipt'"):
                item=json.loads(row["detail"])
                if item["dossier_id"]==identifier and (not live or item["reference"] in verified):
                    for key in ("gross","deductions","net"):
                        totals[key]+=item[key]
                    totals["receipts"]+=1
            totals["refunds"] = self._refunds(query, identifier)
            totals["net"] -= totals["refunds"]
            return totals

    def product_report(self, identifier):
        with self.transaction() as query:
            row = query("select dossier from opportunities where id=?", identifier).fetchone()
            if row is None:
                raise Refused("Unknown dossier")
            dossier = json.loads(row["dossier"])
            costs = 0
            held = 0
            completed = set()
            timestamp = now().isoformat()
            for item in query("select a.*, l.cents as actual_cents from approvals a "
                              "left join ledger l on a.id=l.approval_id and l.kind='expense'"):
                payload = json.loads(item["payload"])
                if payload.get("dossier_id") != identifier:
                    continue
                costs += item["actual_cents"] or 0
                if item["status"] == "claimed" or (item["status"] == "approved" and item["expires_at"] > timestamp):
                    held += item["max_cents"]
                result = json.loads(item["result"] or "{}")
                if (item["kind"] == "claude" and not item["blocked"]
                        and result.get("stop_reason") == "end_turn"
                        and type(payload.get("chapter")) is int):
                    completed.add(payload["chapter"])
            return {"topic": dossier["evidence"]["topic"], "cost_cents":costs,
                    "reserved_cents":held, "completed_chapters":sorted(completed)}

    def finish(self, identifier, cents, reference, actor=None, *, manual_cost=False, dashboard_checked=False,
               marketing_checked=False):
        with self.transaction() as query:
            row = query("select * from approvals where id=? and status='claimed'", identifier).fetchone()
            if row is None or type(cents) is not int or not 0 <= cents <= row["max_cents"]:
                raise Refused("Unknown claim or cost exceeds approved amount")
            if row["kind"] == "publish" and not reference.startswith(("https://", "void:")):
                raise Refused("Use the published URL or a void reference after confirming no publication")
            if (row["kind"] == "publish" and json.loads(row["payload"]).get("purpose") == STORE_DASHBOARD
                    and not dashboard_checked and not reference.startswith("void:")):
                raise Refused("Usa /storecheck para comprobar la operación de panel")
            if (row["kind"] == "publish" and json.loads(row["payload"]).get("purpose") == ORGANIC_PLACEMENT
                    and not marketing_checked and not reference.startswith("void:")):
                raise Refused("Usa /marketing posted para registrar la publicación")
            if self.mode == "live" and row["kind"] == "claude":
                from .settlements import operator
                operator(self, actor or "")
            if manual_cost:
                from .settlements import operator
                operator(self, actor or "")
                if row["kind"] not in {"expense", "advertise"}:
                    raise Refused("Solo costes manuales autorizados")
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", reference):
                    raise Refused("Justificante inválido")
            elif actor is not None:
                if self.mode == "live" and not actor.startswith("telegram:"):
                    raise Refused("Live accounting requires Telegram")
                if row["kind"] != "claude":
                    raise Refused("Telegram reconciliation is limited to Claude")
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", reference):
                    raise Refused("Invalid receipt reference")
                reference = "claude:" + reference
            if cents or actor is not None:
                self.ledger_entry(query, reference, "expense", cents, identifier)
            query("update approvals set status='done', result=coalesce(result,?) where id=?",
                  canonical({"reference": reference}), identifier)
            self.audit(query, "operation_completed", id=identifier, cents=cents, reference=reference, actor=actor or "cli")

    def ledger_entry(self, query, reference, kind, cents, identifier):
        if kind == "expense":
            # The same invoice cannot be entered through both legacy and typed commands.
            raw = reference.removeprefix("hosting:").removeprefix("claude:")
            if query("select 1 from events where id=?", "finance_proof-"+raw).fetchone():
                raise Refused("Justificante ya utilizado por Finance")
            if query("select 1 from ledger where kind='expense' and reference in (?,?,?)",
                     raw, "hosting:"+raw, "claude:"+raw).fetchone():
                raise Refused("Reference already recorded")
        count = query("insert into ledger values (?, ?, ?, ?, ?) on conflict (reference) do nothing",
                      reference, kind, cents, identifier, now().isoformat()).rowcount
        if count != 1:
            raise Refused("Reference already recorded")

    def income(self, cents, reference):
        if self.mode == "live":
            raise Refused("Los cobros reales requieren conciliación en Finance")
        if type(cents) is not int or cents <= 0:
            raise Refused("Income must be positive")
        with self.transaction() as query:
            self.ledger_entry(query, reference, "income", cents, None)
            self.audit(query, "income_recorded", reference=reference, cents=cents)

    def report(self):
        if getattr(self, "mode", None) == "live":
            from .finance import report
            data = report(self)
            cash, budget = data["company"], data["budget"]
            return dict(budget_cents=BUDGET_CENTS, income_cents=cash["net_receipts_cents"],
                        expenses_cents=cash["expenses_cents"], profit_cents=cash["profit_cents"],
                        committed_cents=BUDGET_CENTS-budget["available_cents"],
                        available_cents=budget["available_cents"])
        with self.transaction() as query:
            totals = {row["kind"]: row["total"] for row in query(
                "select kind, sum(cents) as total from ledger group by kind")}
            income = totals.get("income", 0) - self._refunds(query)
            expense = totals.get("expense", 0)
            reserved = self.reserved(query, now().isoformat())
            return {"budget_cents": BUDGET_CENTS, "income_cents": income,
                    "expenses_cents": expense, "profit_cents": income - expense,
                    "committed_cents": reserved, "available_cents": BUDGET_CENTS - reserved}

    def offset(self, next_offset=None):
        with self.transaction() as query:
            if next_offset is not None:
                query("update control set telegram_offset=? where id=1 and telegram_offset<?",
                      next_offset, next_offset)
            return query("select telegram_offset from control where id=1").fetchone()["telegram_offset"]

    def events(self):
        with self.transaction() as query:
            return [dict(row) for row in query("select * from events where name != 'studio_archive' order by created_at desc limit 50")]

class BoundMemory(Memory):
    """Reuse the caller's lock and transaction for related local operations only."""
    def __init__(self, query):
        self._query = query

    def transaction(self):
        return nullcontext(self._query)
