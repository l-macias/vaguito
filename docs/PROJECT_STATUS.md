# Estado del proyecto

## Punto de reanudación · 17 de diciembre de 2026

**Etapa 07.2a · Detección de actividad sonora.** Rama `feat/voice`.
El [medidor 07.1](adr/0039-local-microphone.md) funcionó en el HTC M8.
Una lectura terminó con extremos de −78 y −56 dBFS. El operador ya ensayó
distancias. No se atribuyen esos extremos a distancias ni se fija un
umbral absoluto a partir de ellos.

Terminal 06 incorpora la [prueba de actividad sonora](adr/0040-adaptive-sound.md).
Pendientes compilación Android Lab, firma y ensayo físico de dos eventos.
La palabra de activación sigue pendiente en 07.2. Mantener la etapa activa.
Sin cambios en el servidor, los permisos o el esquema `d71f39c284ae`.

## Evidencia anterior · Etapa 06

**06.1 — Contrato e inventario.** Ver [ADR-0034](adr/0034-terminal-probe.md).
Intercambio ping/pong de invitado probado dentro del servidor. Sin cambios
de esquema ni puertos expuestos. El operador confirmó por USB un HTC M8,
Android 6.0.1, API 23, armeabi-v7a, WiFi activado y ADB 1.0.41.

**06.2a — APK de laboratorio.** Ver [ADR-0035](adr/0035-android-lab.md).
El diagnóstico detectó javac 26 en Windows. La compilación del APK se delega
al flujo Android Lab. Prueba Java del contrato verificada en desarrollo.
El APK Lab arrancó en el HTC y pasó la [prueba local](milestones/0007-first-android-terminal.md).

**06.2b · Firma verificada en el [HTC físico](milestones/0008-signed-htc.md).**
La firma y el control local pasaron. El táctil y el botón de encendido fallan.
Usar scrcpy por USB. Seguir en la misma rama.

**06.3 · Primer enlace de prueba.** Ver [ADR 0037](adr/0037-wifi-guest-probe.md).
El cliente Java y el servidor Python intercambiaron dos eventos TLS en
loopback con SQLite temporal. Pasaron el rechazo de certificado incorrecto,
credenciales inválidas, repetición y revocación. El [HTC físico](milestones/0009-htc-wifi.md)
completó el enlace, recuperó la sesión tras cortar WiFi y mantuvo el
intercambio durante una prueba breve de pantalla apagada con USB.

**06.4 · [Audio, revocación y recuperación](milestones/0010-terminal-validation.md).**
El HTC reprodujo el audio y mantuvo los pings con la pantalla apagada.
El servidor activo rechazó la identidad revocada y admitió la segunda alta.
Sin migraciones nuevas. El ensayo mantiene aislados los datos personales.

| Pregunta | Referencia vigente |
|---|---|
| ¿Qué estamos construyendo? | [Visión del producto](PROJECT_VISION.md) |
| ¿Qué sigue y cuándo termina? | [Roadmap](ROADMAP.md) |
| ¿Cómo encajan los componentes? | [Arquitectura](ARCHITECTURE.md) |
| ¿Qué hay que probar primero? | [Contrato de la terminal](adr/0034-terminal-probe.md) |
| ¿Cómo se entrega y se reanuda? | [Metodología](CONTRIBUTING.md) |
| ¿Qué se difirió? | [Riesgos y deuda](TECHNICAL_DEBT.md) |

## Registro de la etapa 05 integrada

**05.1 — Contratos y autorización.** Se incorpora el módulo household
con identidades, ámbitos y política de acceso. Se prueba con metadatos en
memoria. Ver [ADR-0029](adr/0029-household-authorization.md). La consola
actual sigue siendo para un operador de confianza. No exponerla a la red.

El operador validó 05.1 con 25 pruebas locales, Ruff y Pyright.

**05.2 — Persistencia del hogar.** La revisión `b649e1af308d` agrega hogares,
personas, pertenencias y claves por ámbito. El histórico permanece sin dueño.
Ver [ADR-0030](adr/0030-household-storage.md). Se ensayó la reversión y la
restauración sobre SQLite sintético. El operador confirmó las pruebas locales,
el ensayo y la migración verificada de la base original a `b649e1af308d`.

**05.3a — Acceso a memoria y selección.** Perfil privado ligado a sesión,
verificación de pertenencia en SQLite y controles del selector. Ver
[ADR-0031](adr/0031-private-memory.md). La identidad de terminal sigue
simulada en pruebas. Sin cambios de esquema ni activación en la CLI.

El operador confirmó las pruebas de 05.3a en Windows.

**05.3b — Historial privado.** Ver [ADR-0032](adr/0032-private-conversations.md).
El perfil se propaga a conversaciones, consultas técnicas, aprendizaje y
recuperación. Migración aditiva de `b649e1af308d` a `c78f104a9de2`. Ensayo
con SQLite sintético y proveedor simulado. El operador confirmó las pruebas
y la migración de 05.3b.

**05.4 — Sesiones locales.** Ver [ADR-0033](adr/0033-local-sessions.md).
Alta manual de terminal, rotación, caducidad, revocación, rechazo de peticiones
repetidas, auditoría y entrada local al motor. La migración d71f39c284ae
se ensayó en SQLite temporal. El operador confirmó en Windows la actualización
desde b649e1af308d pasando por c78f104a9de2 hasta d71f39c284ae. No repetirla.

**05.5 — Validación integral sin red.** Ver [hito 0006](milestones/0006-household-isolation.md).
Tres escenarios aprobados en desarrollo e integración confirmada por Git.
La consola histórica continúa reservada al operador local.

## Registro histórico hasta la etapa 04

Las versiones, cifras, pendientes y próximos incrementos de las entradas
anteriores describen su momento. Para planificar prevalecen el punto de
reanudación superior y el roadmap. Actualizar ese punto al cerrar cada etapa.

## Version objetivo

0.1.0 - Foundation

## Validado

