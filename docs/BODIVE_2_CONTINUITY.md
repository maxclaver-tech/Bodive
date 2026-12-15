# BODIVE 2.0 | Continuidad

Empieza por [estado](BODIVE_2_STATUS.md) y [hoja de ruta](BODIVE_2_ROADMAP.md).

## Fase 20 · Trading

Consultar [Trading](trading.md), `/trading portfolio` y `/trading list`. Verificar CI de main, commit de Render, comprobación automática y señal 20 de `company_cycle` cuando el conector de Supabase responda. Sin migraciones. Revalidar ofertas anteriores con el filtro 2 antes de cualquier simulación nueva. Las bajas siguen disponibles.

No repetir la investigación de las siete categorías sin cambios materiales. El escenario .com sigue bloqueado por ausencia de activo y demanda verificados. No usar Gumroad para reventa. Toda propuesta exige Review y Finance. Mantener separación del laboratorio BTC/EUR y del libro real.

## Historial de fase 19 · Marketing

Verificar CI del commit integrado, revisión activa de Render, comprobación automática y señal 19 de `company_cycle` en Supabase. Sin migraciones. Ver [operación y umbrales](marketing.md). Empezar por `/marketing eligible` y `/marketing list`. Si no hay versión aprobada, mantener el bloqueo y buscar evidencia comercial con Research. La v2 privada de fase 17 permanece rechazada. No importar la simulación ni usar la ficha histórica como sustituto.

Para una versión elegible, consultar `/marketing brief TAREA_REVIEW`. Contrastar el canal propio gratuito, ficha y UTM antes de pedir autorización. Revisar `/marketing experiment ID`, `/marketing history ID`, `/company inbox studio` y Finance tras los cortes y las devoluciones. Calibrar solo con resultados reales. No contactar a compradores ni publicar automáticamente.

## Historial de fase 18 · Finance

