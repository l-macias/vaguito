# ADR-0012: Reservation Recovery

## Estado

En validacion.

## Contexto

Una interrupcion inesperada puede dejar reservas
economicas sin cancelar o conciliar.

No es seguro asumir que una solicitud despachada
no fue recibida por el proveedor.

La recuperacion debe preservar las restricciones
economicas y evitar reejecuciones automaticas.

## Decision

- Reutilizar el usage ledger existente.
- Identificar reservas mediante su UUID persistente.
- Exponer consultas administrativas por proveedor.
- Permitir filtrado por estado y resultados acotados.
- Exigir confirmacion administrativa de ejecucion detenida.
- Exigir antiguedad minima de recuperacion.
- Respetar la ventana economica existente.
- Cancelar reservas vencidas no despachadas.
- Conciliar reservas despachadas como consumo desconocido.
- Preservar el consumo contabilizado.
- Bloquear grupos ante consumo desconocido.
- Mantener intactos los estados terminales.
- Registrar recuperaciones mediante auditoria.
- Reutilizar la coordinacion transaccional economica.

## Idempotencia

Una reserva terminal no se modifica nuevamente.

La recuperacion repetida devuelve already_terminal.

No se generan nuevas conciliaciones ni eventos
de recuperacion para estados previamente resueltos.

La idempotencia de recuperacion no equivale a
idempotencia de solicitudes externas.

## Concurrencia

Las recuperaciones utilizan la misma coordinacion
economica que las reservas y conciliaciones normales.

La modificacion de la reserva, el bloqueo del grupo
y la auditoria forman parte de una transaccion.

Dos recuperaciones concurrentes deben producir
una unica transicion efectiva.

## Seguridad

La confirmacion offline es administrativa.

Todavia no existe un mecanismo que compruebe
automaticamente todos los ejecutores activos.

La antiguedad por si sola no demuestra abandono.

No se permite recuperar consumo desconocido
como si el proveedor hubiera informado cero tokens.

No se reejecutan solicitudes automaticamente.

Las referencias administrativas no deben incluir
credenciales ni contenido privado.

## Limitaciones

No existe recuperacion automatica al iniciar.

No existe coordinacion distribuida de ejecutores.

La identidad de solicitud externa todavia no
se vincula a un identificador idempotente persistente.

No se permite corregir posteriormente un consumo
desconocido mediante una evidencia externa.

La infraestructura transaccional compartida se
reutiliza mediante herencia de repositorios.

## Consecuencias

El incremento 02.2A habilita la recuperacion
administrativa conservadora.

El incremento 02.2B debera completar la autorizacion
atomica de despacho y la correlacion de solicitudes.

No se requieren migraciones de base de datos.

No se habilita inferencia externa.

## Validacion

Decision aceptada.

Implementacion validada localmente.

La recuperacion administrativa permanece
condicionada a la confirmacion de ejecutores detenidos.

Pendiente validacion integral mediante CI.