- Workspace Python administrado por uv.
- Python 3.12.
- FastAPI y Application Factory.
- Configuracion centralizada.
- Logging estructurado.
- SQLAlchemy asincrono.
- Gestion de sesiones y transacciones.
- Health y readiness.
- Ruff y Pyright estricto.
- Repositorio GitHub.
- GitHub Actions sobre Linux.
- Migraciones Alembic.
- Catalogo ORM de proveedores y modelos.
- Integridad referencial y restricciones.
- Entidades y validaciones de dominio.
- Contratos de repositorios.
- Mappers entre ORM y dominio.
- Repositorios SQLAlchemy.
- Unit of Work.
- Normalizacion de fechas UTC.
- 63 pruebas automatizadas locales.
- Acceso experimental a Gemini Flash Lite.
- Generacion experimental de audio Gemini Live.

## En validacion

- Automatizacion del formato de migraciones.
- Contratos de descubrimiento de modelos.
- Registro de adaptadores.
- Resolucion de credenciales por referencia.
- Adaptador Gemini asincrono.
- Descubrimiento paginado de modelos.
- Normalizacion de metadatos.
- Clasificacion de errores externos.
- Gestion de timeouts y recursos.
- Pruebas de adaptadores mediante mocks.
- Diagnostico real de descubrimiento.
- Integracion continua del catalogo IA.

## Pendiente

### Foundation

- Integracion de secretos con el arranque.
- Persistencia de metadatos adicionales de modelos.
- Sincronizacion eficiente de catalogos por lotes.
- Preservacion de autorizaciones durante sincronizacion.
- Reordenamiento atomico de rutas.
- Contratos de generacion, voz y embeddings.
- Politica efectiva de costos y cuotas.
- Router multiproveedor.
- API de administracion del catalogo.
- Gestion centralizada de errores.
- Autenticacion administrativa.
- Validacion de migraciones en readiness.
- Documentacion tecnica general.

### Funcionalidades posteriores

- Motor conversacional.
- Memoria persistente.
- Streaming bidireccional de audio.
- Autenticacion y permisos de dispositivos.
- Agentes Windows.
- Integracion Android TV y Flow.
- Cliente Android compatible con API 23.
- Dashboard administrativo.
- Activacion local por voz.
- Vision y sensores.
- Automatizaciones domesticas.
- Observabilidad y mediciones de rendimiento.

## Restricciones permanentes

- Sin costos adicionales no autorizados.
- Sin modelos hardcodeados.
- Sin credenciales en el repositorio.
- Sin reduccion silenciosa del alcance.
- Sin considerar validada una funcion sin pruebas.
- Sin acceso remoto antes de implementar autenticacion.

## Actualizacion 2026-12-15

### Validaciones completadas

- 92 pruebas automatizadas aprobadas.
- Ruff y Pyright aprobados.
- Migracion correctiva 8e21c407bd62 aplicada.
- Correspondencia entre esquema ORM y SQLite validada.
- Provider Registry validado.
- Resolucion de credenciales validada.
- Adaptador Gemini asincrono validado.
- Descubrimiento real de 29 modelos mediante Gemini.
- Recuperacion de operaciones y limites de tokens.
- Deduplicacion y ordenamiento del catalogo.

### Hallazgos del descubrimiento real

- El catalogo contiene 27 modelos con generateContent.
- El catalogo contiene 2 modelos con embedContent.
- Gemini Live no aparece en el listado obtenido.
- Las operaciones declaradas no permiten inferir
  todas las capacidades de un modelo.
- La presencia en el catalogo no demuestra gratuidad.

### Siguiente incremento

- Persistencia completa de metadatos descubiertos.
- Registro automatico y manual de modelos.
- Trazabilidad temporal del catalogo.
- Sincronizacion transaccional por lotes.
- Preservacion de autorizaciones y rutas.
- Deteccion de cambios y modelos ausentes.
- Pruebas de idempotencia y concurrencia.

## Incremento 01.7: Sincronizacion del catalogo

Estado: en validacion.

### Implementado

- Revision numerica del catalogo por proveedor.
- Metadatos adicionales de modelos.
- Origen manual y automatico.
- Trazabilidad temporal.
- Contrato de sincronizacion.
- Repositorio especializado.
- Caso de uso CatalogSyncService.
- Comparacion de catalogos mediante diccionarios.
- Escrituras agrupadas y transaccionales.
- Preservacion de autorizaciones e identidades.
- Proteccion contra revisiones obsoletas.
- Deteccion de modelos ausentes y reapariciones.
- Pruebas unitarias y de integracion.
- Migracion 4bd827a63f19.

### Pendiente de validacion

- 107 pruebas automatizadas previstas.
- Reversibilidad de la nueva migracion.
- Correspondencia entre ORM y SQLite.
- Sincronizacion real de Gemini.
- Registro administrativo de proveedores.

## Incremento 01.8: Administracion del catalogo

### Validaciones anteriores

- Correccion de mappers de persistencia.
- Cuatro pruebas previamente fallidas aprobadas.
- 28 pruebas relacionadas aprobadas.
- Estrategia de testing selectivo incorporada.

### Implementado

- CatalogAdminService.
- Composition Root del modulo IA.
- Timeout de descubrimiento configurable.
- CLI administrativa local.
- Registro y listado de proveedores.
- Sincronizacion persistente de modelos.
- Consulta de modelos almacenados.
- Validacion de argumentos.
- Respuestas JSON.

### Pendiente de validacion

- 26 pruebas seleccionadas.
- Aplicacion de la migracion 4bd827a63f19.
- Registro real de Google Gemini.
- Primera sincronizacion persistente.
- Segunda sincronizacion e idempotencia.

## Cierre del incremento 01.8

Estado: validado localmente.

- 26 pruebas seleccionadas aprobadas.
- Migracion 4bd827a63f19 aplicada.
- Correspondencia del esquema ORM validada.
- CLI administrativa operativa.
- Proveedor Google Gemini registrado.
- 29 modelos almacenados en SQLite.
- Primera sincronizacion real exitosa.
- Segunda sincronizacion sin duplicados.
- Idempotencia verificada.
- Metadatos recuperables sin conexion externa.
- Proveedor y modelos deshabilitados para inferencia.
- Credenciales fuera de la base de datos.

