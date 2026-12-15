# ADR-0013: Atomic Dispatch Authorization

## Estado

En validacion.

## Contexto

La comprobacion tecnica del gateway y el despacho
economico se realizan en transacciones independientes.

Esto permite una condicion de carrera entre
la comprobacion y el uso de una autorizacion.

Las solicitudes tambien necesitan una identidad
persistente para evitar despachos duplicados.

## Decision

- Incorporar el contrato AuthorizedExecution.
- Utilizar el UUID de solicitud como UUID de reserva.
- Rechazar identificadores anteriormente utilizados.
- Reutilizar la coordinacion transaccional economica.
- Comprobar identidad y propiedad del destino.
- Comprobar revision esperada del catalogo.
- Comparar configuracion persistida del destino.
- Evaluar la ultima evidencia de capacidad.
- Evaluar vencimiento dentro de la transaccion.
- Revalidar permisos economicos y administrativos.
- Revalidar disponibilidad de cuotas.
- Comprobar correspondencia entre reserva y solicitud.
- Mantener estados terminales sin reejecucion.

## Punto de autorizacion

El commit del despacho representa el punto
definitivo de autorizacion.

Una revocacion anterior debe impedir el despacho.

Una revocacion posterior no garantiza la
interrupcion de una operacion ya autorizada.

No se mantienen transacciones abiertas
durante llamadas externas.

## Idempotencia

El identificador de solicitud se utiliza
como clave primaria de la reserva.

Un identificador ya utilizado no puede
crear una segunda reserva.

Una reserva despachada no puede recibir
una segunda autorizacion de despacho.

No se reproducen respuestas anteriores.

No se reanudan automaticamente operaciones
interrumpidas.

## Compatibilidad

La implementacion inicial requiere SQLite.

La portabilidad transaccional hacia PostgreSQL
requiere coordinacion explicita de escritores.

## Limitaciones

El repositorio autorizado todavia no sustituye
el puerto economico utilizado por InferenceGateway.

La revision esperada del catalogo se transporta
en el contrato de ejecucion.

No se persiste todavia un fingerprint del contenido
ni una copia independiente de esa revision.

No se permite reconstruir ni reanudar una ejecucion
a partir de una reserva pendiente.

Los metodos economicos de bajo nivel existentes
no constituyen una interfaz segura de inferencia.

## Consecuencias

El repositorio autorizado debe integrarse
obligatoriamente con InferenceGateway.

No se habilitaran adaptadores externos hasta
completar esa integracion.

No se requieren migraciones para este bloque.

## Integracion con Inference Gateway

Estado: en validacion.

El gateway utiliza obligatoriamente
AuthorizedExecutionRepository.

TextExecutionCommand incorpora un UUID
de solicitud obligatorio.

La identidad de solicitud coincide con
la identidad persistente de la reserva.

Se elimina EconomicExecutionPort como
dependencia del gateway.

Las comprobaciones preliminares permiten
rechazar solicitudes invalidas antes de
reservar recursos.

La autorizacion definitiva se realiza
dentro de la transaccion de despacho.

Los rechazos conocidos de autorizacion
intentan cancelar la reserva pendiente.

Los resultados inciertos de persistencia
se preservan para recuperacion administrativa.

Las solicitudes duplicadas no cancelan
ni modifican la ejecucion original.

El Composition Root utiliza el repositorio
de ejecucion autorizada.

No se realizan reintentos automaticos.

No se habilitan adaptadores externos.

## Semantica de identificadores

Los clientes deben conservar el identificador
original durante reintentos de comunicacion.

Un identificador nuevo representa una
solicitud independiente.

La proteccion contra duplicados depende
de la conservacion de las reservas persistidas.

La identidad semantica del contenido y
la reproduccion de respuestas anteriores
permanecen fuera del alcance actual.

## Validacion final

Decision aceptada.

Nucleo transaccional e integracion con
InferenceGateway validados localmente.

Prevencion de solicitudes duplicadas
y concurrencia verificadas.

Cambios administrativos entre reserva
y despacho correctamente rechazados.

La autorizacion atomica se encuentra
implementada para SQLite.

La ejecucion externa permanece deshabilitada
hasta completar los requisitos restantes.

Pendiente validacion integral mediante CI.
