# Director · gestión de cartera

El supervisor privado conserva los permisos existentes. En simulación se admite el mismo lenguaje mediante `bodive company`. Todos los importes internos son céntimos EUR. Un supuesto no es caja y una propuesta no mueve fondos.

## Supervisión

| Comando privado | Qué comprobar |
| --- | --- |
| `/company board` | Metas UTC, neto y reservas, capacidad, bloqueos, tareas por equipo, avisos y próximos pasos. |
| `/company portfolio` | Todos los dosieres y último catálogo Gumroad en caché, separado del catálogo de Studio. El contador de tienda no acredita cobros. Ver fechas y cobertura en `/shop report`. |
| `/company portfolio DOSIER` | Prioridad, revisión de cartera, riesgos, versión de Studio, campañas, caja, escenarios y desviación. Un dosier antiguo puede carecer de ficha de Research. |
| `/company invest DOSIER CÉNTIMOS UNIDADES` | Simula de 1 a 10 000 céntimos adicionales y de 1 a 1 000 unidades digitales. Exige margen adverso positivo, dictamen vigente, techo de reinversión de Finance y ausencia de bloqueos para pasar a estudio del propietario. No crea una solicitud ni reserva dinero. |
| `/company cancel DOSIER REVISIÓN CONFIRMO` | Cancela el trabajo interno de crecimiento, preserva pruebas, tareas históricas, permisos y conciliación. Impide nuevos turnos vinculados salvo Review y Finance, y nuevas campañas y entregas de Marketing. Esperar si hay un turno vinculado en curso. |
| `/company reopen DOSIER REVISIÓN CONFIRMO` | Reabre con la revisión actual del dosier. No repite entregas ni levanta vetos. |
| `/company pending` y `/company cases` | Contrastar solicitud, alcance y vencimiento con el estado actual. Acusar lectura con `/company seen ID` no autoriza. Los avisos privados siguen siendo optativos. |

Cancelar se limita a la cartera interna. Las publicaciones existentes, autorizaciones independientes, tareas genéricas sin vínculo y campañas ya iniciadas requieren su gestión específica. Para parar todo el supervisor usar el procedimiento de emergencia existente. Confirmar siempre el ID completo en cartera.

## Política inicial

- **Día**. Cerrar al menos una tarea cuando haya trabajo justificado. **Semana desde el lunes**. Preparar una campaña privada para un producto con Review vigente, creada esta semana y todavía abierta. **Mes**. Al menos un cobro atribuido y retenido liquidado este mes, neto mensual y acumulado positivos y sin reservas. Las metas sirven para medir avance. No generan trabajo de relleno. Las devoluciones revierten la atribución y afectan al neto cuando se registran.
- **Economía**. Para una unidad, contrastar cero ventas, el precio base y un precio un 20 % inferior. Research aporta los costes unitarios con comisiones y la exposición conservadora, que incluye reservas. Trading usa su cálculo de comisiones y exposición virtual. Para comparar con el libro por dosier digital se supone una unidad por liquidación y se resta el fijo original una vez. Sin liquidación la desviación queda sin calcular. Conciliar gastos comunes y ventas de varias unidades antes de interpretar el resultado.
- **Turnos**. Primero incidencias, revisión, aprendizaje y conciliación. Para crecimiento, ajustar la prioridad de Research según audiencia y fallos, luego sumar 2 por un neto adverso de al menos 10 EUR, sumar 1 si es positivo e inferior a 10 EUR o restar 2 en los demás casos. Sumar 1 por resultado liquidado positivo sin devolución. Mantener el cero y acotar el resto a 1–12. Restar 3 por turno asignado al receptor y desempatar por impacto y clave estable. Los departamentos ejecutan sus rutinas. Registrar la huella del plan en el ciclo y reutilizar el contenido si se repite.
- **Excepciones**. Suspender crecimiento automático con presupuesto agotado, pérdidas tras liquidar, devoluciones, alertas de conciliación o dos variantes maduras retiradas con al menos 100 clics cada una sin liquidaciones ni cobros pendientes. Conservar revisión, conciliación y correcciones técnicas salvo cancelación expresa del crecimiento. Con poca muestra, investigar. La cancelación definitiva de la línea interna exige confirmación y es reversible.
- **Capacidad**. Cuatro decisiones por pasada, 32 diarias, tres turnos simultáneos, una fabricación al día y dos campañas abiertas como máximo. Se conserva la ventana de Research de 16 dosieres recientes, además del catálogo y los vínculos activos. Consultar por ID para examinar un dosier fuera de ventana. Revisar huecos y bloqueos antes de abrir nuevas líneas. No hay un proceso periódico adicional ni llamadas a modelos.

Para repetir la prueba usar `PYTHONPATH=tests:. python3.12 -m unittest test_strategy -v` con las dependencias del repositorio. La suite completa de CI añade carreras en PostgreSQL desechable y SQLite. Nunca configurar el reinicio de la base de pruebas sobre producción.
