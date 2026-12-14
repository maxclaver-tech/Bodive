from . import analyst, commercial, creator, researcher


def plan(memory, topic, price, unit_cost, fixed_cost, research_source=None):
    memory.check_running()
    evidence = None
    if research_source and memory.mode == "live":
        evidence = researcher.cached(memory, topic)
    if evidence is None:
        if research_source:
            memory.research_slot()
        evidence = researcher.research(topic, research_source)
    analysis = analyst.analyze(evidence, price, unit_cost, fixed_cost)
    topic = evidence["topic"]
    return memory.save({
        "mode": memory.mode, "evidence": evidence, "analysis": analysis,
        "product_markdown": creator.create(topic),
        "listing": commercial.listing(topic, price),
        "decision": "Prepare draft for human review. Validate demand and originality before launch.",
    })


def command(memory, instruction, message_id=None):
    """One deterministic command language for the CLI and private supervisor."""
    from . import tasks
    from .memory import Refused

    fields = instruction.split(maxsplit=1)
    action = fields[0] if fields else "status"
    args = fields[1] if len(fields) == 2 else ""
    if action == "help":
        return ("Director · " + ", ".join(tasks.DEPARTMENTS) + "\n"
                "/director finance · /finance help · /director trading ID · /trading help\n"
                "/director gaming DOSIER · /gaming help\n"
                "/director audit trading|gaming DOSIER · /audit help\n"
                "/director studio DOSIER [en|dual] · /director revise DOSIER [en|dual] · /studio help\n"
                "/director limits MERCADO CATÁLOGO DIARIO · /director research DOSIER · /research help\n"
                "/director add ID DEPTO IMPACTO DEPS APROBACIÓN | objetivo | resultado\n"
                "Impacto 0–9. Dependencias por comas. Usa - para campos opcionales.\n"
                "/director status · show ID · next [DEPTO] · retry ID · cancel ID\n"
                "/director progress ID TURNO 50 · done ID TURNO evidencia · fail ID TURNO motivo")
    if action == "finance" and not args:
        from . import finance
        return finance.summary(finance.report(memory))
    if action == "limits":
        values = args.split()
        if len(values) != 3 or any(not v.isascii() or not v.isdigit() or len(v) > 2 for v in values):
            raise Refused("Usa /director limits 30 20 4 o límites inferiores")
        memory.set_research_limits(dict(zip(("market", "catalog", "daily"), map(int, values))))
        return "Límites diarios gratuitos actualizados. Consulta /quota"
    if action == "gaming" and len(args.split()) == 1:
        from . import gaming
        return gaming.order(memory, args)
    if action == "trading" and len(args.split()) == 1:
        from . import trading
        return trading.propose(memory, args)
    if action == "audit" and len(args.split()) == 2:
        from . import review
        return review.order(memory, *args.split())
    if action in {"studio", "revise"}:
        from . import studio
        parts = args.split()
        if len(parts) not in (1, 2):
            raise Refused("Indica un dosier y una variante opcional en o dual")
        return studio.order(memory, parts[0], revise=action == "revise",
                            edition=parts[1] if len(parts) == 2 else None)
    if action == "research":
        from . import research
        result = research.report(memory, args)
        if not result["priority"]:
            raise Refused("Sin prioridad comercial. Revisa los bloqueos en /research report " + args)
        return tasks.add(memory, "research-" + result["report_id"], "research",
                         "Validar " + result["product"] + " · " + result["model"],
                         result["priority"], "Contrastar demanda y riesgos del informe " + result["report_id"],
                         binding={"role": "research", "report_id": result["report_id"]})
    if action == "status" and not args:
        return tasks.report(memory)
    if action == "show" and args:
        return tasks.report(memory, args)
    if action == "next":
        return tasks.claim(memory, args or None, message_id)
    if action in {"retry", "cancel"} and args:
        return tasks.manage(memory, args, action)
    if action == "add":
        parts = args.split("|")
        if len(parts) == 3 and len(parts[0].split()) == 5:
            identifier, department, priority, dependencies, approval = parts[0].split()
            if len(priority) == 1 and priority in "0123456789":
                return tasks.add(memory, identifier, department.lower(), parts[1], int(priority),
                                 parts[2], [] if dependencies == "-" else dependencies.split(","),
                                 None if approval == "-" else approval)
    if action in {"progress", "done", "fail"}:
        parts = args.split(maxsplit=2)
        if len(parts) == 3:
            identifier, token, value = parts
            if action == "progress":
                if not value.isascii() or not value.isdigit() or len(value) > 2:
                    raise Refused("Usa un porcentaje de 1 a 99")
                value = int(value)
            return tasks.update(memory, identifier, token, action, value)
    raise Refused("Formato inválido. Usa /director help")


def format_response(result):
    if result is None:
        return "Sin tareas disponibles. /director status"
    if isinstance(result, str):
        return result
    if "departments" in result:
        lines = ["Director · " + ("detenido" if result["stopped"] else "activo"),
                 f"Presupuesto disponible {result['available_cents']/100:.2f} EUR · "
                 f"comprometido {result['committed_cents']/100:.2f} EUR",
                 "Departamento · completadas/total · fallos · recuperaciones"]
        for name, stats in result["departments"].items():
            lines.append(f"{name} · {stats['completed']}/{stats['total']} · "
                         f"{stats['failures']} · {stats['recoveries']}")
        for task in result["active"]:
            state = "lista" if task["ready"] and not result["stopped"] else task["state"]
            if task["interrupted"]:
                state = "interrumpida"
            lines.append(f"{task['id']} · {task['department']} · P{task['priority']} · "
                         f"{state} {task['progress']}% · {task['authorization']}")
        return "\n".join(lines)
    lines = [f"{result['id']} · {result['department']} · P{result['priority']} · "
             f"{result['state']} {result['progress']}%", result["objective"],
             f"Resultado esperado · {result['expected']}",
             "Dependencias · " + (", ".join(result["dependencies"]) or "ninguna"),
             f"Autorizado · {result['authorized_cents']/100:.2f} EUR"]
    if result["waiting_for"]:
        lines.append("Pendientes · " + ", ".join(result["waiting_for"]))
    if result.get("unlocked"):
        available = [f"{item['department']} ({item['id']})" for item in result["unlocked"]]
        lines.append("Ya pueden continuar · " + ", ".join(available))
    if result["approval"]:
        lines.append(f"{result['operation']} · {result['authorization']} · /notify {result['approval']}")
        if result["authorization"] == "claimed":
            lines.append("Operación consumida. Verifica y concilia sin repetirla.")
    if result.get("stopped"):
        lines.append("Director detenido")
    if result["interrupted"]:
        lines.append("Turno interrumpido. Solicita /director next")
    elif result["claim_id"]:
        lines.append(f"Turno · {result['claim_id']} hasta {result['lease_until']}")
    if result["error"]:
        lines.append("Último incidente · " + result["error"])
    if result["evidence"]:
        lines.append("Evidencia · " + result["evidence"])
    return "\n".join(lines)