Total acumulado: 126 pruebas automatizadas.

Pendiente ejecutar la suite completa mediante CI
antes del merge.

## Incremento 01.9A: Credential Management

Estado: en validacion.

- Archivo privado de secretos.
- Ubicacion configurable.
- Resolucion automatica de credenciales.
- Precedencia de variables de entorno.
- Interpolacion deshabilitada.
- Validacion centralizada de referencias.
- Integracion con Composition Root.
- Integracion con CLI y diagnosticos.
- Soporte de rotacion de credenciales.
- 15 pruebas nuevas de seguridad y composicion.
- 51 pruebas seleccionadas previstas.

Pendiente:

- Validacion local.
- Sincronizacion real sin introducir API key.
- Registro manual de modelos.
- Evidencias de capacidades.
- Autorizacion economica.
- Integracion del motor IA con lifespan.

## Cierre del incremento 01.9A

Estado: validado localmente.

- 51 pruebas seleccionadas aprobadas.
- 141 pruebas automatizadas acumuladas.
- Ruff y Pyright aprobados.
- Archivo privado de secretos protegido por gitignore.
- Resolucion automatica de credenciales validada.
- Sincronizacion real de Gemini exitosa.
- No se requiere introducir manualmente la API key.
- No se realizaron cambios en el esquema de datos.

Pendiente validacion integral mediante CI antes del merge.

## Cierre del incremento 01.9B

Estado: validado localmente.

- 66 pruebas seleccionadas aprobadas.
- 167 pruebas automatizadas acumuladas.
- Ruff y Pyright aprobados.
- Migracion 72c9e81b4a06 aplicada.
- Correspondencia entre ORM y SQLite validada.
- Administracion transaccional operativa.
- Control compartido de revisiones validado.
- Auditoria administrativa validada.
- Gemini 4 Live registrado manualmente.
- Preservacion de modelos manuales tras sincronizacion.
- 30 modelos registrados.
- 29 modelos descubiertos automaticamente.
- 1 modelo registrado manualmente.
- 0 modelos habilitados para inferencia.
- Esquemas de salida reutilizables implementados.

Pendiente validacion integral mediante CI antes del merge.

## Incremento 01.9C: Capability Governance

Estado: en validacion.

### Implementado

- Dominio independiente de evidencias.
- Capacidad bidirectional_audio.
- Distincion entre indicios y evidencias.
- Observaciones administrativas.
- Soporte persistente de evidencias tecnicas.
- Revocacion de capacidades.
- Evaluacion de vigencia.
- Prevencion de reactivacion de permisos obsoletos.
- Historial de evidencias.
- Auditoria transaccional.
- Coordinacion mediante revisiones de proveedor.
- Indices y restricciones SQL.
- CapabilityGovernanceService.
- Esquemas Pydantic reutilizables.
- Modulo independiente de comandos de capacidades.
- Cuatro nuevos comandos administrativos.
- Migracion 93f8a12ce640.
- 33 nuevas pruebas automatizadas previstas.

### Pendiente de validacion

- 58 pruebas seleccionadas.
- Migracion local y correspondencia ORM.
- Consulta real de capacidades de Gemini Live.
- Separacion efectiva de catalog_hints y evidencias.

### Proximos incrementos

- Politica economica y autorizaciones.
- Cuotas y presupuestos de consumo.
- Contratos de ejecucion IA.
- Verificadores tecnicos autorizados.
- Evaluacion de disponibilidad.
- Seleccion dinamica de modelos elegibles.

## Cierre del incremento 01.9C

Estado: validado localmente.

- 58 pruebas seleccionadas aprobadas.
- 200 pruebas automatizadas acumuladas.
- Ruff y Pyright aprobados.
- Migracion 93f8a12ce640 aplicada.
- Correspondencia entre ORM y SQLite validada.
- Persistencia de evidencias validada.
- Evaluacion temporal de capacidades validada.
- Revocacion y preservacion de historial validadas.
- Auditoria transaccional validada.
- Coordinacion de revisiones validada.
- CLI de capacidades operativa.
- Reportes reales de Gemini validados.
- Separacion entre catalog_hints y evidencias efectiva.

No se habilitaron operaciones de inferencia.

Pendiente validacion integral mediante CI antes del merge.

## Incremento 01.9D: Economic Governance

Estado: en validacion.

### Implementado

- Politicas economicas por modelo y operacion.
- Clasificacion gratuita, desconocida, paga y revocada.
- Autorizaciones independientes de pruebas e inferencia.
- Grupos de cuotas configurables.
- Ventanas moviles locales RPM, TPM y RPD.
- Reservas persistentes de consumo.
- Revalidacion previa al despacho.
- Conciliacion de consumo.
- Cancelacion previa al envio.
- Bloqueo preventivo de grupos.
- Coordinacion transaccional.
- Deteccion de retrocesos del reloj.
- Auditoria administrativa economica.
- EconomicGovernanceService.
- CLI economica independiente.
- Migracion b64e9f1a207c.
- 35 nuevas pruebas previstas.
- 43 pruebas seleccionadas previstas.

### Pendiente

- Validacion local.
- Aplicacion de la migracion.
- Configuracion economica real.
- Confirmacion actual del free tier.
- Recuperacion administrativa de reservas.
- Integracion obligatoria con el ejecutor IA.
- Contabilizacion continua de sesiones Live.
- Seleccion dinamica de modelos elegibles.

## Cierre del incremento 01.9D

Estado: validado localmente.

- Pruebas unitarias y de integracion seleccionadas aprobadas.
- 235 pruebas automatizadas acumuladas previstas.
- Ruff y Pyright aprobados.
- Migracion b64e9f1a207c aplicada.
- Correspondencia entre ORM y SQLite validada.
- Politicas economicas persistentes.
- Reservas y conciliacion de consumo validadas.
- Control concurrente de reservas validado.
- Bloqueos preventivos validados.
- CLI economica operativa.
- Grupo flash-lite-primary configurado.
- Politica inicial de Gemini 3.5 Flash Lite registrada.
- Auditoria economica validada.
- Inferencia externa aun no habilitada.

