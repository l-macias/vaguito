# ADR-0010: Economic governance

## Estado

En validacion.

## Contexto

Vaguito requiere ejecutar operaciones de inteligencia
artificial sin generar gastos adicionales.

La disponibilidad de un modelo no demuestra gratuidad
ni suficiencia de cuota.

## Decision

- Administrar politicas por modelo y operacion.
- Denegar operaciones sin politica vigente.
- Denegar costos desconocidos, pagos y revocados.
- Separar autorizacion de pruebas e inferencia.
- Configurar grupos de cuotas compartidas.
- Utilizar ventanas locales de 60 segundos y 24 horas.
- Reservar cuota antes del despacho.
- Revalidar la politica antes del despacho.
- Registrar consumo reservado, contabilizado y real.
- No liberar cuota de operaciones enviadas.
- Bloquear grupos ante consumos desconocidos o excesivos.
- Impedir reasignaciones de grupos que eludan contadores.
- Auditar modificaciones administrativas economicas.
- Detectar retrocesos del reloj del sistema.

## Concurrencia

Las escrituras economicas adquieren una fila
de coordinacion antes de evaluar o modificar cuotas.

La coordinacion se realiza dentro de una transaccion.

No se ejecutan solicitudes externas mientras
se mantiene la transaccion economica.

La serializacion global es aceptable inicialmente
para SQLite y una carga domestica reducida.

## Contabilizacion

Las estimaciones son conservadoras.

El consumo contabilizado nunca es inferior al
consumo reservado durante la ventana correspondiente.

Un consumo real superior incrementa la contabilizacion
y bloquea preventivamente el grupo.

Una operacion enviada sin conciliacion durante
mas de un minuto bloquea nuevas reservas del grupo.

Las reservas no enviadas pueden cancelarse.

## Seguridad

La politica economica no reemplaza la autorizacion
administrativa, la disponibilidad ni las capacidades.

Las pruebas tecnicas pueden tener una autorizacion
economica independiente de la inferencia normal.

La clasificacion free_confirmed representa una
confirmacion administrativa, no una certificacion
automatizada del proveedor.

Mantener la facturacion externa deshabilitada.

## Limitaciones

Las ventanas locales no reproducen necesariamente
las ventanas exactas de cada proveedor.

El consumo externo al sistema no se contabiliza
automaticamente.

Los grupos estan asociados a proveedores locales.

La representacion de multiples restricciones
superpuestas requiere evolucion del motor.

El mecanismo de despacho no elimina por si solo
la ventana entre la autorizacion y el envio externo.

La contabilizacion de sesiones Live requiere
un mecanismo de consumo continuo.

## Consecuencias

El motor futuro debera reservar y revalidar cuota
antes de cada operacion externa.

Las operaciones de inferencia siguen sin existir.

La recuperacion administrativa de reservas pendientes
debe implementarse antes del uso habitual del motor.

El downgrade elimina la informacion economica
y el historial de consumo.

## Validacion

Decision aceptada.

Pruebas seleccionadas aprobadas.

Migracion y correspondencia ORM validadas.

Configuracion economica real y auditoria operativas.

Las llamadas externas permanecen pendientes de
integracion con el gateway de inferencia.

La gratuidad del proveedor requiere confirmacion
actual antes de autorizar operaciones reales.
