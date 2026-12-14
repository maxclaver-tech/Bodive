# Review avanzado · fase 17

Review puede detener trabajo interno. Una aprobación de calidad nunca permite comprar, gastar, contactar ni publicar. Se conservan las autorizaciones separadas y la parada global. La independencia es funcional dentro del mismo servicio y base de datos. Un administrador con control del código o de la base queda fuera de esta garantía.

## Operación

- Consultar `/audit controls`, `/audit history TAREA` y `/audit show INFORME`. Para ejecutar o registrar evidencias seguir [Continuidad](BODIVE_2_CONTINUITY.md#operar-review). La política 2 conserva los pesos y bandas. Un único veto basta incluso con 100 puntos.
- Usar `/audit campaign ID` para examinar contenido, versión, destino, precio, coste y resultados. Se revalida antes de proponer y entregar. Cambios de contenido, promesas sin fundamento, pérdidas, discrepancias o devoluciones pueden bloquear. Registrar resultados y cerrar campañas sigue siendo posible. Consultar `/audit departments` para incidencias, actividad acumulada, decisiones de Director, presupuesto y caja atribuida. Un equipo sin cobros atribuibles carece de base para inferir rentabilidad.
- Los informes son eventos privados. La huella incluye política, entrega, evidencias, incidencias y resultados aplicables. Cambios de vigencia o de política fuerzan un dictamen nuevo. La prueba técnica se reutiliza por archivo, ficha, investigación original y política. Dos correcciones como máximo tras la entrega inicial. Escalar al propietario al agotarlas.
- Director puede encargar o repetir el cálculo. Solo el operador por el canal privado puede aportar pruebas positivas en producción. Para modificar criterios se requiere cambiar el código, incrementar la política y pasar la batería de pruebas. Ningún comando reduce controles.

## Qué se contrasta

| Área | Control y límite |
| --- | --- |
| Studio | Lectura directa de orden, manifiesto y archivo registrado, sin ejecutar ni extraer adjuntos. Contraste de requisitos, coste, dependencias, licencia de uso privado, huellas, ejemplo, navegación, CSV, PDF y XLSX. Las comprobaciones estáticas complementan la prueba humana de uso y seguridad. |
| Research | Mínimo dos dominios de demanda e intención de pago independiente del vendedor. Se agrupan subdominios y se excluyen orígenes comerciales actuales. Caducidad heredada de Research. Se requiere oferta vigente y contraste documentado. Una misma referencia para cuatro controles sensibles bloquea. Los dominios son una aproximación a la independencia. |
| Utilidad y precio | Retener antes de fabricar si dos alternativas ya cubren la ventaja sin carencias independientes, si se detectan promesas de resultados o si el precio supera el doble del máximo de dos o más competidores EUR. Confirmar manualmente las divisas diferentes. Sin conversión implícita. |
| Economía | Recalcular escenarios de 0, 5, 10 y 25 unidades. Umbral inicial de margen del 10 %, contribución positiva con caída de precio del 20 % y saldo positivo a cinco unidades digitales. En reventa contrastar una unidad con los costes y tarifas de Finance. Las estimaciones jamás se anotan como cobros. |
| Trading y Gaming | Contrastar proveedor, cesión, comisiones y liquidez. En Gaming comprobar vigencia de condiciones, plataforma, procedencia, territorio y distribución. Un análisis preliminar de un dosier sin oferta o perfil no habilita una operación. La simulación requiere los registros específicos vigentes. |
| Comercialización | Para Studio, exigir candidato íntegro y vigente. En Gumroad se contrasta la vinculación mediante la huella registrada en el panel. Las fichas históricas sin vínculo requieren identificación manual. Se conservan los circuitos supervisados de retirada y reembolso. |
| Posventa | Las incidencias abiertas suspenden la elegibilidad. Separar cortes acumulados por canal de los cobros conciliados. Desde diez liquidaciones reales únicas de la misma versión, usar el mayor entre el coste unitario previsto y el coste observado por comisiones, otras deducciones y devoluciones sobre el bruto. Solo puede endurecer la evaluación. |

Los umbrales son hipótesis iniciales. Revisar falsos positivos y negativos con cohortes reales antes de cambiarlos. Verificar los originales, el alcance de derechos y las afirmaciones por separado. Las referencias aportadas son declaraciones del operador.

## Regresión

Ejecutar `python3.12 -m unittest discover -s tests -v` en aislamiento. El flujo CI incluye PostgreSQL desechable y Chrome. En `tests/test_review_advanced.py` se conservan el rechazo de la oferta de 120 EUR ante una caída de precio y la simulación de calibración sin apuntes. La prueba de capacidad usa 140 EUR para aislar el límite presupuestario. Marketing comprueba que la falta de ofertas impide avanzar y que aportar una comparación y contrastar de nuevo permite continuar.