## Cierre de la fase 01.9: Model Governance

- Credential Management: validado.
- Model Administration: validado.
- Capability Governance: validado.
- Economic Governance: validado.

Pendiente validacion integral mediante CI.

Proxima fase: 02 - AI Execution Engine.

## Fase 02: AI Execution Engine

Estado: en desarrollo.

## Incremento 02.1: Inference Gateway

Estado: en validacion.

### Implementado

- Contratos tipados de generacion de texto.
- Roles de mensajes.
- Instrucciones del sistema.
- Estimaciones y consumo de tokens.
- Contratos de adaptadores de ejecucion.
- ExecutionRegistry.
- Resolucion persistente de destinos.
- InferenceGateway.
- Autorizacion administrativa y de capacidades.
- Integracion con EconomicGovernanceService.
- Reservas previas a la ejecucion.
- Revalidacion de destinos.
- Despacho economico.
- Conciliacion de resultados.
- Manejo de errores, timeouts y cancelaciones.
- Sanitizacion de errores externos.
- Composition Root de ejecucion.
- Pruebas unitarias con adaptadores simulados.
- Pruebas de integracion con economia persistente.

### Pendiente

- Validacion local.
- Recuperacion administrativa de reservas.
- Autorizacion tecnica y economica atomica.
- Estimador conservador de tokens.
- Adaptador real de generacion Gemini.
- Confirmacion economica actual del proveedor.
- Integracion con lifespan.
- Verificadores tecnicos reales.

No se habilitaron llamadas externas de inferencia.

No se modifico el esquema de datos.

Proximo incremento:
02.2 - Reservation Recovery.

## Cierre del incremento 02.1: Inference Gateway

Estado: validado localmente.

- 292 pruebas automatizadas recolectadas.
- Pruebas unitarias e integracion seleccionadas aprobadas.
- Contratos de inferencia validados.
- Tipado estricto y validacion defensiva compatibles.
- ExecutionRegistry operativo.
- Resolucion persistente de destinos validada.
- Autorizacion tecnica validada.
- Separacion entre inferencia y pruebas tecnicas.
- Integracion economica validada.
- Orden de ejecucion del gateway validado.
- Reserva previa al despacho validada.
- Conciliacion persistente validada.
- Manejo de errores y timeouts validado.
- Cancelacion asincronica validada.
- Bloqueo ante consumo desconocido validado.
- Composition Root de ejecucion operativo.

No se realizaron nuevas migraciones.
No se habilitaron adaptadores externos de inferencia.
No se consumieron tokens reales.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.2 - Reservation Recovery.

## Incremento 02.2A: Reservation Recovery

Estado: en validacion.

Punto de partida:
292 pruebas automatizadas recolectadas.

### Implementado

- Contratos de recuperacion de reservas.
- Inspeccion del usage ledger.
- Consultas por proveedor y UUID.
- Filtrado por estado.
- Resultados acotados.
- Antiguedad minima de recuperacion.
- Confirmacion administrativa offline.
- Cancelacion de reservas abandonadas.
- Conciliacion conservadora de operaciones despachadas.
- Bloqueo de grupos ante consumo desconocido.
- Preservacion de estados terminales.
- Idempotencia de recuperacion.
- Auditoria transaccional.
- Coordinacion de recuperaciones concurrentes.
- ReservationRecoveryService.
- Contratos Pydantic de salida.
- CLI administrativa de recuperacion.
- Pruebas unitarias y de integracion.

### Pendiente

- Validacion local.
- Autorizacion integral atomica de despacho.
- Correlacion persistente de solicitudes.
- Idempotencia de ejecucion externa.
- Coordinacion del ciclo de vida de ejecutores.
- Recuperacion automatica al iniciar.
- Estimacion conservadora de tokens.

No se requieren migraciones.

No se habilitaron adaptadores externos.

Proximo incremento:
02.2B - Atomic Dispatch Authorization.

## Incremento 02.2B: Atomic Dispatch Authorization

Estado: nucleo transaccional en validacion.

### Implementado

- AuthorizedExecution.
- Identidad persistente de solicitudes.
- DuplicateExecutionError.
- AuthorizedExecutionRepository.
- Resolucion transaccional de destinos.
- Validacion de revision del catalogo.
- Validacion de configuracion persistida.
- Evaluacion transaccional de evidencias.
- Control de vencimiento de capacidades.
- Revalidacion economica.
- Correspondencia entre reserva y solicitud.
- Prevencion de reservas duplicadas.
- Prevencion de despachos duplicados.
- Pruebas de concurrencia.
- Pruebas de revocacion y vencimiento.

### Pendiente

- Validacion local.
- Integracion obligatoria con InferenceGateway.
- Propagacion del identificador de solicitud.
- Actualizacion de pruebas del gateway.
- Pruebas integrales de ejecucion autorizada.
- Persistencia de identidad semantica de solicitudes.
- Portabilidad transaccional hacia PostgreSQL.

No se realizaron migraciones.
No se habilito inferencia externa.

## Validacion del nucleo transaccional 02.2B

Estado: validado localmente.

- Ruff y Pyright aprobados.
- Pruebas de autorizacion atomica aprobadas.
- Identidad persistente de solicitudes validada.
- Prevencion de reservas duplicadas validada.
- Prevencion de despachos duplicados validada.
- Concurrencia transaccional validada.
- Revocacion de capacidades validada.
- Vencimiento de evidencias validado.
- Regresiones economicas aprobadas.

Pendiente integracion obligatoria con InferenceGateway.

No se habilito inferencia externa.
No se realizaron migraciones.

## Integracion final del incremento 02.2B

Estado: en validacion.

### Implementado

- UUID obligatorio en TextExecutionCommand.
- Propagacion de identidad de solicitud.
- Integracion de AuthorizedExecutionRepository.
- Reserva autorizada desde el gateway.
- Despacho atomico desde el gateway.
- Eliminacion del puerto economico anterior.
- Composition Root actualizado.
- Cancelacion ante rechazos conocidos.
- Preservacion de resultados inciertos.
- Proteccion contra solicitudes duplicadas.
- Pruebas de duplicados concurrentes.
- Pruebas de cambios administrativos
  entre reserva y despacho.
