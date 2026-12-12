# BODIVE 2.0 | Continuidad

Empieza por [estado](BODIVE_2_STATUS.md) y [hoja de ruta](BODIVE_2_ROADMAP.md).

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
