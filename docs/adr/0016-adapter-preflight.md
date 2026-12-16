# ADR-0016: Adapter Preflight and Prepared Execution

## Estado

En validacion.

## Contexto

Los adaptadores pueden detectar errores locales
despues del despacho economico.

Esto puede provocar reservas y bloqueos
innecesarios sin realizar solicitudes externas.

La resolucion repetida de credenciales puede
introducir inconsistencias entre preparacion
y ejecucion.

## Decision

- Separar preparacion local y transporte externo.
- Validar limites antes de construir solicitudes.
- Incorporar PreparedTextExecution.
- Incorporar TextExecutionPreparer.
- Permitir registros con preflight obligatorio.
- Exigir preflight en el registro operativo Gemini.
- Resolver perfiles antes de reservar recursos.
- Validar configuracion de generacion localmente.
- Resolver credenciales durante la preparacion.
- Validar formato de credenciales.
- Preparar solicitudes sin abrir conexiones.
- Ejecutar operaciones preparadas solamente
  despues del despacho autorizado.
- Impedir reutilizacion de operaciones
  Gemini previamente preparadas y ejecutadas.
- Mantener identidad persistente de solicitudes.
- Incorporar Composition Root operativo.
- Mantener compatibilidad con adaptadores
  simulados existentes.

## Seguridad economica

Los errores locales de preparacion no crean
reservas economicas.

Las solicitudes externas requieren despacho
previamente confirmado.

Los errores posteriores al despacho conservan
la conciliacion economica conservadora.

No se realizan reintentos automaticos.

Los excesos de consumo se contabilizan
y provocan bloqueo preventivo.

## Credenciales

La credencial resuelta permanece temporalmente
en la operacion preparada.

No se persiste en el usage ledger.

La validacion local no demuestra que el
proveedor acepte la credencial.

La validacion local no confirma gratuidad.

## Limitaciones

Los constructores de bajo nivel conservan
compatibilidad con adaptadores sin preflight.

La composicion operativa debe utilizarse
obligatoriamente desde futuros puntos de entrada.

La rotacion externa de secretos no esta
coordinada atomicamente con el despacho.

La operacion preparada no constituye por si
misma una autorizacion de ejecucion.

Los adaptadores siguen siendo componentes
internos de confianza.

## Testing

Utilizar el adaptador Gemini real con
HTTPX MockTransport y SQLite temporal.

Comprobar que el estado de la reserva
sea dispatched al enviar una solicitud.

Comprobar errores locales, duplicados,
concurrencia, timeouts y consumo desconocido.

## Consecuencias

No se requieren migraciones.

No se incorporan dependencias.

La inferencia externa permanece deshabilitada
hasta confirmar las condiciones economicas
y las restricciones reales del modelo.

## Validacion final

Decision aceptada.

Preflight integrado y validado.

Los errores locales de preparacion no
generan reservas economicas.

El despacho persistente se comprueba
antes de iniciar el transporte HTTP.

La proteccion contra duplicados y
la conciliacion economica fueron validadas.

Pendiente validacion integral mediante CI.