- Actualizacion de pruebas de contratos.
- Actualizacion de pruebas unitarias.
- Actualizacion de pruebas de integracion.

### Pendiente

- Validacion local.
- Validacion integral mediante CI.
- Estimacion conservadora de tokens.
- Limites configurables de solicitudes.
- Adaptador real de Gemini.
- Confirmacion economica del proveedor.
- Verificacion tecnica real de capacidades.

No se realizaron nuevas migraciones.

No se habilito inferencia externa.

Proximo incremento:
02.3 - Token Estimation and Request Limits.

## Cierre del incremento 02.2B

Estado: validado localmente.

- 357 pruebas automatizadas recolectadas.
- Pruebas seleccionadas aprobadas.
- Autorizacion atomica integrada con InferenceGateway.
- UUID obligatorio para solicitudes de ejecucion.
- Identidad persistente de reservas.
- Prevencion de reservas y despachos duplicados.
- Proteccion contra duplicados concurrentes.
- Revalidacion transaccional de capacidades.
- Revalidacion transaccional de politicas economicas.
- Cancelacion ante rechazos conocidos.
- Preservacion de estados inciertos.
- Composition Root actualizado.
- Eliminacion de EconomicExecutionPort.
- Recuperacion administrativa disponible.

No se realizaron migraciones.
No se habilito inferencia externa.
No se consumieron tokens reales.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.3 - Token Estimation and Request Limits.

## Incremento 02.3: Token Estimation and Request Limits

Estado: en validacion.

Punto de partida:
357 pruebas automatizadas recolectadas.

### Implementado

- RequestLimits.
- RequestValidator.
- Validacion de contenido UTF-8.
- Proteccion contra solicitudes excesivas.
- Limites individuales y acumulados.
- Limites de presupuesto solicitado.
- EstimationProfile.
- EstimationProfileRegistry.
- Seleccion de perfiles especificos.
- Perfiles generales explicitamente configurados.
- ConservativeTokenEstimator.
- TokenEstimationBreakdown.
- Estimacion de overhead.
- Margen de seguridad configurable.
- Presupuesto adicional de salida.
- Validacion de overflow.
- Configuracion mediante variables de entorno.
- Composition Root con estimador configurado.
- Pruebas unitarias.
- Pruebas de configuracion.
- Pruebas de integracion economica.

### Pendiente

- Validacion local.
- Calibracion mediante consumos reales.
- Restricciones de razonamiento del proveedor.
- Adaptador real de Gemini.
- Confirmacion economica vigente.
- Verificacion tecnica real de capacidades.

No se realizaron migraciones.

No se habilito inferencia externa.

Proximo incremento:
02.4 - Gemini Text Adapter.

## Cierre del incremento 02.3

Estado: validado localmente.

- 402 pruebas automatizadas recolectadas.
- 45 nuevas pruebas automatizadas.
- Controles estaticos aprobados.
- Pruebas unitarias y de integracion aprobadas.
- Limites de solicitudes validados.
- Validacion UTF-8 aprobada.
- Estimacion conservadora validada.
- Seleccion de perfiles validada.
- Configuracion mediante variables de entorno validada.
- Presupuesto adicional de salida validado.
- Proteccion contra overflow validada.
- Integracion con InferenceGateway validada.
- Integracion economica persistente validada.
- Rechazo de solicitudes sin perfil validado.

No se incorporaron dependencias.
No se realizaron migraciones.
No se habilito inferencia externa.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.4 - Gemini Text Adapter.

## Incremento 02.4: Gemini Text Adapter

Estado: en validacion.

Punto de partida:
402 pruebas automatizadas recolectadas.

### Implementado

- Perfiles de ejecucion Gemini.
- Configuracion explicita por modelo.
- Configuracion de razonamiento.
- Gemini Request Mapper.
- Validacion de identificadores.
- Gemini Response Mapper.
- Esquemas Pydantic de respuesta.
- Extraccion de consumo total.
- Transporte asincronico HTTPX.
- Autenticacion mediante encabezados.
- Reintentos de transporte deshabilitados.
- Redirecciones deshabilitadas.
- Limite de respuesta acumulada.
- Timeouts HTTP y de operacion.
- Clasificacion de errores HTTP.
- Propagacion de errores conocidos.
- Registro condicionado de adaptadores.
- Pruebas mediante MockTransport.

### Pendiente

- Validacion local.
- Pruebas integrales de transporte y ledger.
- Prevalidacion de configuracion antes del despacho.
- Verificacion de parametros reales por modelo.
- Confirmacion economica del proyecto Google.
- Configuracion del primer perfil real.
- Primer probe tecnico autorizado.
- Persistencia de evidencias reales.

No se realizaron llamadas externas.
No se habilito inferencia real.
No se realizaron migraciones.

## Validacion inicial del incremento 02.4

Estado: adaptador Gemini validado localmente.

- Ruff y Pyright aprobados.
- Configuracion de ejecucion validada.
- Request Mapper validado.
- Response Mapper validado.
- Transporte HTTP simulado validado.
- Resolucion de credenciales validada.
- Manejo de errores y timeouts validado.
- Ausencia de reintentos validada.
- Extraccion de consumo validada.
- Regresiones del Inference Gateway aprobadas.

Pendiente completar prevalidacion de adaptadores
e integracion con el usage ledger persistente.

No se habilito inferencia externa.

## Incremento 02.4B: Adapter Preflight and Integration

Estado: en validacion.

Punto de partida:
490 pruebas automatizadas recolectadas.

### Implementado

- PreparedTextExecution.
- TextExecutionPreparer.
- Preflight configurable en ExecutionRegistry.
- Registro operativo con preflight obligatorio.
- Separacion de preparacion y transporte.
- Validacion previa de perfiles Gemini.
- Resolucion previa de credenciales.
- Validacion del formato de credenciales.
- Ejecuciones preparadas de un solo uso.
- Integracion del preflight con InferenceGateway.
- Composition Root operativo.
- Pruebas unitarias de preparacion.
- Pruebas integrales Gemini, HTTPX y SQLite.
- Comprobacion del despacho antes del transporte.
- Pruebas de duplicados concurrentes.
- Pruebas de errores HTTP y conciliacion.
- Pruebas de excesos de consumo.

