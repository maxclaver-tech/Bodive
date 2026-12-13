# Conciliación de Finance

## Venta y liquidación

- `/finance observe DOSIER VERSIÓN|- DEPTO PRODUCTO_GUMROAD VENTA` consulta una venta y guarda la huella de sus identificadores. Usar la versión exacta de Studio, o `-` solo sin versión. Comprobar la correspondencia con el dosier y el departamento antes de registrarla. Las observaciones pendientes no generan ingresos.
- `/finance settle VENTA BRUTO COMISIÓN OTROS NETO LÍNEA JUSTIFICANTE [DIVISA ORIGINAL] CONFIRMO` vuelve a consultar la plataforma. Los cuatro importes son céntimos EUR. El propietario debe contrastar el desglose de la liquidación y el abono efectivo. El bruto debe igualar la suma de comisión, otras retenciones y neto. Usar dos referencias distintas e irrepetibles por línea, incluso si un abono agrupa ventas. No introducir datos personales. Para EUR se omiten los dos campos opcionales. En otras divisas son obligatorios el código y las unidades menores originales, por ejemplo `USD 1200`. Usar el contravalor real del extracto, sin conversiones estimadas.
- `/finance refund VENTA DÉBITO JUSTIFICANTE CONFIRMO` comprueba una devolución completa en Gumroad y registra una vez el débito real en céntimos EUR como minoración del cobro. Indicar cero para anular una venta pendiente sin cobro. Nunca ejecuta la devolución ni amplía el presupuesto. Las disputas, devoluciones parciales, datos ambiguos o no coincidentes requieren revisión y quedan fuera de la conciliación automática.
- La venta, moneda y estado se contrastan con Gumroad. Las referencias bancarias las valida el propietario. Si faltan pruebas no confirmar. Mantener la cuota compartida de consultas a tienda. Ni el panel de ventas, ni los escenarios, ni las observaciones de Review acreditan un ingreso.

## Vista provisional multiplataforma

Ejecutar `python -m bodive.cli reconcile-preview eventos.json`. El archivo contiene una lista de objetos con id estable de operación, sale_id, currency (ISO), kind (sale, fee, refund), amount_minor (entero no negativo) y evidence (referencia opaca sin datos personales). No introducir datos de clientes ni secretos. Las monedas no se convierten. Los conflictos se excluyen y requieren revisión. Los totales son provisionales, no prueban cobros ni modifican el libro contable. La normalización de respuestas Gumroad requiere validar los campos del proveedor; no inferir comisiones ausentes.
