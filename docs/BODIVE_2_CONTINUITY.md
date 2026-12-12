# BODIVE 2.0 | Continuidad

Empieza por [estado](BODIVE_2_STATUS.md) y [hoja de ruta](BODIVE_2_ROADMAP.md).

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