### Pendiente

- Validacion local.
- Confirmacion economica vigente.
- Configuracion del primer modelo real.
- Verificacion de restricciones de razonamiento.
- CLI interna de verificaciones tecnicas.
- Primera solicitud real autorizada.
- Persistencia de evidencia tecnica real.

No se realizaron migraciones.

No se incorporaron dependencias.

No se habilito inferencia externa.

Proximo incremento:
02.5 - Technical Capability Verification.

## Cierre del incremento 02.4

Estado: validado localmente.

- 517 pruebas automatizadas recolectadas.
- 115 nuevas pruebas desde el cierre de 02.3.
- Ruff y Pyright aprobados.
- Gemini Text Adapter validado.
- Request Mapper y Response Mapper validados.
- Transporte HTTP simulado validado.
- Perfiles de ejecucion validados.
- Preflight integrado y validado.
- Preparacion local anterior a la reserva.
- Resolucion unica de credenciales por preparacion.
- Operaciones preparadas de un solo uso.
- Composition Root operativo validado.
- Integracion Gemini, Gateway y SQLite validada.
- Despacho anterior al transporte comprobado.
- Duplicados concurrentes correctamente rechazados.
- Conciliacion de consumo validada.
- Bloqueos preventivos validados.
- Regresiones relacionadas aprobadas.

No se incorporaron dependencias.
No se realizaron migraciones.
No se habilito inferencia externa.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.5 - Technical Capability Verification.

## Incremento 02.5A: Technical Capability Verification

Estado: en validacion.

Punto de partida:
517 pruebas automatizadas recolectadas.

### Implementado

- Contratos de verificaciones tecnicas.
- Desafios de texto asociados a UUID.
- Evaluacion de respuestas.
- Validacion de consumo conciliado.
- TechnicalVerificationService.
- TechnicalEvidenceRepository.
- Persistencia condicionada a revision.
- Proteccion contra evidencias obsoletas.
- Proteccion contra evidencias duplicadas.
- Vinculacion con reservas economicas.
- Vencimiento configurable de evidencias.
- Auditoria de verificaciones.
- Composition Root de verificaciones.
- CLI administrativa de probes.
- Pruebas unitarias y de integracion.

### Pendiente

- Validacion local.
- Confirmacion economica del proyecto Google.
- Verificacion de restricciones del modelo.
- Configuracion de perfiles reales.
- Primera solicitud externa autorizada.
- Calibracion del estimador.
- Primera evidencia tecnica real.

No se incorporaron dependencias.
No se realizaron migraciones.
No se habilito inferencia externa.

Proximo incremento:
02.5B - Economic Confirmation and Model Configuration.

## Cierre del incremento 02.5A

Estado: validado localmente.

- 553 pruebas automatizadas recolectadas.
- 36 nuevas pruebas automatizadas.
- Ruff y Pyright aprobados.
- TechnicalVerificationService validado.
- Desafios de texto asociados a UUID validados.
- Evaluacion de respuestas validada.
- Vinculacion con reservas economicas validada.
- Persistencia transaccional de evidencias validada.
- Proteccion contra evidencias duplicadas.
- Proteccion contra evidencias obsoletas.
- Revocaciones concurrentes preservadas.
- Vencimiento de evidencias validado.
- Rollback de escrituras incompatibles validado.
- CLI administrativa validada.

No se incorporaron dependencias.
No se realizaron migraciones.
No se habilito inferencia externa.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.5B - Economic Confirmation and Model Configuration.

## Incremento 02.5B: Economic Confirmation

Fecha: 2026-12-16.

Google AI Studio:

- Proyecto en Free Tier.
- Facturacion sin configurar.
- Gemini 3.5 Flash Lite disponible.

Cuotas confirmadas:

- RPM: 15.
- TPM: 250000.
- RPD: 500.

Limites internos iniciales:

- RPM: 2.
- TPM: 5000.
- RPD: 5.

Autorizacion temporal:

- Clasificacion: free_confirmed.
- Technical probes only.
- Inferencia ordinaria deshabilitada.

Perfiles especificos de estimacion
y ejecucion configurados.

Pendiente resultado de la primera
verificacion tecnica externa.

## Cierre del incremento 02.5

Estado: validado localmente y contra
proveedor externo real.

Fecha: 2026-12-16.

- 553 pruebas automatizadas recolectadas.
- Technical Verification Service validado.
- Confirmacion economica del proveedor.
- Perfiles especificos configurados.
- Primera ejecucion externa exitosa.
- Conciliacion economica verificada.
- Primera evidencia tecnica persistida.
- Capacidad TEXT verificada.
- Capability Report comprobado.

Modelo inicial:
models/gemini-3.5-flash-lite.

Tokens reservados: 1466.
Tokens consumidos: 59.

Hito registrado en:
docs/milestones/0001-first-real-ai-execution.md

Inferencia ordinaria permanece deshabilitada.

Pendiente validacion integral mediante CI.

Proximo incremento:
02.6 - Dynamic Model Router.

## Incremento 02.6A: Routing Domain

Estado: validado localmente.

Branch: feat/model-routing.

Base commit: 90146fd.

Componentes implementados:

- RoutingRequest.
- RoutingCandidate.
- RoutingRejectionReason.
- CandidateAssessment.
- RoutingDecision.
- RoutingCandidateSource.
- CandidateEligibilityEvaluator.
- ModelRouter protocol.
- RoutingContractError.

Contratos de dominio inmutables.

Identidades persistentes y revision
del catalogo representadas explicitamente.

Motivos de exclusion estructurados.

Seleccion y autorizacion separadas.

Pruebas unitarias especificas.

Sin modificaciones del inference gateway.
Sin nuevas dependencias.
Sin migraciones.
Sin solicitudes externas.

ADR:
0018-dynamic-model-routing.md

Proximo incremento:
02.6B - Candidate Discovery & Eligibility.

## Incremento 02.6B.1: Candidate Discovery

