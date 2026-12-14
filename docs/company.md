# Director · coordinación de los ocho equipos

El servicio existente examina eventos de BODIVE cada cinco minutos cuando obtiene el bloqueo de sondeo. Sin novedades, vencimientos o cambio de día devuelve el control sin grabar otra decisión. No hay un proceso por equipo. El ciclo usa la transacción de memoria y puntos de restauración por acción. Una entrega duplicada conserva el resultado. `/stop` sigue teniendo prioridad.

## Consultar y operar

- `/company status` muestra caja conciliada, presupuesto, cuotas de investigación, tareas por departamento, ajustes de prioridad y último ciclo. `/company run` adelanta una pasada acotada sin omitir límites.
- `/company memory` muestra las ocho decisiones más recientes. Añadir `research`, `studio`, `review`, `finance`, `marketing`, `trading` o `gaming` para filtrar por equipo. `director` ve el conjunto. Usar el identificador de tarea, dosier u oferta para recuperar la evidencia de origen. Se conserva el historial de eventos.
- `/company pending` devuelve solicitudes vigentes. Abrir el detalle con `/notify ID`. La vía habitual de aprobación del propietario y la huella exacta siguen siendo obligatorias. Para gastos consumidos pendientes de conciliación usar `/pending`.
- `/company report day`, `week` o `month` consulta el último periodo completo UTC, con semanas desde el lunes. Se conserva un informe por periodo, incluidos los vacíos. Los importes se expresan en céntimos EUR. Solo cuentan liquidaciones contrastadas con el libro, devoluciones y gastos de ese periodo. No sumar informes solapados. La participación por departamento puede compartir una misma decisión.
- `/company alerts on` activa resúmenes privados de informes con actividad, intervenciones y autorizaciones pendientes. `/company alerts off` desactiva esos avisos adicionales, inicialmente apagados. El envío se reserva antes de usar Telegram. Si hay duda de entrega, consultar el informe y la cola. `/daily` mantiene su configuración independiente.
- CLI en simulación con `python3.12 -m bodive.cli company status`. El canal de operación en vivo es el chat privado del supervisor.

## Qué avanza automáticamente

1. Research reutiliza el último muestreo de menos de 24 horas. Ante un problema recurrente abre una validación interna por tema. La discusión por sí sola no acredita una compra. Completar el dosier con evidencia comprobable mediante `/research help`.
2. El Director contrasta recurrencia, intención declarada, varias fuentes, oferta, margen, riesgos y formato compatible. Puede completar una validación estructural nueva y fabricar una versión privada con Studio. Respeta las tareas de validación manual abiertas. Reutiliza el catálogo y las investigaciones previas. En [Trading](trading.md) y [Gaming](gaming.md) solo prepara propuestas internas sometidas a los controles de cada oferta.
3. Review aplica su rúbrica al cambiar fuentes, comprobaciones o resultados. El actor interno `director:rules` no añade testimonios ni puede aprobar gastos. Ante faltas, registrar pruebas reales con `/audit note`. Un dictamen inicial automático ya consume el primer turno. Las correcciones necesitan una solicitud de Review y un generador corregido y probado. Consultar la orden de Studio antes de usar `/director revise`.
4. Finance comprueba libro, reservas y margen previsto unitario antes del borrador de Marketing. Se exige un canal propio respaldado y un dictamen vigente. Un borrador no solicita permiso por sí solo. El propietario contrasta ficha y enlace y usa `/marketing request … CONFIRMO` antes de resolver la autorización. Sin publicación automática.
5. Conservar el circuito de conciliación de Finance. El Director no da por cobrada una venta pendiente. Al registrar una liquidación o devolución vuelve a evaluar su versión. Por producto con cobros, el ajuste del público es +2 con beneficio y sin devoluciones o −3 en los demás casos. Cada campaña en pausa o retirada resta uno. El total se limita al intervalo −3 a +2. Los fallos recientes restan hasta dos puntos más en la agenda. Se conserva la puntuación original de Research y una oportunidad bloqueada sigue en cero. Una simulación de Trading solo genera memoria de simulación.

## Límites iniciales y recuperación

