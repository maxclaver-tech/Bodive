# BODIVE | Fase 20 · Trading avanzado

15 de diciembre de 2026. Base [PR #56](https://github.com/maxclaver-tech/Bodive/pull/56), commit `9a7119b`. [Trading](trading.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Siete categorías investigadas. Reutiliza Research, Review, Finance y Director. Compara precios publicados, calcula equilibrio y plazo condicional, verifica procedencia y restricciones declaradas, reserva capital virtual y registra resultados por proveedor y categoría. Ninguna compra habilitada. Sin servicio nuevo, credenciales, contactos ni gasto.
- El ejemplo .com a 20 EUR cambia de +8,51 a −5,78 EUR tras una renovación antes de impuestos y otros costes. Simulación sin comprador ni demanda demostrada. No se recomienda adquirir. La reventa de creaciones ajenas en Gumroad queda bloqueada.
- 296 pruebas locales superadas y 23 de PostgreSQL y navegador reservadas a CI. Verificar el flujo del commit integrado. Sin operaciones reales, importaciones ni interferencia con BTC/EUR.

## Historial de fase 19 · Marketing avanzado

15 de diciembre de 2026. Base [PR #55](https://github.com/maxclaver-tech/Bodive/pull/55), commit `0bcb55d`. [Guía de Marketing](marketing.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Marketing reutiliza Research y los borradores aprobados. Registra aprendizajes por versión, compara embudos del mismo plazo y atribuye cobros y devoluciones con Finance. Propone mejoras de ficha, primer uso, venta cruzada y paquetes. Las incidencias corroboradas pueden abrir una sola investigación interna para Studio. Sin nuevas dependencias, permisos, publicaciones, contactos, anuncios ni gasto.
- Consulta previa de producción sin versiones de Studio, eventos de campaña, liquidaciones ni asientos. No hay resultados comerciales atribuibles para calibrar los umbrales. En una copia aislada de la v2 privada, Review mantuvo 35/100 y Marketing bloqueó tanto la preparación como la planificación. La ficha histórica de 12 USD sigue siendo independiente.
- 289 pruebas locales superadas y 23 reservadas a CI con PostgreSQL y navegador. Diez pruebas nuevas con casos sintéticos y ampliación del piloto compartido. Consultar el flujo del commit integrado. Sin importación de datos ni migración.

## Historial de fase 18 · Finance avanzado

15 de diciembre de 2026. Base [PR #54](https://github.com/maxclaver-tech/Bodive/pull/54), commit `e9e66eb`. [Guía financiera](reconciliation.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Finance reutiliza el libro y los eventos para conciliar cobros y devoluciones, medir resultados por producto, equipo, línea y canal, seguir costes, reservas e inventario, y calcular flujos mensuales, escenarios, ROI y equilibrio. Límites opcionales por departamento y reserva protegida dentro del máximo acumulado de 100 EUR. Sin cambios de permisos, migraciones, pagos ni inversión automática.
- En la consulta previa al despliegue había cinco operaciones de IA pendientes de justificar por un máximo conjunto de 10,18 EUR. Quedan 89,82 EUR de margen presupuestario. No constaban asientos ni liquidaciones. Saldo bancario y coste histórico total desconocidos. Sin cambios en las reservas de producción.
- Piloto exclusivamente simulado. De 24 EUR brutos se restaron 2,60 EUR de comisiones, 0,40 EUR de otras deducciones, 12 EUR devueltos y 4 EUR de gastos. Resultado de caja de 5 EUR y excedente tras reservas de 0 EUR. Pendientes excluidos de 12 EUR y 50 USD. Sin propuesta ejecutable.
- 279 pruebas locales superadas y 23 pendientes del entorno CI con PostgreSQL y Chrome. Consultar el flujo del commit integrado. Las nuevas regresiones cubren concurrencia, integridad, atribución, liquidaciones, devolución en otro mes, previsión y recuperación de reservas.

## Historial de fase 17 · Review avanzado

15 de diciembre de 2026. Base [PR #53](https://github.com/maxclaver-tech/Bodive/pull/53), commit `5ff3f8f`. [Guía de Review](review.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Política 2. Review lee directamente los archivos de Studio, contrasta Research y Finance y puede bloquear fabricación, simulaciones, campañas y entregas vinculadas. Informes por versión, campaña y equipo. Sin nuevas dependencias, permisos, servicios ni modelos de IA.
- Piloto privado de rentabilidad mensual v2, evaluado con las funciones de Studio desactivadas. Pasaron siete controles técnicos, incluidas 820 fórmulas. **Rechazado, 35/100**. Una sola procedencia de demanda, sin intención de compra independiente. Faltan pruebas de fuentes, uso, seguridad, derechos, riesgos, ajuste, afirmaciones y economía. Sin nueva orden de fabricación.
- Validación local de 266 pruebas con 21 reservadas a CI. Ver el flujo del commit integrado para PostgreSQL y Chrome. El piloto conservó el historial, reutilizó el dictamen idéntico y no creó asientos ni autorizaciones. Sin liquidaciones disponibles para calibrar ni beneficio demostrado.

## Historial de fase 16 · Studio avanzado

14 de diciembre de 2026. Base [PR #52](https://github.com/maxclaver-tech/Bodive/pull/52), commit `942d583`. [Guía de Studio](studio.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Fabricación modular, variantes en inglés y bilingüe, demostración, complemento web y seguimiento posventa. El registro de incidencias puede suspender la elegibilidad. Studio carece de autoridad para concederla.
- Piloto aislado de rentabilidad mensual, prioridad 4/9, confianza baja. Review pidió corregir la divergencia entre CSV y web al dividir 2,01 entre dos. V2 conserva el producto, añade cuatro archivos y registra ocho módulos y diez archivos. Cero céntimos de gasto directo añadido.
- Los seis controles técnicos de Review pasaron. Dictamen comercial de v2 **rechazado, 35/100**. Faltan demanda, acreditación de derechos, ajuste al público, justificación económica, validación de afirmaciones y revisión de riesgos. Sin publicación ni sustitución del producto de la tienda.
- Pruebas de regresión de cálculo para 204 casos en cada idioma. Cobertura adicional de dependencias, traducción, variante, manipulación del complemento, bloqueo por incidencias, duplicados y cambios entre versiones. Consultar CI del commit integrado para Chrome y PostgreSQL. Quedan fuera Excel nativo y la validación con compradores.

## Historial de fase 15 · Inteligencia comercial y competitiva

14 de diciembre de 2026. Base [PR #51](https://github.com/maxclaver-tech/Bodive/pull/51), commit `9e27896`. [Guía de Research](intelligence.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Research compara evidencias por dosier, fechas, evolución, segmentos, regiones, canales, riesgos y caja. Director recibe alertas y ajusta prioridades en su ciclo existente. Sin infraestructura adicional ni consultas de pago.
- **Piloto**. Trece referencias públicas en tres fichas de confianza baja. Studio debe demostrar la utilidad de la distinción entre horas pactadas y revisiones. Trading sigue bloqueado por condiciones de redistribución. Gaming tiene alternativas comerciales y carece de intención de compra suficiente.
- **Validación local**. 267 pruebas superadas, incluidas las 252 anteriores. Archivo y avisos únicos en ejecución concurrente con SQLite y PostgreSQL desechable. Se comprobó también la carga de las tres fichas desde el paquete instalado.
- Las capturas diarias de los días 13 y 14 cubrieron cuatro temas cada una, sin recurrencia detectada. La estacionalidad, las alertas de cambios y la comparación con compras se validaron en simulación. No inferir mercados rentables, ventas o autorizaciones de los ensayos.

## Historial de fase 14 · Dirección estratégica

14 de diciembre de 2026. Base [PR #50](https://github.com/maxclaver-tech/Bodive/pull/50), commit `33d9cf7`. [Cuadro y reglas](strategy.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- Director usa el mismo supervisor, los eventos y los controles de gasto. Gestiona prioridades, capacidad, riesgos, metas y revisión de inversiones sin ejecutar operaciones comerciales.
- **Simulación aislada**. Tres proyectos con impacto adverso de 13 EUR, 6 EUR y −0,50 EUR. Studio recibió primero el de 13 EUR y el de 6 EUR al día siguiente simulado. En otra prueba la cancelación del primero liberó el turno para el segundo. Dos supervisores concurrentes produjeron una sola versión.
- **Validación local**. 252 pruebas en SQLite y PostgreSQL desechable, incluidas las 239 anteriores. Se comprobaron la reversión de la meta por devolución, los límites de reinversión, la conservación de permisos y el bloqueo de entregas en proyectos cancelados.
- **Punto de partida real anterior a la integración**. Dos dosieres históricos sin ficha de Research, sin campañas registradas ni asientos de caja. Persisten reservas por conciliar y la acreditación de copia de producción de fase 12. El piloto no acredita ventas, margen real ni rentabilidad.

## Historial de fase 13 · Colaboración

14 de diciembre de 2026. Base de fase 12 en [PR #49](https://github.com/maxclaver-tech/Bodive/pull/49), commit `6823e59`. [Protocolo y límites](company.md) · [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md).

- El bus interno usa el registro de eventos y la cola transaccional de Director. Se añadieron delegaciones tipadas, respuestas, arbitraje de canales, escalado al propietario y seguimiento de un objetivo común. Sin migraciones, procesos adicionales ni llamadas a modelos.
- **Piloto aislado.** Ocho departamentos, 12 solicitudes y 12 respuestas. Studio preparó una versión privada. Review la bloqueó y pidió contrastar la evidencia. Con acreditaciones sintéticas de prueba se reevaluó. Director descartó LinkedIn por falta de respaldo y eligió la web propia para un borrador. Gaming y Trading simularon una unidad con neto ficticio de 3,10 EUR. Cero entradas en el libro. El objetivo comercial siguió sin cumplirse.
- **Validación.** 239 pruebas locales, incluidas las 225 anteriores. El ciclo y la carrera por un turno se probaron en SQLite y PostgreSQL desechable. Se cubrieron vencimiento, idempotencia, permisos, negociación sin acuerdo y reversión del indicador por devolución. Simulacro independiente de volcado y restauración con una entrega pendiente superado.
- **Pendiente de evidencia real.** No extrapolar el ensayo a ventas, permisos o canales habilitados. Siguen pendientes los comprobantes económicos y la acreditación de una copia de producción descritos en la fase 12. Contrastar el SHA activo y la señal del supervisor tras cada despliegue.

## Historial de fase 12 · Certificación funcional

14 de diciembre de 2026. Base de producción `81b7865`, PR #48. [Continuidad](BODIVE_2_CONTINUITY.md) · [Hoja de ruta](BODIVE_2_ROADMAP.md). La versión desplegada se contrasta con Render después de integrar cada cambio. Las cifras económicas privadas y los identificadores de operaciones quedan fuera del repositorio.

## Alcance comprobado

La suite completa pasó de 219 a 225 pruebas. Se ejecutó con Python 3.12, SQLite y PostgreSQL desechable. El ensayo adicional de volcado y restauración es independiente. Los casos con proveedores, autorizaciones y compraventa utilizan datos de prueba. En producción se usaron registros operativos existentes, sin fabricar transacciones.

| Equipo y pruebas de aceptación | Comprobación reproducible | Límite de la evidencia |
| --- | --- | --- |
| Director · 2, 10, 11, 13, 14, 15 | `test_director`, `test_company`, `test_certification` y contrato concurrente en `test_bodive`. Asignación por prioridad, exclusión, vencimiento, cuotas, parada y memoria tras reinicio. | Primer ciclo real guardado, decisión de esperar y tres informes. Los reinicios con trabajo activo se ensayaron en aislamiento. |
| Research · 1 | `test_research`, `test_discovery`, `test_discovery_to_director_and_restart`. Dos indicios sintéticos generan una sola tarea para contrastar la oportunidad. | Exploraciones reales activas. La última muestra carecía de recurrencia. Sigue pendiente demostrar intención de compra. |
| Studio · 3, 5 | `test_studio` fabrica y prueba v1, recibe una petición de corrección, produce v2 con instrucciones modificadas y conserva v1. | Fabricación privada probada. El generador corregido se simula. No hay autorreparación de código en producción. |
| Review · 4, 5, 9 | `test_review` y `test_company`. Vetos, integridad por versión, independencia de turnos, límite de correcciones y retirada tras devolución. | Separación lógica dentro del servicio compartido. El piloto real de laboratorio sigue rechazado. |
| Finance · 6, 9, 12 | `test_finance`, `test_director_single_use_expense_and_reconciliation`, `test_end_to_end_postmarket_feedback_and_isolation`. Margen, reservas, pagos no autorizados, cobro y devolución. | Sin liquidaciones conciliadas. Pendientes justificantes de consumos previos. |
| Marketing · 7, 8 | `test_campaigns`, `test_telegram_controls`. Borrador, enlace, titular, huella, caducidad y entrega única. | Sin campaña comercial validada en producción. |
| Trading · 16 | `test_trading` y `test_resale_atomic_and_isolated`. Compra, inventario, salida y margen ficticios. | Solo simulación. |
| Gaming · 16 | `test_gaming` y `test_gaming_and_trading_prepare_only`. Vigencia de derechos, origen y propuesta compartida. | Sin proveedor habilitado para compras. |
| Gumroad · 17 | Catálogo y lectura incremental completados el 14 de diciembre. Precio de 12 USD y un archivo. `test_resume_sales_after_catalog_interruption` cubre una interrupción simulada. | Sin venta verificada, entrega tras pago ni abono probado. |

## Infraestructura y reservas

- GitHub Actions ejecutó CI y el trabajo programado BODIVE #300. El registro antiguo de éxito no distingue un turno ocupado. Desde esta fase la CLI separa `completed` de `lock_busy`. El worker informa al arrancar y como máximo una vez por hora del sondeo correcto junto con Director. Los fallos distinguen etapa y categorías acotadas sin registrar el texto del proveedor. No se atribuye causa retroactiva a los avisos previos.
- El supervisor había registrado 17 informes diarios enviados a Telegram. La confirmación de la API no acredita lectura. No se envió un mensaje comercial ni se hizo una compra de prueba.
- Supabase activo, cinco tablas con RLS, sin uso del esquema por `anon` ni `authenticated`. Sin avisos del asesor de seguridad al consultar. No equivale a una auditoría exhaustiva. La copia de producción y su retención siguen sin verificar porque el panel requiere acceso adicional. El simulacro local cubre las cinco tablas, restricciones de acceso y continuidad de reservas.
- Ver la [guía de coordinación](company.md). Conservar las restricciones comerciales, el presupuesto acumulado y las puertas de revisión. El aprendizaje comercial probado con casos sintéticos queda por calibrar con datos reales.

## Antecedentes por fase

Los siguientes apartados corresponden a sus fechas de validación. Para el estado final prevalece el resumen anterior.

## Coordinación empresarial

[Director](company.md) coordina los equipos con eventos, límites, memoria, recuperación e informes de periodos cerrados. No realiza gastos, publicaciones ni llamadas a modelos. Las alertas adicionales son opcionales. En el ensayo aislado se comprobó la secuencia desde Research hasta Marketing y la reevaluación por cobro y devolución. Ningún importe de prueba forma parte del negocio real. El 14 de diciembre, antes del despliegue, Supabase registraba 18 exploraciones, cero dosieres estructurados de Research y cero liquidaciones de Finance. Sin demanda validada en la última exploración.

## Gaming

[Guía, restricciones e investigación](gaming.md). Revisión de condiciones por expediente, con evidencia del operador. Propuestas supervisadas para Studio o Trading. Se probó una unidad ficticia con 6,50 EUR de exposición, venta virtual de 10 EUR, comisión de 1,30 EUR y neto simulado de 2,20 EUR. Cero gasto real. Sin proveedor habilitado para compras. El concepto de cuaderno de créditos para desarrolladores quedó rechazado por falta de evidencias. No confundirlo con las pruebas sintéticas aprobadas.

## Trading

[Reventa digital](trading.md) en simulación supervisada. Research aporta las fuentes, Finance calcula la exposición y Review vincula su dictamen a la oferta. Director limita la entrada a un turno por lote. Sin acceso al laboratorio BTC/EUR. Piloto sintético de una unidad con 6,50 EUR de exposición, 4 EUR netos previstos y 3,10 EUR netos simulados tras nueve días ficticios. Sin compras, ventas reales ni proveedores acreditados por el piloto. La validación documental y la actualización de precios requieren intervención del operador.

## Marketing

Sobre [PR #44](https://github.com/maxclaver-tech/Bodive/pull/44), [Marketing](marketing.md) reutiliza los eventos, los controles de Review, el catálogo y las liquidaciones de Finance. Se verificó el enlace histórico en Analytics sin abrirlo. Sus métricas privadas quedan separadas de cualquier experimento. Sin dictamen favorable en producción el piloto queda sin asignar. La copia privada de Studio v1, rechazada con 35/100, no pudo iniciar una campaña. La ficha publicada anterior tampoco tiene aprobación independiente.

**Validación**. 182 pruebas locales con SQLite y PostgreSQL desechable. Se comprobó un piloto sintético con aprobación de prueba, la exclusión de productos sin autorización vigente y el registro de cortes y cobros separados. Sin publicaciones, gastos ni contacto externo.

## Gumroad

Sobre [PR #42](https://github.com/maxclaver-tech/Bodive/pull/42), la fase 7 amplía el agente de las PR #35 a #37. Reutiliza el worker, la cuota de tienda, las autorizaciones y los eventos. Sin migraciones. Ver [operación](gumroad.md). El 13 de diciembre se comprobó que [Monthly Client Profitability Tracker](https://maxclav.gumroad.com/l/coheym) figuraba publicado a 12 USD con un XLSX descargable por el vendedor. Se comprobaron fórmulas y ejemplo en LibreOffice. No se probó la entrega posterior al pago. Es una ficha anterior, separada del piloto de Studio. Consultar el informe privado BODIVE-Gumroad-2026-12-13.md para métricas y huella.

**Validación**. 167 pruebas locales con SQLite y PostgreSQL desechable. Incluyen lecturas simuladas de proveedor, transición desde instantáneas antiguas, reanudación tras guardar el catálogo, deduplicación, conciliación, contracargos, control de evidencias y veto de Review. No se ejecutó ninguna operación comercial.

## Finance

Sobre [PR #41](https://github.com/maxclaver-tech/Bodive/pull/41), Finance reutiliza el libro, las autorizaciones y los eventos sin migraciones. Centraliza caja, gastos comprometidos, ventas pendientes, deducciones, devoluciones, inventario al coste y márgenes por dosier y departamento. Director consulta el resumen y Review incorpora cobros y devoluciones por versión. Las estimaciones no generan asientos.

**Validación de fase 6**. 153 pruebas con SQLite y PostgreSQL desechable, incluidas concurrencia, presupuesto acumulado, pruebas de proveedor simulado, conciliación, duplicados, inventario y reinversión. Sin transacciones reales. El catálogo aislado de fase 5 conserva un dictamen de 35/100 y una propuesta de reinversión de cero. En producción comprobar reservas con `/pending` y facturas de proveedor antes de interpretar el disponible. El operador contrasta las líneas del extracto y el abono bancario. No hay integración bancaria ni comprobación real del pago durante las pruebas.

## Review

Base de Studio en [PR #40](https://github.com/maxclaver-tech/Bodive/pull/40). Review contrasta el paquete con su informe original de Research y los datos vigentes. Persiste comprobaciones, notas, resultados por canal y dictámenes sucesivos en eventos con transacción de Director. La independencia se aplica en los comandos y las transiciones de la aplicación. La infraestructura y el rol de base de datos son compartidos. No se modificaron permisos.

**Piloto v1**. Único producto del catálogo privado auditado en una copia aislada. Rechazado para comercialización con 35/100. Superó las pruebas técnicas estáticas. Faltan acreditación de derechos, contraste de requisitos y afirmaciones, revisión de riesgos, demanda independiente con intención de pago y justificación de la rentabilidad. Sin defecto técnico que motive fabricar v2. La plantilla anterior ajena al catálogo pasó la comprobación de fórmulas por separado. Sin equivalencia comercial acreditada. No hay resultados de ventas atribuibles al piloto en esa copia.

**Validación de fase 5**. 140 pruebas locales con Python 3.12, SQLite y PostgreSQL desechable. Incluyen concurrencia, persistencia, recuperación, integridad, límites de puntuación y correcciones, vetos sobre 100 puntos, entrega manual y métricas simuladas. Trading y Gaming se probaron con casos sintéticos, sin ejecutar operaciones. Sin migraciones, gastos ni publicación. Verificar el commit activo en Render antes de operar por Telegram.

## Studio

Sobre la [PR #39](https://github.com/maxclaver-tech/Bodive/pull/39), Studio añade fabricación individual, especificaciones, prototipos, pruebas, versiones inmutables, catálogo y entrega privada. Reutiliza Excel, Markdown y PDF. Los generadores disponibles son la herramienta de rentabilidad por cliente con calculadora HTML y script CSV, y el cuaderno educativo de práctica en PDF y Markdown. Otros productos requieren implementar y probar su generador. Studio carece de autoridad para emitir un dictamen o publicar.

**Piloto aislado**. Se recuperó el informe digital de la fase 3 con la misma huella y se reprodujo la priorización en SQLite. La copia de fase 4 conserva el estado anterior al dictamen. El ZIP privado contiene el candidato, la ficha con comprobaciones y la guía de revisión. Para la próxima sesión conserva la copia privada del catálogo y el ZIP. No se cargaron datos de ejemplo en producción ni se modificó la tienda.

**Validación de fase 4**. 127 pruebas con Python 3.12, SQLite y PostgreSQL desechable. Se comprobaron órdenes inválidas, caducidad, cambios de evidencia, reintentos, concurrencia, integridad, correcciones y entrega atómica. El piloto se recalculó en LibreOffice, se inspeccionaron las páginas del PDF y se probó la calculadora sin conexión en Chromium con dos tamaños de pantalla. Se corrigió el recálculo al restaurar el ejemplo. Falta validar en Excel nativo y con usuarios reales. Consultar el commit activo en Render antes de operar por Telegram.

## Research

Base de implementación en [PR #38](https://github.com/maxclaver-tech/Bodive/pull/38). Research aprovecha los dosieres, las búsquedas de comunidad y catálogo, las evidencias del operador y el análisis financiero existentes. Detecta posibles problemas repetidos, compara muestras temporales, señala carencias por comprobar, clasifica oportunidades digitales y de reventa y entrega a Director tareas de validación sin coste. Las referencias aportadas y las licencias necesitan revisión humana. La puntuación ordena trabajo, sin predecir compras.

En el piloto aislado se analizaron dos alternativas con seis referencias públicas distintas. Se recuperaron los informes tras reabrir SQLite, se evitó duplicar la tarea prioritaria y se bloqueó la reventa restringida. Los detalles comerciales se conservan fuera del repositorio público. Sin contacto comercial, compras ni cambios de catálogo.

**Validación de fase 3**. 115 pruebas superadas en Python 3.12 con SQLite y PostgreSQL desechable. Se probaron persistencia, concurrencia, control de fuentes, caducidad, caché, cuotas, licencias, clasificación, reasignación al Director y supervisión privada. Los conectores de red se simularon. Sin migraciones ni servicios nuevos. Verifica qué commit ejecuta Render antes de dar por activos los comandos. Al empezar esta fase aún servía la PR #37.

## Director

Un motor determinista coordina Research, Studio, Review, Finance, Marketing, Trading y Gaming. Son responsables de trabajo en la misma cola. El propietario asigna el impacto comercial y aporta la evidencia. El Director selecciona la siguiente tarea apta, permite turnos concurrentes para tareas distintas e informa de los traspasos. El trabajo de negocio se realiza con los módulos existentes o por el operador. Trading y Gaming carecen de ejecutores externos.

Cada ficha conserva ID, departamento, objetivo, prioridad, estado, dependencias, resultado esperado, progreso, intentos, errores, turno y evidencia. El coste autorizado se consulta en la aprobación vinculada o vale cero para tareas internas. El resumen por departamento cuenta completadas sobre el total histórico, fallos y recuperaciones por interrupción. Estas cifras miden actividad operativa. Para medir ingresos utiliza el libro y los cobros conciliados.

**Validación de fase 2**. 104 pruebas superadas en Python 3.12 con SQLite y PostgreSQL desechable, incluidas 16 nuevas ejecuciones. Cubren concurrencia, persistencia, orden de eventos, dependencias, evidencias, autorizaciones de un uso, límite acumulado, parada, recuperación, CLI y Telegram simulado. Sin migraciones, cambios de permisos, nuevas API ni servicios de pago. Una prueba local no confirma por sí sola el despliegue. Contrasta el commit de GitHub con Render antes de operar.

## Arquitectura e inventario

Python 3.12. La CLI y Telegram comparten módulos de negocio. La simulación usa SQLite. En producción, el worker Docker de Render y el workflow de GitHub usan Supabase PostgreSQL mediante TLS y el esquema `bodive`. El rol de aplicación, RLS, la parada de emergencia y el bloqueo de sondeo están en la migración y en `memory.py`.

| Área | Funcionalidad existente | Evidencia |
| --- | --- | --- |
| Dirección e investigación | Dosieres, muestras de GitHub, exploración diaria y manual, preselección, competencia, precios, evidencia pública y plan de validación | Exploración diaria observada en producción. Los demás caminos se revisaron en código y pruebas sin contactar mercados. |
| Análisis | Margen, punto de equilibrio, escenarios de precio y decisión por evidencia | Pruebas locales. La actividad técnica y los precios públicos no validan compras. |
| Creación | Cuadernos Markdown, capítulos y Claude supervisado, PDF, catálogo XLSX de proyectos, hábitos y rentabilidad, presupuesto personal, paquetes de validación y comprador bilingüe | Pruebas locales con proveedores simulados. Sin generación de pago durante la auditoría. |
| Publicación y captación | Revisión de artefactos, propuestas, entrega al operador, borradores orgánicos, métricas agregadas y sugerencias por canal | Pruebas locales. Sin evidencia de campaña, tráfico atribuido ni conversión. |
| Operación y finanzas | Telegram privado, aprobaciones con vencimiento, cola, cuotas, auditoría, presupuesto acumulado, recibos EUR, conciliación y parada | Worker y BD comprobados. Aprobaciones, gastos e ingresos no ejercitados externamente en esta fase. |
| Gumroad | Catálogo, inspección, vigilancia diaria, lecturas de ventas y conciliación preliminar. Visibilidad por API con aprobación explícita. Precio, archivos y reembolsos con entrega al operador y comprobación posterior | Catálogo verificado en producción. Ventas verificadas en panel. Operaciones de escritura simuladas en pruebas. La carga solo admite declaración del operador. |

Los agentes actuales son módulos del mismo proceso. La función de planificación original invoca investigación, análisis y creación bajo demanda. La autonomía recurrente comprobada corresponde a descubrimiento y vigilancia de Gumroad. El agente de tienda opera bajo aprobación. Review opera como módulo independiente dentro del mismo proceso.

## Seguimiento de fase 1

La auditoría inicial cubrió GitHub Actions, Render, Supabase y la tienda desde el 29 de noviembre. Su informe detallado se conserva por separado. Reutiliza el inventario y comprueba solo los cambios posteriores. Siguen pendientes la atribución de los avisos de sondeo y la conciliación con las fuentes externas. El diagnóstico local de disponibilidad de fase 1 se mantiene separado de la entrega del Director.