Estado: validado localmente.

SQLAlchemyRoutingCandidateSource implementado.

Caracteristicas:

- Consulta agrupada mediante JOIN.
- Proyeccion de columnas necesarias.
- Filtrado por proposito.
- Prioridad ascendente.
- Orden determinista.
- Soporte multiproveedor.
- Candidatos deshabilitados incluidos.
- Limite explicito de candidatos.
- Deteccion de desbordamiento.
- Revision del catalogo preservada.

Pruebas de integracion con SQLite aislado.

Sin mutaciones del catalogo.
Sin reservas economicas.
Sin solicitudes externas.
Sin dependencias nuevas.
Sin migraciones.

Proximo incremento:
02.6B.2 - Technical Eligibility.

## Incremento 02.6B.2: Technical Eligibility

Estado: validado localmente.

Componentes:

- RoutingSnapshot.
- TechnicalAssessment.
- RoutingSnapshotReader.
- TechnicalEligibilityEvaluator.
- TechnicalEligibilityService.
- SQLAlchemyRoutingSnapshotRepository.
- Shared execution validation.

Caracteristicas:

- Lectura agrupada de candidatos.
- Evidencia tecnica mas reciente.
- Deteccion de cambios de catalogo.
- Validacion independiente de rutas.
- Comprobacion de capacidades vigentes.
- Validacion de operaciones soportadas.
- Comprobacion de adaptadores.
- Preflight local obligatorio.
- Validacion compartida de tokens.
- Motivos de rechazo estructurados.

Evaluacion tecnica independiente
de la autorizacion economica.

Inference Gateway conserva sus
controles transaccionales.

Sin nuevas dependencias.
Sin migraciones.
Sin solicitudes externas.
Sin reservas economicas.

Proximo incremento:
02.6B.3 - Economic Eligibility.

## Incremento 02.6B.3: Economic Eligibility

Estado: validado localmente.

Componentes:

- EconomicSnapshot.
- RoutingEconomicReader.
- EconomicEligibilityEvaluator.
- EconomicEligibilityService.
- CandidateEligibilityService.
- SQLAlchemyRoutingEconomicRepository.
- Shared economic query expressions.

Caracteristicas:

- Evaluacion economica agrupada.
- Autorizacion gratuita obligatoria.
- Validacion de vencimientos.
- Permisos de inferencia ordinaria.
- Consumo por grupos compartidos.
- Comprobacion de RPM, TPM y RPD.
- Deteccion de despachos pendientes.
- Validacion del reloj economico.
- Revalidacion del estado del catalogo.
- Preservacion de restricciones tecnicas.

Reglas economicas compartidas con
el repositorio transaccional.

La elegibilidad no constituye
autorizacion de ejecucion.

Sin nuevas dependencias.
Sin migraciones.
Sin solicitudes externas.
Sin reservas economicas.

Proximo incremento:
02.6C - Ranking & Selection Engine.

## Incremento 02.6C: Ranking & Selection Engine

Estado: validado localmente.

Componentes:

- BatchedCandidateEligibilityEvaluator.
- RankingStrategy.
- PriorityRankingStrategy.
- DynamicModelRouter.
- RoutingSettings.
- Routing composition.

Caracteristicas:

- Seleccion automatica determinista.
- Prioridades administrativas.
- Ranking reemplazable.
- Evaluacion agrupada.
- Preservacion de motivos de rechazo.
- Validacion de contratos de ranking.
- Configuracion centralizada.
- Limites operativos de candidatos.
- Pruebas de integracion del router.

El router puede seleccionar modelos
tecnica y economicamente elegibles.

La seleccion no autoriza ejecuciones.

Sin nuevas dependencias.
Sin migraciones.
Sin solicitudes externas.
Sin reservas economicas.

Proximo incremento:
02.6D - Gateway Integration.

## Incremento 02.6D.1: Transactional Routing Authorization

Estado: validado localmente.

- RoutingAuthorization implementado.
- generate_selected_text disponible.
- Revalidacion transaccional de rutas y capacidades.
- Consistencia de estimaciones.
- Compatibilidad con ejecucion directa.

Proximo incremento:
02.6D.2 - RoutedInferenceGateway.

## Incremento 02.6D.2: RoutedInferenceGateway

Estado: validado localmente.

- Ejecucion independiente del proveedor.
- Seleccion automatica integrada.
- Autorizacion transaccional.
- Diagnostico de ausencia de candidatos.
- Composicion operativa.
- Integracion end-to-end con adaptador simulado.

Incremento 02.6: implementacion completa.

Pendiente CI y Pull Request.

Proximo incremento:
02.7 - Model Fallback.

## Incremento 02.7A: Fallback Domain

Estado: validado localmente.

Contratos, limites de intentos y clasificacion
conservadora de errores implementados.

Proximo incremento:
02.7B - Fallback Engine.

## Incremento 02.7B.1: Execution Failure Phase Reporting

Estado: validado localmente.

Reporte de fases y clasificacion integrada
con InferenceGateway.

Proximo incremento:
02.7B.2 - Fallback Orchestration.

## Incremento 02.7B.2: Fallback Orchestration

Estado: validado localmente.

- Motor de fallback implementado.
- Control de intentos.
- Historial de ejecucion.
- Validacion de resultados.
- Proteccion contra ejecuciones duplicadas.

Proximo incremento:
02.7C - Fallback Integration.

## Incremento 02.7C: Fallback Integration

Estado: validado localmente.

- Composicion operativa de fallback.
- Limite configurable de intentos.
- Pruebas end-to-end.
- Proteccion economica transaccional.

Incremento 02.7 completo.

Pendiente CI y Pull Request.

Proximo incremento:
02.8 - Conversation Engine.

## Incremento 02.8A: Conversation Domain

Estado: validado localmente.

- Dominio conversacional independiente.
- Entidades inmutables.
- Control de revisiones.
- Contratos de persistencia.
- Validaciones de dominio.

Proximo incremento:
02.8B - Conversation Persistence.

## Incremento 02.8B.1: Conversation Persistence Schema

Estado: validado localmente.

