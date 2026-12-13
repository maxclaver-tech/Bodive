# Trading · reventa digital simulada

El supervisor privado admite `/trading help`. La CLI local permite ensayos en modo simulación. Se reutilizan los dosieres de Research, los eventos de la base existente y los turnos de Director. Sin conectores de compra, pagos, publicación, contacto o criptomonedas. Cada propuesta autoriza **0 EUR reales**.

## Evaluar una oportunidad

1. Abrir un dosier solo si se justifica la demanda y existe una hipótesis de margen. En `/research brief` elegir `resale`. Usar céntimos EUR para precio de venta, coste unitario total estimado con comisiones y gastos fijos atribuibles a una unidad.
2. Registrar con `/research source` identidad (`supplier`), condiciones (`rights`) y precio de adquisición (`offer`) del mismo proveedor. Añadir ofertas comparables externas en EUR, necesidades e intención de pago de al menos dos dominios ajenos al proveedor. Registrar también restricciones (`denied`) y riesgos (`risk`). Consultar `/trading sources DOSIER`. Los enlaces son referencias declaradas. Requieren contraste documental, incluso si coinciden los dominios.
3. Ejecutar el siguiente comando. La referencia es una URL pública o un identificador privado `ref-…` que documente comisiones y liquidez. No enviar claves ni datos personales.

```text
/trading assess DOSIER CATEGORÍA URL_PROVEEDOR URL_DERECHOS URL_COSTE PB FIJO MÍNIMO FRAUDE PÉRDIDA DERECHOS VENDIDOS OFERTADOS REF | alcance, territorio y canal
```

Categorías admitidas: `license`, `resale`, `resource`, `domain`, `white_label`, `tool`, `other`. Riesgos: `low`, `medium`, `high`, `unknown`. Derechos: `explicit`, `denied`, `unknown`. La liquidez es la fracción vendida de una misma cohorte en 30 días. Usar `- -` si se desconoce. No equivale a una probabilidad de venta.

Finance aplica el mayor entre el mínimo y la comisión porcentual redondeada al céntimo superior más la tarifa fija. 100 puntos básicos (PB) equivalen al 1 %. La exposición suma adquisición, fijos y el exceso positivo del coste unitario declarado sobre adquisición y comisión. El neto descuenta exposición y comisión. Incluir renovaciones, impuestos aplicables y costes de transferencia en las hipótesis. También se calcula el neto si el precio cae un 20 %.

## Revisar y simular

- `/trading list` ordena las últimas evaluaciones. `/trading show ID` muestra fuentes, riesgos, comparación, escenarios y dictamen vigente. `/trading prices DOSIER` calcula cambios por URL y moneda a partir de las actualizaciones de Research. No hay sondeo de proveedores.
- Cada evaluación pasa por Finance y genera o reutiliza la tarea `audit-trading-DOSIER`. Reclamar con `/director next review`. Además de las comprobaciones generales de [Review](BODIVE_2_CONTINUITY.md), documentar identidad y procedencia, transferencia de la unidad exacta, comisiones y cohorte mediante `/audit note TAREA TIPO REF | justificación`. Emitir `/audit run TAREA TURNO` o `/audit run TAREA` en revisiones sucesivas.
- Se exige fraude bajo, pérdida baja o media, derechos explícitos, demanda independiente, ventas de referencia, precio respaldado y neto positivo. Las notas no eliminan vetos. Cambios de fuentes, tarifas o condiciones invalidan el dictamen previo. Actualizar con `assess` y volver a revisar. Ofertas y condiciones caducan a los 30 días. Cancelar propuestas obsoletas con `/director cancel trade-ID`.
- Solo con dictamen vigente favorable, `/director trading ID` crea la propuesta virtual. Usar `/director next trading` y `/trading enter ID TURNO`. Máximo un lote abierto, una entrada por evaluación y 100 EUR virtuales acumulados sin reciclar ventas.
- Consultar `/trading inventory`. Cerrar con `/trading sell ID PRECIO DÍAS` o registrar la pérdida total con `/trading writeoff ID DÍAS`. Si caduca la evidencia o se revocan derechos solo queda la baja. `/trading results` muestra neto, desviaciones, bajas y plazo medio simulados, separados del libro real.
