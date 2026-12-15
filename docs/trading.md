# Trading · reventa digital simulada

El supervisor privado admite `/trading help`. La CLI local permite ensayos en modo simulación. Se reutilizan los dosieres de Research, los eventos de la base existente y los turnos de Director. Sin conectores de compra, pagos, publicación, contacto o criptomonedas. Cada propuesta autoriza **0 EUR reales**.

## Fase 20 · Decidir antes de simular

- `/trading categories` y `/trading guide CATEGORÍA` recuperan siete fichas privadas con fuente y fecha. Revalidar condiciones antes de considerar un activo y refrescar las referencias tras 30 días. Reutilizar `/research library trading` y `/research intel DOSIER`. Una guía no acredita titularidad, demanda ni autorización.
- `/trading sources DOSIER` ordena proveedores por documentación disponible y precio en EUR. Verificar identidad, cadena de facturas, unidad exacta, restricciones de territorio y canal y vigencia. Registrar tres URL distintas de un mismo proveedor. Quedan fuera las señales de intención del vendedor, de dominios de ofertas y sus subdominios. Marcar en Research cualquier afiliación o riesgo que el filtro de dominio no detecte.
- `/trading analyze ID` muestra el dictamen vigente, exposición a pérdida total, rentabilidad simulada, margen, precio de equilibrio y diferencias por mercado. Los comparables son precios solicitados. Se aplica el mismo tarifario como sensibilidad. Para validar otro canal, registrar sus condiciones y costes documentados y repetir la evaluación. Nunca se declara arbitraje ejecutable. El plazo teórico redondea hacia arriba 30 × ofertados / vendidos bajo rotación constante. Sin ventas queda desconocido. No usarlo como garantía.
- `/trading compare ID ID` admite hasta cinco ofertas. Solo propone opciones con Review vigente, Finance recalculado y capacidad. Para diversificar sugiere otra categoría y otro proveedor. `/trading trace ID` enlaza la oferta, fuentes, huella, revisión, dictamen del lote y fechas de entrada y salida. Las evaluaciones anteriores al filtro 2 conservan el historial y requieren nueva evaluación para operar.
- `/trading portfolio` separa reservas de propuestas activas, exposición abierta y uso acumulado. Las ventas virtuales no reponen el límite. Cancelar propuestas caducadas con Director. Las pérdidas simuladas, desviaciones negativas, rotación incierta o superior a 180 días y riesgo de pérdida reducen la prioridad. No se aprende ningún permiso. El historial es exclusivamente simulado.

## Investigación limitada del 15 de diciembre de 2026