| Recurso | Límite |
| --- | --- |
| Coordinador | Cuatro decisiones por pasada, 32 diarias UTC y una fabricación automática diaria. La capacidad libre pasa a otros equipos según su prioridad. |
| Investigación | Hasta 16 dosieres recientes en los últimos 128 eventos de investigación, más catálogo y tareas vigentes. Los anteriores se reactivan actualizando su evidencia. Se respetan las cuotas de Research. |
| Director | Tres turnos simultáneos, recuperación al vencer dos horas y dos recuperaciones automáticas. Revisar fallos agotados con `/director show ID` antes de un reintento manual. |
| Fallos de ejecución | Tres intentos como máximo, con esperas de cinco y diez minutos. Una denegación detiene ese intento de trabajo hasta cambiar sus entradas. No se repiten pagos ni comunicaciones inciertas. |
| Studio y Marketing | Dos ciclos de corrección como máximo. Dos campañas abiertas en total y una por producto. |
| Dinero e IA | 100 EUR acumulados para BODIVE. El coordinador no autoriza gastos ni llama a modelos. Las operaciones de IA existentes conservan permisos y límites de tres llamadas diarias y veinte acumuladas. |

Pruebas reproducibles con `python -m unittest discover -s tests -p test_company.py`. La suite completa incluye el contrato concurrente en SQLite y PostgreSQL desechable. Nunca ejecutar pruebas destructivas de PostgreSQL contra producción.

## Protocolo entre equipos · Fase 13

El supervisor sigue siendo un proceso único. Los módulos de Python comparten el bloqueo de la transacción y usan rutas cerradas en `bodive/exchange.py`. No hay un intérprete de mensajes libres ni un servicio nuevo.

- **Órdenes duraderas.** Las órdenes internas tipadas de Director se guardan en la cola y en `team_request` dentro de la misma transacción. Cada mensaje incluye protocolo, objetivo, hilo, asunto, emisor, receptor, tipo, dependencias e importe autorizado de cero. El ID se deriva del hilo y el tipo. Un reintento conserva el mensaje. La orden comprueba la entrega antes de reclamar el turno y al cerrarlo. La respuesta `team_reply` referencia la solicitud y guarda estado y huella de evidencia. Las órdenes manuales o anteriores siguen su circuito original.
- **Consultas.** Review puede pedir a Research que recalcule el dosier con las fuentes guardadas. Si falta evidencia, se escala sin suplirla. Ante un defecto se consulta a Studio. Sin cambio del generador se solicita intervención. Si cambió y las validaciones siguen vigentes, se puede preparar una orden de revisión con las dependencias originales. No se aprueba automáticamente la nueva versión.
- **Negociación.** Para un producto aprobado, Marketing consulta Review, Finance y Research. El margen hipotético conserva los supuestos de una unidad y cero comisión adicional de la fase 11. Hace falta verificar los costes reales. Director compara el canal inicial de Marketing con, como máximo, una alternativa de Research. Descarta opciones sin dictamen vigente, sin margen, de pago, en pausa, ocupadas o sin respaldo. Decide por prioridad del canal y, en empate, conserva la primera opción. Solo se prepara un borrador. Si no queda alternativa se registra el bloqueo. Se reconsidera al variar el dictamen, las señales o la ocupación.
- **Capacidad.** Por cada turno activo o decisión ya asignada al destinatario, la agenda interna resta tres puntos temporales para repartir la capacidad. Se mantienen los límites de la fase 11. Una decisión de borrador admite hasta cinco consultas locales y dos propuestas. Las operaciones de Trading y Gaming siguen simuladas.
- **Escalado.** `team_case` registra una decisión que requiere atención o una pausa. `team_seen` solo acusa lectura. No concede permisos, no cambia el dictamen ni ejecuta la solicitud. Los avisos son históricos. Verificar el estado vigente antes de actuar. El envío privado sigue siendo opcional.

| Consulta privada | Interpretación |
| --- | --- |
| `/company team` | Objetivo de un pedido atribuido a una campaña, liquidado con abono positivo y sin devolución, con neto agregado del libro positivo y sin reservas. Verificar el modo y los gastos no contabilizados antes de interpretar el indicador. |
| `/company inbox EQUIPO` | Últimas seis solicitudes enviadas o recibidas y sus respuestas. Usar director, research, studio, review, finance, marketing, trading o gaming. |
| `/company cases` y `/company seen ID` | Ocho avisos sin leer más antiguos y acuse privado idempotente. |
| `/company report day`, `week`, `month` | Los nuevos cierres incluyen `exchanges` con actividad por tipo de evento. No se reescriben los informes existentes. |
