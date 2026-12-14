# Studio · fabricación y mantenimiento

## Flujo privado

1. Consultar `/research report DOSIER` y la cartera de Director. Se necesita un producto digital con necesidad recurrente, margen estimado positivo, prioridad vigente y sin bloqueos de Research. Gaming conserva su control previo. Una ficha de referencia o un encargo de texto libre no habilitan producción.
2. Asignar `/director research DOSIER`, reclamar el turno y documentar la comprobación de las fuentes. Tras completarla, pedir `/director studio DOSIER [en|dual]`. La opción por defecto es `en`. Cada dosier admite un producto. La variante pertenece a la orden, no abre otra línea. El ciclo automático conserva sus límites y su requisito adicional de confianza media.
3. `/director next studio`, `/studio prototype TAREA TURNO` y `/studio build TAREA TURNO`. El prototipo fija requisitos, público, evidencia, dependencias, ficheros y ejemplo. Un cambio de informe o generador invalida el prototipo. Se comprueba cada entrega, incluso cuando se reutilizan documentos fijos. El mismo turno devuelve el resultado guardado.
4. `/studio catalog`, `/studio show PRODUCTO VERSIÓN`, `/studio changes PRODUCTO VERSIÓN` y `/studio download PRODUCTO VERSIÓN`. El ZIP exterior es privado. Conservar su ficha junto con el dictamen. Solo el paquete interior se considera candidato. Nunca distribuir archivos sueltos. Los cambios se miden por bytes y pueden incluir fechas internas de PDF o Excel.
5. `/director next review` y `/audit run TAREA TURNO`. Review contrasta la orden, los requisitos, el inventario, las huellas ensayadas, la guía y las fórmulas sin ejecutar el paquete. El inventario de licencia cubre los archivos de la edición y limita la entrega a revisión interna. Registrar el soporte de titularidad o licencia de todos los archivos con `/audit note TAREA rights REFERENCIA | comprobación`. Registrar denegaciones como `denied`. No heredar permisos entre versiones. La publicación exige autorización separada.

## Biblioteca y límites

| Receta | Componentes y prueba manual |
| --- | --- |
| Rentabilidad por cliente, en | Libro Excel, guía PDF, aplicación local imprimible, programa Python y CSV, componente web, demostración SVG e instrucciones. Cambiar las revisiones de tres a cero. La cuota para mantener 45 por hora baja de 735 a 600. |
| Rentabilidad por cliente, dual | El mismo paquete con calculadora y guía rápida adicionales en español. Excel, PDF, demostración, complemento y programa permanecen en inglés. |
| Cuaderno de práctica, en | Guía PDF, ejercicio de siete días en Markdown e instrucciones. No admite la opción dual. |

Los módulos son plantillas locales de código mantenido. El complemento `bodive-rate.js` registra `<bodive-rate>` y carga su calculadora adyacente en un marco aislado. No se instala nada en sitios externos. Los cálculos web y CSV redondean los empates al par. La cuota necesaria se redondea al alza. El resultado representa contribución antes de impuestos y gastos generales.

Las versiones de ReportLab y openpyxl se contrastan con las probadas. Al actualizar, revisar también el plan de componentes y la lista independiente de Review. Ensayar antes de cambiar huellas. Solo se reutiliza en memoria una pareja fija de libro y guía sin datos personales. El tiempo mide generación, pruebas y ZIP interior. El coste mide gasto directo nuevo, sin estimar trabajo humano ni atribuir alojamiento. Límite de 500 000 bytes por paquete.

## Posventa y correcciones

- Registrar `/studio issue PRODUCTO VERSIÓN TIPO ref-ID`. Tipos admitidos `calculation`, `guide`, `compatibility`, `license`, `usability`. Usar una referencia privada de 6 a 60 caracteres tras el prefijo, sin datos personales. Máximo 20 por versión. Repetir la misma referencia y tipo no duplica el registro.
- Consultar `/studio service PRODUCTO VERSIÓN`. Una incidencia pendiente invalida la aprobación vigente. Solo Review puede valorarla. Con la misma referencia, usar `/audit note TAREA defect ref-ID | reproducción` o indicar `critical`, `misleading`, `risk` o `denied` según proceda. Para descartar un aviso infundado usar `dismiss` y justificarlo. Actualizar con `/audit run TAREA`. Un descarte no borra defectos ni concede derechos. Las incidencias no envían mensajes a compradores.
- Solo ante petición de Review, corregir código y añadir prueba de regresión. Revalidar Research y pedir `/director revise DOSIER [en|dual]`. Repetir desde el prototipo. Se conserva la variante previa si se omite. Máximo dos correcciones. El vínculo al nuevo dictamen no acredita por sí mismo la resolución.
- Pruebas aisladas con `PYTHONPATH=tests:. python3.12 -m unittest test_studio test_studio_kit test_review -v`. La prueba de Chrome es obligatoria en GitHub Actions. No usar credenciales reales ni bases compartidas para las simulaciones.
