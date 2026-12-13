# BODIVE Gaming · decisiones internas

Solo simulación. Se utilizan Research, Director, Review, Trading, Finance y Studio, con los mismos eventos y límites. No hay integración de venta con una tienda, custodia de claves, pagos ni mensajes a terceros. Nunca pegar credenciales, códigos de activación o datos de compradores.

## Condiciones antes de evaluar

Consultar `/gaming rules` y leer las condiciones vigentes del canal y del titular **para cada caso**. Guardar una referencia fechada al documento, versión o captura y documentar SKU, territorio, vigencia y alcance. El operador contrasta la procedencia. El código verifica consistencia, fecha y evidencias declaradas, sin autenticar contratos ni descargar URL. Cuando falte evidencia, detener el análisis. Usar `/gaming revoke DOSIER REF | motivo` ante fraude, restricciones o retirada de autorización. El expediente se cierra a nuevas propuestas y ventas simuladas. El historial persiste.

| Canal | Modelo y origen | Condición inicial |
| --- | --- | --- |
| `steam` | `resale`, `key`, `publisher_retail` | Solo clave comercial estándar con distribución directa acreditada por el editor. Nunca cuentas, pruebas, prensa, promociones o claves sin procedencia. Comprobar [acuerdo](https://store.steampowered.com/subscriber_agreement/) y [Steamworks](https://partner.steamgames.com/doc/features/keys). |
| `itch` | `digital`, `original`, contrato `own` | Concepto propio para Studio. Excluir reventa. Comprobar [condiciones](https://itch.io/docs/legal/terms), [directrices](https://itch.io/docs/creators/quality-guidelines) y [pagos](https://itch.io/docs/creators/payments). |
| `direct` | `resale`, `licensor` | Contrato del titular sin otra plataforma intermediaria. Exigir permiso de redistribución o de transferencia de la unidad exacta. Una licencia de uso comercial por sí sola resulta insuficiente. |

El resto de canales queda fuera del piloto. Las categorías de recursos son `dev`, `player`, `art`, `audio` y `community`. `asset` se reserva a activos expresamente transferibles por contrato directo.

## Flujo supervisado

1. Crear un único dosier justificado en Research con `brief` y `source`. Para reventa registrar proveedor, contrato y oferta en el mismo dominio. Contrastar la demanda con fuentes independientes. Las tendencias de Research comparan dos periodos de 90 días. No atribuir intención de pago a listados de competidores.
2. Enviar `/gaming check DOSIER CATEGORÍA CANAL AAAA-MM-DD REGIÓN ORIGEN CONTRATO REF | alcance`. Usar región en mayúsculas, URL de derechos u `own` y evidencia pública HTTPS o privada `ref-…`. Caduca al séptimo día UTC. Un cambio de política, derechos, precio o fuente requiere nueva revisión. Al renovar usar la evidencia actual. La revisión tiene un límite de 50 notas por tarea.
3. En reventa ejecutar [Trading](trading.md) con `/trading assess` tras comprobar el canal. Categoría `license` para claves, `tool` para comunidad, `resale` para activos y `resource` para los demás recursos. Repetir el alcance exacto. Consultar `/gaming show DOSIER`. Los precios se agrupan por divisa sin convertir. `/gaming rank` filtra la clasificación diaria de Research por comprobaciones vigentes. La prioridad de investigación no habilita operaciones.
4. Ambas rutas generan una tarea `audit-gaming-DOSIER`. Además de [Review](BODIVE_2_CONTINUITY.md), acreditar `platform`, `distribution`, `territory`, `provenance` y `fees`. Para recursos propios añadir `originality`. En reventa añadir `supplier_identity`, `transfer`, `liquidity` y `retail` para claves o `redistribution` para recursos. Usar `/audit note` y `/audit run` solo con pruebas suficientes.
5. Con dictamen favorable ejecutar `/director gaming DOSIER`, `/director next gaming` y `/gaming propose DOSIER TURNO`. Consultar la propuesta con `/gaming show DOSIER`. Cancelar en Director las tareas pendientes que hayan quedado obsoletas.
6. Reventa usa `/director trading ID_OFERTA` y el inventario virtual compartido. Ante revocación solo cabe la baja. El producto propio necesita completar la validación de Research y recibir orden de Director para [Studio](BODIVE_2_CONTINUITY.md). Solo se fabrican formatos compatibles. El producto terminado pasa una segunda evaluación independiente.

## Investigación inicial · 13 de diciembre de 2026 UTC

Hipótesis de recurso propio para estudios pequeños: un cuaderno de siete días sobre procedencia y atribución de recursos antes de lanzar un juego. [Godot](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html) señala la necesidad de conservar avisos de terceros. Hay [una consulta de desarrolladores](https://www.reddit.com/r/gamedev/comments/1sf00rq/how_do_you_track_all_third_party_assets_used/). Se observaron [una hoja de seguimiento desde 12 USD](https://knit-of-shadows.itch.io/indie-game-asset-license-source-tracker) y [una aplicación desde 7 EUR con versión limitada gratuita](https://robertuskin.itch.io/credits-ledger). Son precios ofertados. Sin ventas demostradas, tendencia concluyente ni intención de pago suficiente. Hipótesis propia de 5 EUR con 1 EUR de costes variables, sin validar. Review rechazó el dosier exploratorio aislado. No fabricar ni promocionar. No hay contratos confirmados de reventa de claves.

Reproducción sin red con `python -m unittest discover -s tests -p test_gaming.py`. El contrato de memoria prueba también la propuesta simultánea y el cierre con SQLite y PostgreSQL desechable. Todos los ejemplos aprobados usan datos sintéticos.
