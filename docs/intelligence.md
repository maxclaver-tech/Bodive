# Research · inteligencia comercial

Research reutiliza los dosieres, fuentes y muestras de la fase 3, el catálogo de Studio, la revisión de Gaming, las ofertas de Trading, las campañas y la caja de Finance. La investigación avanzada puede ajustar prioridades. El informe no concede derechos, permisos ni presupuesto.

## Uso privado

| Comando | Resultado |
| --- | --- |
| `/research library` o `/research library studio` | Fichas públicas de referencia para studio, trading y gaming con fecha de consulta. No se cargan como proyectos reales. |
| `/research pulse` | Cambios de la última muestra de descubrimiento frente a las anteriores del mismo tema. El proceso diario existente conserva sus cuotas y activación opcional. |
| `/research intel DOSIER` | Evalúa una ficha justificada con `/research brief`. Devuelve hipótesis, procedencia, fechas, señales, confianza, límites, riesgos y resultado económico. |
| `/research compare ID1 ID2` | Ordena de dos a cinco dosieres distintos por bloqueo, prioridad de investigación e impacto adverso por unidad. |
| `/research archive HUELLA [PÁGINA]` | Recupera el informe fechado e inmutable. Telegram muestra una página por petición. En la CLI de simulación se obtiene el objeto íntegro sin página. |
| `/company cases` | Avisos persistentes. Para contrastarlos abrir el informe actual. El acuse de lectura no aprueba acciones. |

La ficha básica se mantiene separada para que los cambios analíticos no invaliden por sí mismos una entrega de Studio. Las observaciones conservan la evidencia original. Los informes idénticos comparten huella. Los eventos `research_intel` no vuelven a activar el supervisor. Las señales nuevas sí lo activan. El sistema no descarga URL aportadas por usuarios ni realiza consultas adicionales de pago.

## Añadir evidencia

Usar `/research source` para necesidad, intención, ofertas, proveedor, derechos, denegación y riesgos. Para una serie adicional usar `/research signal ID TIPO AAAA-MM-DD REGIÓN SERIE VALOR URL | evidencia`. Indicar dos letras mayúsculas de región o ZZ si se desconoce, un identificador breve en minúsculas y una URL pública HTTPS sin parámetros. No incluir datos personales ni credenciales. Máximo 150 señales adicionales por dosier.

| Tipo | Interpretación y vigencia |
| --- | --- |
| segment | Valor `-`. Anotar una necesidad o intención con igual fecha y URL, una vez. 365 días. |
| channel, barrier | Valor `-`. Documentar una vía de distribución o una barrera de entrada. 90 días. Registrar prohibiciones de reventa como `denied` en la ficha básica. |
| technology | Valor de versión comparable dentro de una serie del mismo origen. 90 días. Detecta cambios, sin inferir su impacto. |
| population | Población entera positiva de referencia y periodo en la nota. 1 460 días desde la fecha indicada. Se ilustran alcances supuestos del 0,01 % y 0,1 %. No son estimaciones de compradores. |
| monthly | Primer día de un mes completo, recuento entero y método constante por región, serie y origen. Se requieren los 24 meses completos anteriores. Se marca un mes si supera o iguala el 125 % de la media en ambos periodos y es positivo. |

## Criterios iniciales

- El pulso compara hasta 32 capturas en 30 días. Requiere una muestra actual de menos de 24 horas y una anterior válida. Dos enlaces nuevos sobre el mismo problema justifican estudiar la conversación. No prueban demanda.
- Se consideran indicios emergentes si las referencias únicas de los últimos 90 días duplican las de los 90 anteriores, con al menos dos anteriores, dos sitios recientes e intención reciente. Las anotaciones geográficas requieren dos sitios e intención en el mismo segmento y región conocida. Los sitios de las ofertas y proveedores vigentes se excluyen del recuento de compradores. Un dominio distinto no garantiza independencia.
- Se comparan las dos últimas ofertas de la misma URL en igual divisa explícita. Avisar desde un 15 % de cambio o al pasar de gratis a pago. El símbolo $ sin moneda confirmada se conserva aparte. Riesgo de saturación si al menos tres dominios y el 75 % de los observados cubren la ventaja. Los anuncios no prueban ventas. Revisar `refresh` y contrastar solo referencias caducadas o modificadas.
- Director suma un punto por emergencia y otro por señal geográfica, resta dos por saturación y dos por barreras, con ajuste mínimo de −3. La comparación descuenta riesgos adicionales y conserva los vetos. Las alertas iguales se deduplican por dosier y contenido. Se mantienen los límites del ciclo y los avisos privados opcionales.
- El análisis por canal usa la última medición de cada campaña sin sumar cortes acumulativos. Se separan pedidos declarados, atribuciones retenidas y liquidaciones. Un saldo de muestra positivo exige tres liquidaciones, saldo positivo por dosier y ausencia de devoluciones, reservas en el dosier y bloqueos. No acredita rentabilidad global.

## Piloto del 14 de diciembre de 2026

Las [tres fichas y sus 13 referencias](../bodive/market_library.json) son una fotografía fechada. Se contrastaron ofertas y condiciones sin compras, contactos ni cambios de precio. La [plantilla existente](https://wedgepress.com/p/client-profitability-tracker-for-freelancers-google-sheets-and-excel/) de un competidor ya calcula la tarifa efectiva por cliente. Para Studio, probar si medir revisiones adicionales mejora una decisión de renovación. Para Trading, mantener la reventa de Someka bloqueada por falta de permiso escrito. Para Gaming, contrastar el valor frente a los competidores que ya automatizan la revisión de créditos. Ninguna vía acredita demanda pagadora suficiente.

Repetir sin red con `PYTHONPATH=tests:. python3.12 -m unittest test_intelligence -v`. El piloto histórico fija la fecha de evaluación para que el vencimiento normal de las ofertas no altere los resultados de la prueba.
