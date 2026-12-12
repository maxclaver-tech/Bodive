# BODIVE 2.0 | Estado de fase 3

12 de diciembre de 2026. Base de la fase 1 en [PR #37](https://github.com/maxclaver-tech/Bodive/pull/37). Consulta la [continuidad](BODIVE_2_CONTINUITY.md) para operar el Director. [Hoja de ruta](BODIVE_2_ROADMAP.md) actualizada. Fase 4 sin iniciar.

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

Los agentes actuales son módulos del mismo proceso. La función de planificación original invoca investigación, análisis y creación bajo demanda. La autonomía recurrente comprobada corresponde a descubrimiento y vigilancia de Gumroad. El agente de tienda opera bajo aprobación. El repositorio carece de un servicio Review independiente.

## Seguimiento de fase 1

La auditoría inicial cubrió GitHub Actions, Render, Supabase y la tienda desde el 29 de noviembre. Su informe detallado se conserva por separado. Reutiliza el inventario y comprueba solo los cambios posteriores. Siguen pendientes la atribución de los avisos de sondeo y la conciliación con las fuentes externas. El diagnóstico local de disponibilidad de fase 1 se mantiene separado de la entrega del Director.