Consultar [métricas, hipótesis y límites](reconciliation.md) y [operación](#operar-finance). Verificar CI de main, commit activo en Render y señal 18 de `company_cycle` en Supabase. Conservar el circuito existente de autorizaciones. No se han definido nuevos límites departamentales ni una reserva protegida en producción. Ninguna migración.

Prioridad económica de continuidad. Contrastar las cinco reservas históricas de IA con justificantes del proveedor y revisar facturas de infraestructura. Consultar `/pending`, `/finance limits`, `/finance reconcile` y `/finance report`. No liberar reservas por antigüedad ni imputar gasto cero sin evidencia. No utilizar el margen presupuestario como saldo bancario. Conservar la decisión de Review sobre el piloto v2.

## Historial de fase 17 · Review

Consultar [controles y límites](review.md). Verificar CI de main, commit en Render, comprobación automática y último evento `company_cycle` con señal 17. La política 2 invalida aprobaciones anteriores y conserva su historial. Ninguna migración ni importación. Consultar `/audit departments` y contrastar cualquier campaña con `/audit campaign ID`.

Continuar solo con una copia de `BODIVE-Review-Fase-17-2026-12-15.sqlite` en simulación. Tarea `review-studio-bd-e38a5f9208533b8b-2-0e510c549de1`. No repetir fabricación ni crear otra versión sin un defecto justificado. Priorizar una segunda fuente de demanda con intención de pago y demostrar la utilidad frente a competidores. El supuesto de 10 EUR del piloto es independiente de la ficha histórica de 12 USD.

## Historial de fase 16 · Studio

Consultar [operación, variantes y mantenimiento](studio.md). Verificar en Render el commit integrado, el ciclo automático y la señal 16 en Supabase. Conservar las simulaciones fuera de producción. No repetir la fabricación de la plantilla. La v2 privada procede de una copia de la simulación v1, no de la ficha histórica de Gumroad. Se conserva la solicitud de Review y el dictamen nuevo. El primer paso comercial sigue siendo contrastar intención de pago, utilidad sin ayuda, licencias, riesgos y economía del producto.

Consultar `/studio service PRODUCTO VERSIÓN` antes de considerar una entrega. Tras un cambio de código, revisar la orden, dependencias, pruebas, hashes independientes y documentación. Las fuentes y los requisitos permanecen vinculados a la versión. No marcar el piloto como aprobado ni importar sus eventos a producción.

## Fase 15 · Inteligencia comercial

Abrir [Research avanzado](intelligence.md). Consultar `/research pulse`, `/research library`, `/company cases` y la cartera de Director. Para dosieres con ficha, reutilizar la huella de `/research intel DOSIER` mediante `/research archive HUELLA`. Revisar las fuentes en `refresh`. Consultar como máximo cinco alternativas por comparación. Las tres fichas públicas son referencias, sin altas automáticas ni permisos de distribución.

En producción contrastar el commit con Render, una comprobación automática y la señal 15 de `company_cycle`. Sin nuevos datos no se espera actividad adicional. El pulso utiliza las muestras gratuitas ya guardadas. Los datos sobre segmentos, versiones, población y series requieren evidencia aportada. Conservar los bloqueos de Review y Finance y mantener las pruebas en bases separadas.

## Fase 14 · Dirección de cartera

Abrir [la guía de Director](strategy.md) y consultar `/company board`, `/company portfolio` y `/company pending`. Revisar el ID completo con `/company portfolio DOSIER` antes de actuar. Priorizar la conciliación y la evidencia comercial. Una reserva no acredita un gasto y el contador de la tienda no demuestra beneficio. Los supuestos de objetivos y sensibilidad se calibrarán con datos reales.

La fase 14 introdujo la referencia `strategy_id` en `company_cycle`. La cartera usa los eventos `strategy_plan` y `strategy_control` en la base existente. Una pasada sin novedades puede devolver cero decisiones. No repetir el piloto en producción.

## Colaboración de fase 13

Partir de la [certificación anterior y la prueba de cooperación](BODIVE_2_STATUS.md). Consultar `/company team`, `/company inbox director` y `/company cases` en el supervisor privado. Identificar la tarea por `subject` y consultar su versión y dependencias con `/director show ID` cuando sea una orden. Para consultas entre equipos, cruzar el campo `thread` con `key` de `/company memory`. Al leer un aviso, confirmar con `/company seen ID` únicamente si procede. La autorización se tramita por separado con `/company pending` y el flujo original. No confundir avisos sin leer con tareas abiertas.

El [protocolo interno](company.md) reutiliza la cola, los turnos y los eventos del esquema existente. No regenerar mensajes antiguos. Si una tarea queda sin respuesta, revisar el turno, la dependencia, los fallos y los avisos antes de actuar. Una corrección requiere que Review la solicite y que cambie el generador probado. Revisar la orden y usar el flujo de Studio para ejecutar la nueva versión. El ensayo aislado de los ocho equipos se reproduce con `PYTHONPATH=tests:. python3.12 -m unittest test_exchange -v`. Conservar los registros de producción separados.

## Mantenimiento

- **Diario.** En el chat privado revisar `/company status`, `/company pending`, `/pending` y `/shop`. Separar aprobaciones nuevas de gastos tomados pendientes de conciliación. Usar `/company memory` para conocer la razón de una espera. Sin novedades no se espera otra decisión.
- **Semanal.** Revisar `/company report week`, `/marketing eligible`, evidencias vencidas y fallos repetidos. Verificar el último respaldo del esquema y su retención en el panel autorizado. No asumir cobertura por un estado saludable. Las copias deben permanecer cifradas, restringidas y fuera del repositorio.
- **Mensual.** Contrastar `/company report month` con facturas, comisiones, devoluciones y abonos. No sumar informes solapados. Revisar la utilidad de cada canal y ajustar prioridades sin modificar los permisos.
- **Despliegue.** Comparar SHA de `main`, CI y servicio Render. Esperar estado `live` y una línea posterior `Automatic check telegram=ok director=ok`. No forzar mensajes ni actividad comercial. Cero decisiones puede ser correcto. Para fallos revisar `stage`, categoría, hora e instancia. Comparar el sondeo de Actions con Render. `lock_busy` significa que otro proceso tenía el turno. El sondeo de Actions por sí solo no ejecuta el ciclo completo.
- **Incidente.** Usar `/stop` si hay riesgo, comprobar control y operaciones tomadas, conservar evidencias y no repetir acciones de resultado incierto. Ante regresión confirmar el último SHA probado antes de revertir. Conciliar y revisar el estado antes de reanudar. Volver a comprobar la configuración de exploración diaria después de una parada.

### Ensayo de restauración

En un entorno Unix no privilegiado con Python 3.12, dependencias cloud y binarios PostgreSQL de una misma versión en PATH, ejecutar desde la raíz `PYTHONPATH=. python3.12 tests/restore_drill.py -v`. El ensayo usa solo datos ficticios en un clúster efímero de bucle local. No acepta una base externa. Crea un volcado del esquema, lo restaura en otra base del mismo clúster y compara las cinco tablas, RLS, parada, cursor, cola, reservas y bloqueo de reutilización. No valida una copia del proveedor ni recrea roles de otro clúster. Para una recuperación real, validar primero una copia autorizada en aislamiento, sin worker ni envíos, y contrastar el libro y las operaciones posteriores a la copia antes de reactivar. No restaurar sobre producción durante una prueba.

## Coordinar la empresa

Empezar por `/company status`, `/company memory` y `/company pending`. Consultar la [guía del ciclo](company.md) antes de intervenir en la cola. La última señal, decisiones e informes están en los eventos `company_cycle`, `company_decision` y `company_report`. No duplicar órdenes ni repetir una autorización consumida. Las tareas manuales pendientes, la legitimidad documental y la conciliación de caja requieren pruebas. Los avisos privados adicionales se activan con `/company alerts on`.

## Operar Gaming

Consultar [Gaming](gaming.md), `/gaming rules` y `/gaming show DOSIER` antes de continuar. Las comprobaciones y propuestas se conservan en `gaming_check` y `gaming_proposal`. Comprobar de nuevo las condiciones ante cualquier cambio y al séptimo día. Los dictámenes genéricos anteriores no sustituyen la comprobación específica. No introducir claves o cuentas. Ninguna propuesta permite operar con dinero real.

## Operar Trading

Consultar la [guía de simulación](trading.md) y usar `/trading list`, `/trading inventory` y `/trading results` antes de abrir otro dosier. No repetir el piloto en producción. Los eventos `trading_quote`, `trading_entry` y `trading_exit` son internos. Los dictámenes antiguos se conservan como historial y no habilitan propuestas. Reproducir el piloto sintético en las pruebas de Trading y el contrato de memoria SQLite/PostgreSQL.

## Operar Marketing

Consultar `/marketing eligible` y [el manual de campañas](marketing.md). Sin dictamen vigente solo existe el diseño neutro de `/marketing pilot`. No promover la ficha histórica por estar publicada ni transferir el dictamen del piloto de Studio. Comprobar `/shop` para enlaces anteriores, sin abrirlos. Registrar únicamente cortes acreditados y mantener separados los clics atribuidos, las vistas de la ficha y los cobros de Finance. El supervisor entrega textos al propietario y carece de publicación automática.

## Operar Gumroad

Empieza por `/shop` en el supervisor privado. Reutiliza la última lectura, comprueba fechas y cobertura y separa los contadores de la tienda de los cobros de Finance. Usa [operación y límites](gumroad.md) para resolver incidencias. Mantén la ficha anterior a Studio separada de su piloto rechazado. No atribuyas a ese piloto ventas, visitas o derechos de otra versión. Contrasta los datos de la primera venta real con [Finance](reconciliation.md). Ningún seguimiento concede autorización para cambiar la tienda.

## Operar Finance

1. Empieza por `/finance report`, `/director finance` o `/budget`. El resumen separa caja, reservas aprobadas y operaciones tomadas pendientes de conciliación. El límite acumulado de 100 EUR descuenta gastos, ambas reservas y el colchón protegido. Las ventas nunca lo amplían. Comprueba `/pending` para costes sin liquidar y `/finance pending` para ventas brutas aún sin cobrar, separadas por moneda. Sin facturas no se liberan reservas ni se supone coste cero.
2. Desglose con `/finance product DOSIER`, `/finance department DEPTO` y `/finance inventory`. Los ejes de producto y departamento son vistas alternativas. `shared` agrupa gastos comunes sin reparto arbitrario. El resultado de caja deduce comisiones, otras retenciones, devoluciones y gastos ya pagados una sola vez. Margen en puntos básicos sobre el bruto, indefinido sin ventas. Las compras de existencias afectan a caja al pagarse. Los lotes se valoran al coste restante, redondeado hacia abajo al céntimo. Un descargable reproducible no genera existencias monetarias.
3. [Conciliar Gumroad](reconciliation.md) con `/finance observe`, `settle` y `refund`. La CLI en producción solo consulta Finance. Las escrituras pasan por el propietario en el supervisor privado. No usar `income` o `/receipt` para cobros reales. Las declaraciones históricas quedan separadas del resultado conciliado.
4. `/finance propose DOSIER|- DEPTO CATEGORÍA MÁXIMO UNIDADES [CANAL] | concepto y proveedor` crea una propuesta sin gastar. Categorías `manufacturing`, `infrastructure`, `ai`, `inventory` y `other`. Fabricación y existencias exigen dosier. Unidades positivas solo en inventario. Enlaza la propuesta con Director si procede. Revisa `/notify ID` y exige aprobación, asignación si corresponde, `/claim ID` y `/ready ID` antes de actuar. Con justificante usa `/finance cost ID CÉNTIMOS RECIBO CONFIRMO`. Para consumos documentados usa `/finance use ID_LOTE UNIDADES REFERENCIA CONFIRMO`. Mantén `/reconcile` para IA y `/hosting` para facturas históricas ya incurridas, sin duplicarlas.
5. `/finance forecast PRECIO UNIDADES COMISIÓN_PB FIJO UNITARIO` calcula tres escenarios de volumen en céntimos EUR. `/finance reinvest DOSIER` limita la propuesta al menor excedente de producto, empresa y presupuesto, descontando reservas. Exige dictamen favorable vigente del último producto de Studio. Al cambiar cobros o devoluciones, actualiza `/audit run TAREA`. Review usa el neto conciliado de esa versión y mantiene las cohortes declaradas aparte. No suma ambas fuentes. Ninguna propuesta autoriza gastos.

El modo `simulation` usa SQLite aislado. Ejemplo sin red con `python3.12 -m bodive.cli finance sample DOSIER - studio producto1 venta1 EUR 1200`. La misma sintaxis de conciliación sirve después en CLI. No importar en producción. La implementación está en `finance.py`, `finance_limits.py`, `finance_insights.py`, `settlements.py` y `memory.py`, con eventos y libro existentes. Conservar los justificantes originales fuera del chat. En comandos usar identificadores opacos sin datos del cliente.

## Operar Review

La base `BODIVE-Review-piloto.sqlite` corresponde a la primera versión histórica. El informe privado `BODIVE-Review-v1.md` resume la decisión. No importar en producción. La versión de Studio conserva su estado histórico de entrega. Consulta el dictamen vigente en Review.

1. Obtén la tarea con `/studio catalog`. Para oportunidades usa `/director audit trading DOSIER` o `/director audit gaming DOSIER` sobre Research. Reclama `/director next review` y verifica la tarea recibida. Primer dictamen con `/audit run TAREA TURNO`. Director guarda su ID como evidencia de trabajo terminado, incluso si el producto resulta rechazado.
2. Usa `/audit history TAREA` y `/audit show INFORME`. Tras nuevas fuentes, notas o resultados, usa `/audit run TAREA` sin turno. Solo se añade una revisión si cambia la evidencia pertinente, la versión o la política. Se reutilizan las pruebas del mismo paquete. Sin IA ni descargas. El supervisor privado admite escrituras en producción. La CLI permite simular con `python3.12 -m bodive.cli audit ...`. El comando anterior `/review` sigue dedicado a autorizaciones.
3. Documenta cada comprobación real con `/audit note TAREA TIPO REFERENCIA | conclusión`. Usa HTTPS público o `ref-` y un identificador privado de 6 a 80 caracteres, sin datos personales. Son declaraciones del operador, sin validación externa automática. Las positivas pierden vigencia al cambiar el contexto comercial. Las incidencias permanecen asociadas a esa entrega.
4. Las comprobaciones positivas incluyen `sources` (contraste de fuentes), `license` (alcance de licencia), `security` (seguridad de la entrega), `fit` (prueba de requisitos), `claims` (exactitud), `rights` (titularidad, licencia y canal), `risk_clear` (controles), `demand` (fuentes contrastadas), `economics` (precio, costes y equilibrio), `advantage`, `channel` y `ux`. Trading exige además `supplier_identity`, `transfer`, `liquidity` y `fees` en simulación. Gaming requiere `platform`, `distribution` y [comprobaciones específicas](gaming.md) por ruta. Las incidencias admitidas son `critical`, `misleading`, `denied`, `risk` y `defect`. No usar notas positivas para anular incidencias.
5. Tras comercialización autorizada, registra cortes acumulados por versión con `/audit outcomes TAREA CANAL VISITAS PEDIDOS DEVUELTOS NETO COSTES REFERENCIA`. Canal `owned`, `community` u `opt_in`. Neto recibido tras devoluciones y comisiones y otros costes separados, en céntimos EUR. Se toma el último corte de cada canal. Pérdidas, devoluciones ≥20 % o 100 visitas sin pedidos retenidos bloquean al reevaluar. No contabiliza ingresos. Calibrar reglas solo con datos conciliados.

La política v2 en `bodive/review_policy.py` asigna 25/20/20/15/10/10 a demanda, calidad, rentabilidad, diferenciación, comercialización y uso. Bandas de prioridad máxima ≥90, aprobación ≥80, mejoras ≥65, investigar ≥50 y rechazo por debajo. Cualquier veto impide aprobar. Se exige recurrencia en dos sitios, intención declarada y contraste del operador. `review_checks.py` valida sin ejecutar adjuntos. Si cambia un ejecutable, repetir ensayos independientes antes de actualizar sus huellas. Incrementar la versión de política al modificar criterios o controles. `review.py` persiste informes por versión y puede vetar la entrega manual por huella. Solo el candidato íntegro con dictamen favorable vigente y autorización independiente puede pasar ese control. Sin publicación automática.

## Operar Studio

La copia original del piloto termina en la cola de Review. El paquete privado `BODIVE-Studio-Review-v1.zip` y la base aislada `BODIVE-Studio-piloto.sqlite` conservan la entrega. Para continuar en simulación, usa una copia de la base como `BODIVE_STATE_PATH`, fija `BODIVE_MODE=simulation` y ejecuta `python3.12 -m bodive.cli studio catalog`. Evita reconstruir el piloto o importar la simulación en producción.

1. Comprueba `/research report DOSIER`. Studio exige oportunidad digital, necesidad recurrente, margen estimado positivo, sin bloqueos y generador compatible. Director debe priorizarla con `/director research DOSIER` y la validación debe cerrarse con evidencia. Las referencias aportadas no acreditan intención de pago.
2. Usa `/director studio DOSIER` y `/director next studio`. La orden hereda prioridad y depende del informe exacto. Una tarea manual de texto libre no habilita la fabricación.
3. Ejecuta `/studio prototype TAREA TURNO` y después `/studio build TAREA TURNO`. Cada paso comprueba el informe vigente y el turno. Si cambia el informe, incluido un cambio de día UTC, cancela la orden antigua y vuelve a priorizar. El prototipo incluye requisitos, público, recursos, evidencia y ejemplo. Los errores técnicos revierten la transacción. Repara y repite en el turno o registra el fallo con Director.
4. Consulta `/studio catalog`, `/studio show PRODUCTO VERSIÓN` o `/studio download PRODUCTO VERSIÓN`. En simulación, añade `--out destino.zip` al comando CLI de descarga. En producción, el canal privado del supervisor gestiona las operaciones. El ZIP exterior es interno. `candidate.zip` se verifica con la huella de `manifest.json`. Ninguno está autorizado para publicarse.
5. Cada versión se conserva íntegra. Una corrección mediante `/director revise DOSIER` exige una solicitud del último dictamen de Review, un generador modificado e investigación vigente y validada. Consulta el dictamen indicado en `binding.defect`. Máximo de dos correcciones por producto, hasta v3. Después interviene el propietario. La revisión genera una versión posterior del mismo producto y vuelve a quedar pendiente de Review.

Implementación en `bodive/studio.py`, `studio_tools.py` y `studio_rate.*`. Eventos `studio_prototype`, `studio_version` y `studio_archive`. Límite de 500 000 bytes por paquete comprimido. La transacción reutiliza el bloqueo del Director en SQLite o Supabase. Si falla la creación de la tarea de Review, no queda una versión huérfana. El gasto nuevo autorizado de Studio es cero.

## Operar Research

Abre `/research help` en el supervisor privado. Reutiliza un dosier de `/portfolio` o crea uno con `/shortlist`. Con una justificación comercial y un tema concreto también puedes usar `/plan`. Sustituye ID por el dosier. Ejemplo de hipótesis con importes en céntimos EUR para precio, coste unitario total y coste fijo.

```text
/research brief ID digital low 1000 300 1500 | Horas sin facturar | Autónomos | Tienda | Evaluar la plantilla propia | Comparar revisiones
/research report ID
/research rank
/director research ID
```

- Elige `digital` o `resale` y dificultad `low`, `medium` o `high`. Una hipótesis distinta requiere otro dosier. `/research scan ID` exige justificación, toma hasta diez conversaciones de Hacker News y genera el informe. Para precios reutiliza `/competitors ID books` o Etsy solo con aplicación autorizada. Los libros son comparables indirectos. Respeta las condiciones de cada fuente.
- Registra hasta 50 referencias con `/research source ID need AAAA-MM-DD URL | nota`. Usa `need` o `intent` para el problema o intención explícita con fecha de publicación, `risk` para riesgos y `supplier`, `rights` o `denied` para proveedor, derechos o restricciones con fecha de comprobación. Direcciones HTTPS públicas sin parámetros ni datos personales. El motor conserva las URL sin visitarlas.
- Para un precio anunciado usa `/research source ID offer AAAA-MM-DD URL EUR 1200 unknown | nombre de oferta`. Conserva la divisa o el símbolo $ si falta el código. Marca `covers`, `lacks` o `unknown` según la cobertura documentada de la ventaja. Dos sitios con carencia y problema recurrente solo sugieren un hueco. Una restricción de reventa bloquea el caso. Incluso con proveedor y derechos del mismo dominio se exige verificación manual.
- Las necesidades cuentan hasta 365 días y otras referencias hasta 30. Una prohibición no caduca automáticamente. Compara dos tramos de 90 días solo si ambos contienen al menos dos referencias. La tendencia describe la muestra. La prioridad suma hasta tres enlaces distintos, dos puntos por intención, uno por diversidad de sitios, uno por precio, uno por posible hueco y otro por margen positivo. La dificultad alta resta uno. Solo indicios indirectos permiten como máximo P1. Sin señales, con margen no positivo o sin derechos suficientes se asigna P0. La confianza llega como máximo a media.
- `report` recalcula sin red y guarda una versión por día y contenido. `show INFORME` recupera el histórico. `rank` lista los informes vigentes del día UTC. Regenera tras cambiar evidencias o al cambiar el día. `/director research ID` recalcula y encola la validación si supera P0. Identifica el informe en el resultado esperado. No concede permisos comerciales.
- `/director limits 30 20 4` fija los máximos gratuitos de mercado, catálogo y exploración diaria. Admite valores menores, incluido cero, sin reiniciar consumos. Consulta `/quota`. Las muestras equivalentes recientes se reutilizan durante 24 horas. La exploración diaria sigue siendo opcional y rota los temas si se reduce su cuota. El presupuesto, los permisos y los límites de IA permanecen independientes.
- Código en `bodive/research.py` y eventos `research_brief`, `research_source`, `research_report` y `research_limits`. En simulación usa `python3.12 -m bodive.cli research "report ID"`. En modo live la CLI de Research permite ayuda, histórico y clasificación.

## Operar el Director

En el chat privado del supervisor, usa `/director help` o `/director status`. El resumen muestra las tareas activas, el presupuesto contable y las métricas por departamento. Para ensayar, usa `python3.12 -m bodive.cli director "status"` en simulación con un SQLite temporal. En modo live la CLI solo admite `status` y `show ID`.

Ejemplo de flujo interno sin gastos. Sustituye TURNO por el valor de la respuesta de `next` y la evidencia por una referencia real, sin secretos ni datos personales.

```text
/director add r1 research 7 - - | Contrastar demanda | Fuentes revisadas
/director add s1 studio 9 r1 - | Preparar borrador | Archivo de trabajo
/director next
/director progress r1 TURNO 50
/director done r1 TURNO Referencia de evidencia
/director next studio
/director show s1
```

- El formato es `add ID DEPARTAMENTO IMPACTO DEPENDENCIAS APROBACIÓN | objetivo | resultado`. Usa ID único, dependencias existentes separadas por comas y `-` para omitir campos opcionales. Se elige el mayor impacto (0–9) y después la tarea más antigua. Repetir la misma ficha devuelve su estado. Se rechazan conflictos y objetivos activos duplicados en el mismo departamento.
- `next` recupera turnos de dos horas vencidos o interrumpidos por una parada. El progreso de 1 a 99 renueva el turno. `fail ID TURNO motivo` registra un fallo y `retry ID` lo devuelve a la cola. `done ID TURNO evidencia` cierra la tarea y avisa de las sucesoras disponibles. `cancel ID` anula la tarea y la aprobación pendiente o aprobada. Una dependencia cancelada mantiene bloqueadas a sus sucesoras. Cancélalas y crea nuevas fichas con referencias válidas.
- Para una operación sensible, vincula una propuesta vigente mediante su ID y revisa `/notify ID_APROBACIÓN`. Solo el flujo autorizado original puede ejecutarla tras la asignación. Si figura consumida, concilia antes de cerrar y evita repetir la acción. El texto de una tarea nunca concede permiso para gastar, publicar, contactar o cambiar accesos. Una autorización caducada o rechazada requiere cancelar la ficha y crear otra con una nueva propuesta.
- El motor está en `bodive/tasks.py`, la interfaz en `director.py` y `supervisor.py`. La cola comparte los eventos `local_queue_state` y el bloqueo de `Memory.transaction`. Conserva los límites conjuntos de 20 tareas activas y 1.000 identificadores históricos. Los comandos antiguos de cola solo gestionan sus propios tipos.

## Dónde comprobar cada dato

| Dato | Fuente |
| --- | --- |
| Versión y fallos | GitHub Actions y worker de Render. Compara el commit live con el que pruebes. |
| Informes, actividad y libro | Supabase, proyecto **BODIVE**, solo esquema `bodive`. Consulta agregados de `events`, `opportunities`, `approvals` y `ledger` en transacción de lectura. |
| Catálogo | Eventos `store_watch_outcome` y `store_watch_snapshot`. Reutiliza el último resultado vigente. |
| Ventas reales | Panel de ventas de Gumroad, liquidaciones y recibos. `/storesales` y `/storereconcile` son vistas parciales. |
| Comandos y procedimientos | [Manual](operacion.md), [marketing](marketing.md), [calidad](product-quality.md), [revisión de publicación](publication-review.md) y [conciliación](reconciliation.md). |

## Reproducción y límites

- Python 3.12. Instala el proyecto con `python3.12 -m pip install .` y ejecuta `BODIVE_MODE=simulation BODIVE_LIVE_ENABLED=no python3.12 -m unittest discover -s tests -v`. Usa un SQLite temporal para ensayos CLI. Las pruebas PostgreSQL requieren la instancia desechable indicada en `.github/workflows/ci.yml`. Jamás uses el DSN real para esas pruebas.
- Para investigar `Poll failed (Refused)`, compara ventana, instancia y etapa. Un informe diario enviado confirma esa operación concreta. Un job verde puede coincidir con un bloqueo ocupado.
- Mantén el límite de 100 EUR y registra costes históricos aparte de la reserva interna cuando aún no estén conciliados. Usa permisos existentes. Autorización previa para gasto, IA de pago, cambios comerciales y contacto externo. Protege otros proyectos.