- Modelos SQLAlchemy.
- Migracion 9a3c8d2e71b4.
- Restricciones de integridad.
- Mappers y normalizacion UTC.

Proximo incremento:
02.8B.2 - Conversation Repositories.

## Incremento 02.8B.2: Conversation Repositories

Estado: validado localmente.

- Persistencia transaccional.
- Control de concurrencia optimista.
- Paginacion consistente.
- Proteccion contra duplicados.
- Archivado de conversaciones.

Incremento 02.8B completo.

Proximo incremento:
02.8C - Context Window & Token Budget.

## Incremento 02.8C.1: Context Window Selection

Estado: validado localmente.

- Seleccion de historial acotado.
- Limites configurables de contenido.
- Preservacion de turnos completos.
- Lectura consistente por revision.

Proximo incremento:
02.8C.2 - Token Budget Integration.

## 02.8C–D y continuación por texto

El snapshot f7ae128 incluye contexto integrado con estimación, fallback
gobernado y turnos durables (2f8c6d4e91a3). Se conserva el UUID de ejecución.

La continuación incorpora CLI, exclusión local de ejecutores y cierre
administrativo auditable (78d251e46bf0). Validación selectiva offline
sobre SQLite temporal en Linux con dos mensajes, cancelación, carreras,
rollback y migraciones. Ver [guía de operación](conversation-cli.md)
y [ADR-0021](adr/0021-turn-recovery.md).

Pendientes de comprobación en destino quedan Windows, CI y la revisión
de la base real. La primera prueba conversacional externa requiere
autorización expresa, evidencia vigente, política gratuita y cuota acotada.

## Etapa 03 — Memoria explícita entre conversaciones

Se validó la conversación real de dos turnos en la etapa anterior (hito 0002).
Esta entrega agrega memoria personal persistente con selección por turno.
El usuario administra versiones desde la CLI y puede previsualizar la selección.
La aplicación conserva el mensaje original y presupuesta los datos seleccionados
antes del enrutamiento. La memoria empieza vacía.

Validación en Linux con SQLite temporal, sin llamadas externas. La prueba
entre conversaciones inspecciona la solicitud que recibió un adaptador local.
En Windows pasaron 45 pruebas selectivas y se comprobó el acceso a
la memoria en la base local. El 16 de diciembre de 2026, una conversación
nueva recuperó correctamente los tres datos elegidos. El turno terminó
conciliado y se restauró la política original. Ver el [hito 0003](milestones/0003-first-real-persistent-memory.md),
el ADR-0022 y la [guía de memoria](memory-cli.md).

Queda confirmar el estado de CI e integración de la rama. El siguiente
trabajo propuesto es la selección asistida con revisión del usuario (TD-096).

## Etapa 03 — Selección asistida de recuerdos

El PR 8 de memoria explícita pasó CI y quedó integrado en main en d412890.
El hito 0003 documenta la validación real anterior con selección explícita.

En feat/adaptive-memory se incorpora un [chat local](adaptive-memory.md)
que reconoce siete temas en español, propone cambios y permite consultar
u olvidar recuerdos sin copiar UUID. El modo opcional con proveedor usa la
misma ejecución gobernada y requiere confirmación por turno. Ver ADR-0023.

Validado en Linux con SQLite temporal en dos sesiones, pruebas selectivas y
adaptador local. La revisión de base sigue en 5b91ce703af2. Pendientes de
validación en destino quedan Windows, CI y la experiencia con proveedor real
desde esta nueva consola.

## Etapa 03 — Interpretación semántica opcional

La consola local se probó en Windows con datos persistidos. Se incorporaron
las variantes predilecto y predilecta y la confirmación local abreviada.
El modo --semantic ofrece clasificación por IA para frases sin coincidencia
local, sin adjuntar historial previo ni valores guardados. Ver
[ADR-0024](adr/0024-semantic-memory.md) y [guía de uso](adaptive-memory.md).

Validación selectiva en Linux con SQLite temporal y adaptador local.
Sin migraciones ni cambios de permisos. Pendientes de validación en destino
quedan Windows para este incremento, CI y precisión de la clasificación
con el proveedor autorizado.

## Conversación natural con perfil autorizado

Se comprobaron en Windows dos consultas indirectas aisladas de comida y
color con clasificación real y revisión local. También se observaron
omisiones en preguntas compuestas del analizador local. Se conserva V6.

La nueva [consola natural](natural-dialogue.md) usa el motor de turnos con
una selección aprobada por sesión. Ver [ADR-0025](adr/0025-natural-dialogue.md).
En Linux pasaron 114 pruebas selectivas con proveedor simulado y SQLite.
Pendientes de validación quedan la charla natural real en Windows y CI.
Sin migraciones. El aprendizaje persistente y los avisos son trabajo futuro.

## Aprendizaje revisado — feat/intelligent-memory

La charla natural con perfil autorizado se probó durante nueve turnos en
Windows. La deducción contextual de una afición no se guardó como hecho.

El nuevo modo opcional permite revisar declaraciones de la sesión y aceptar
altas con evidencia por versión. Ver [guía](learning.md) y
[ADR-0026](adr/0026-reviewed-learning.md). La revisión de base pasa de
5b91ce703af2 a 81d4b76c02fa. En Linux pasaron 45 pruebas selectivas.
Se verificaron migración, conservación de una entrada previa y reversión
en SQLite temporal. Pendientes de validación quedan Windows, respuesta
real del extractor, uso del dato en una sesión nueva y CI.

## Recuperación contextual en feat/intelligent-memory

Prueba real en Windows de alta revisada en una categoría nueva y posterior
uso en una charla separada con la clave explícita. La respuesta mostró una
referencia coherente con ese recuerdo. La conjetura sobre el calendario
deportivo carecía de verificación externa. Esta prueba no demuestra
selección automática ni acceso a eventos actuales.

Se incorpora el modo opcional --auto de [ADR-0027](adr/0027-contextual-retrieval.md).
Se verificaron 63 pruebas selectivas en Linux con SQLite y proveedor simulado.
Pendientes de validación quedan el selector real y CI. La revisión de la
base se mantiene en 81d4b76c02fa.
