# ADR-0017: Technical Capability Verification

## Estado

En validacion.

## Contexto

Las capacidades anunciadas por los proveedores
no constituyen evidencia tecnica suficiente.

Vaguito requiere verificaciones controladas
antes de habilitar inferencia ordinaria.

Las verificaciones deben utilizar el gateway
autorizado y conciliar su consumo.

Los cambios administrativos concurrentes
pueden invalidar resultados tecnicos.

## Decision

- Incorporar TextProbeCommand.
- Incorporar TextProbeResult.
- Incorporar TechnicalVerificationService.
- Generar desafios derivados del UUID.
- Evaluar respuestas de texto controladas.
- Exigir finalizacion STOP.
- Exigir consumo conocido y conciliado.
- Rechazar evidencias ante excesos de consumo.
- Vincular evidencias con reservas persistentes.
- Implementar TechnicalEvidenceRepository.
- Verificar revisiones mediante Compare-and-Swap.
- Preservar revocaciones concurrentes.
- Impedir evidencias duplicadas por reserva.
- Registrar evidencias con vencimiento explicito.
- Reutilizar auditoria de capacidades.
- Incorporar CLI administrativa.
- Exigir confirmacion de ejecucion externa.

## Seguridad economica

Las verificaciones utilizan ExecutionMode.PROBE.

No pueden evitar las politicas economicas.

Los resultados fallidos conservan el consumo.

Los errores de persistencia no generan
reintentos automaticos de inferencia.

Una evidencia tecnica no autoriza por si
misma la inferencia ordinaria.

## Limitaciones

La prueba inicial verifica generacion
basica de texto.

No certifica calidad, razonamiento,
inteligencia general ni fiabilidad.

Las evidencias dependen de la evaluacion
realizada por componentes internos de confianza.

No se persiste el resultado completo
de la respuesta.

La persistencia de evidencia y la conciliacion
economica son transacciones independientes.

Una modificacion concurrente del proveedor
puede invalidar una prueba correcta.

La implementacion transaccional actual
esta restringida a SQLite.

No se automatiza la revocacion ante
resultados tecnicos fallidos.

## Consecuencias

No se requieren migraciones.

No se incorporan dependencias.

Gemini permanece deshabilitado.

La primera prueba externa requiere
confirmacion economica y configuracion
especifica del modelo.

## Validacion final

Decision aceptada.

Servicio de verificaciones tecnicas,
persistencia de evidencias y CLI administrativa
validados localmente.

Proteccion contra modificaciones concurrentes,
duplicados y evidencias obsoletas comprobada.

La conciliacion economica permanece
independiente del resultado tecnico.

Pendiente primera verificacion externa
y validacion integral mediante CI.