| Categoría | Condición que debe comprobarse |
| --- | --- |
| Dominios | [OVHcloud](https://www.ovhcloud.com/es-es/domains/tld/com/) y [Sedo](https://sedo.com/es/que-ofrece-sedo/price-list-for-services/). Contrastar titularidad, transferibilidad, marcas, caducidad y mínimos por extensión. |
| Licencias | [Adobe](https://helpx.adobe.com/x-productkb/policy-pricing/transfer-product-license.html) exige revisar el tipo y la cesión. Excluir sus ediciones educativas. |
| Software | [GPLv3](https://www.gnu.org/licenses/gpl-3.0.html). Verificar condiciones de redistribución, fuentes, avisos y dependencias de cada entrega. |
| Marca blanca | [ResellerClub](https://inprod.resellerclub.com/domain-reseller/faq) requiere depósito para empezar. Descartado en esta fase. |
| Gráficos | [Envato Elements](https://help.elements.envato.com/hc/en-us/articles/360000621803-Prohibited-Usage-of-Envato-Items) restringe la redistribución de archivos como recursos independientes. |
| Educación | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) permite usos comerciales con condiciones. Comprobar licencia, atribución, cambios y terceros por pieza. |
| Reventa | [Gumroad](https://gumroad.com/help/article/155-things-you-cant-sell-on-gumroad) restringe la reventa de creaciones ajenas. Excluido para esta actividad aunque el proveedor ofrezca derechos. |

`/trading benchmark` reproduce la simulación con registro .com de 8,49 EUR, renovación de 14,29 EUR y comisión de 15 % en Hacer oferta, categoría I, precio mínimo 20 EUR. Antes de impuestos y otros costes. A una venta hipotética de 20 EUR corresponden +8,51 EUR sin renovar y −5,78 EUR tras una renovación. A 30 EUR serían +17,01 EUR y +2,72 EUR. No hay un dominio identificado, comprador, liquidez documentada ni propuesta aprobada. Descartar la adquisición.

## Evaluar una oportunidad

1. Abrir un dosier solo si se justifica la demanda y existe una hipótesis de margen. En `/research brief` elegir `resale`. Usar céntimos EUR para precio de venta, coste unitario total estimado con comisiones y gastos fijos atribuibles a una unidad.
2. Registrar con `/research source` identidad (`supplier`), condiciones (`rights`) y precio de adquisición (`offer`) del mismo proveedor. Añadir ofertas comparables externas en EUR, necesidades e intención de pago de al menos dos dominios ajenos al proveedor. Registrar también restricciones (`denied`) y riesgos (`risk`). Consultar `/trading sources DOSIER`. Los enlaces son referencias declaradas. Requieren contraste documental, incluso si coinciden los dominios.
3. Ejecutar el siguiente comando. La referencia es una URL pública o un identificador privado `ref-…` que documente comisiones y liquidez. No enviar claves ni datos personales.

```text
/trading assess DOSIER CATEGORÍA URL_PROVEEDOR URL_DERECHOS URL_COSTE PB FIJO MÍNIMO FRAUDE PÉRDIDA DERECHOS VENDIDOS OFERTADOS REF | alcance, territorio y canal
```

Categorías admitidas: `software`, `graphics`, `education`, `license`, `resale`, `resource`, `domain`, `white_label`, `tool`, `other`. Riesgos: `low`, `medium`, `high`, `unknown`. Derechos: `explicit`, `denied`, `unknown`. La liquidez es la fracción vendida de una misma cohorte en 30 días. Usar `- -` si se desconoce. No equivale a una probabilidad de venta.

Finance aplica el mayor entre el mínimo y la comisión porcentual redondeada al céntimo superior más la tarifa fija. 100 puntos básicos (PB) equivalen al 1 %. La exposición suma adquisición, fijos y el exceso positivo del coste unitario declarado sobre adquisición y comisión. El neto descuenta exposición y comisión. Incluir renovaciones, impuestos aplicables y costes de transferencia en las hipótesis. También se calcula el neto si el precio cae un 20 %.

## Revisar y simular

- `/trading list` ordena las últimas evaluaciones. `/trading show ID` muestra fuentes, riesgos, comparación, escenarios y dictamen vigente. `/trading prices DOSIER` calcula cambios por URL y moneda a partir de las actualizaciones de Research. No hay sondeo de proveedores.
- Cada evaluación pasa por Finance y genera o reutiliza la tarea `audit-trading-DOSIER`. Reclamar con `/director next review`. Además de las comprobaciones generales de [Review](BODIVE_2_CONTINUITY.md), documentar identidad y procedencia, transferencia de la unidad exacta, comisiones y cohorte mediante `/audit note TAREA TIPO REF | justificación`. Emitir `/audit run TAREA TURNO` o `/audit run TAREA` en revisiones sucesivas.
- Se exige fraude bajo, pérdida baja o media, derechos explícitos, demanda independiente, ventas de referencia, precio respaldado y neto positivo. Las notas no eliminan vetos. Cambios de fuentes, tarifas o condiciones invalidan el dictamen previo. Actualizar con `assess` y volver a revisar. Ofertas y condiciones caducan a los 30 días. Cancelar propuestas obsoletas con `/director cancel trade-ID`.
- Solo con dictamen vigente favorable, `/director trading ID` crea la propuesta virtual. Usar `/director next trading` y `/trading enter ID TURNO`. Máximo un lote abierto, una entrada por evaluación y 100 EUR virtuales acumulados sin reciclar ventas.
- Consultar `/trading inventory`. Cerrar con `/trading sell ID PRECIO DÍAS` o registrar la pérdida total con `/trading writeoff ID DÍAS`. Si caduca la evidencia o se revocan derechos solo queda la baja. `/trading results` muestra neto, desviaciones, bajas y plazo medio simulados, separados del libro real.
