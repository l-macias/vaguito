# Deuda tecnica y riesgos abiertos

## Índice operativo para el paso a la 05

El registro histórico conserva observaciones de implementaciones anteriores.
Por ejemplo, TD-001 describe una carencia inicial. El motor de la etapa 04
ya aplica controles económicos. Los riesgos de permisos y salida de datos
siguen abiertos. Ver [arquitectura](ARCHITECTURE.md).

| Revisión | Riesgos que condicionan la salida |
|---|---|
| 05 | TD-002, TD-097 y TD-103. Identidad y aislamiento antes de exponer la red |
| 06–07 | TD-104. Comportamiento real de la terminal y reposo |
| 08 | TD-099 y TD-105. Procesamiento local y destino permitido por clase de dato |
| 09–10 | TD-106. Ejecución autorizada, duplicados y compatibilidad |
| 11–12 | TD-100 y TD-107. Actualidad, caducidad y avisos |
| 13–15 | TD-108. Consentimiento, incertidumbre y retención de señales |
| 16 | Repeticiones, humor y ajustes de estilo sin impacto funcional |

TD-098, TD-101 y TD-102 siguen abiertos. Revisar en la 05 el acceso a sus
datos y diferir el ajuste de precisión. El orden oficial está en el
[roadmap](ROADMAP.md).

## TD-001: Politica de costos de inteligencia artificial

Prioridad: critica.

AI_FREE_ONLY existe como configuracion, pero todavia
no tiene un mecanismo efectivo de cumplimiento.

No habilitar generacion de contenido hasta implementar
la autorizacion economica correspondiente.

## TD-002: Seguridad de acceso remoto

Prioridad: critica.

El servidor todavia no implementa autenticacion
ni autorizacion.

Mantener escucha exclusiva en localhost.

## TD-003: Readiness del esquema

Prioridad: alta.

El readiness comprueba conectividad, pero no verifica
que todas las migraciones esten aplicadas.

## TD-004: Configuracion dinamica

Prioridad: alta.

El catalogo dispone de persistencia y contratos.

Falta implementar sus casos de uso, administracion,
seleccion y sincronizacion con proveedores.

## TD-005: Fechas y portabilidad

Prioridad: media.

Los mappers normalizan las fechas a UTC.

Validar tipos, precisiones y zonas horarias al
incorporar otros motores de persistencia.

## TD-006: Rendimiento de las pruebas

Prioridad: media.

Las pruebas aplican migraciones sobre bases aisladas.

Medir tiempos conforme aumente el conjunto de pruebas.

## TD-007: Documentacion general

Prioridad: media.

Completar README, arquitectura, roadmap, seguridad
y changelog.

## TD-008: Sincronizacion eficiente de catalogos

Prioridad: alta.

Implementar operaciones por lotes antes de habilitar
la sincronizacion completa de catalogos.

Preservar modelos existentes, autorizaciones y rutas.

## TD-009: Reordenamiento de rutas

Prioridad: alta.

Implementar una operacion atomica de reordenamiento
que evite conflictos temporales de unicidad.

## TD-010: Portabilidad de restricciones SQL

Prioridad: media.

Revisar nombres repetidos de restricciones unicas
compuestas antes de certificar PostgreSQL.

## TD-011: Gestion segura de configuraciones

Prioridad: alta.

Existe un resolvedor de credenciales por referencia.

Falta integrarlo con el ciclo de vida del servidor,
definir esquemas por adaptador y limitar tamano
y contenido de las configuraciones.

No almacenar claves API dentro del catalogo.

## TD-012: Concurrencia y consultas administrativas

Prioridad: media.

Evaluar actualizaciones concurrentes, paginacion
y limites de resultados.

## TD-013: Metadatos de modelos descubiertos

Prioridad: alta.

El contrato de descubrimiento representa operaciones
soportadas y limites de tokens del modelo.

El esquema persistente actual no almacena todos
estos metadatos.

Incorporarlos mediante migracion versionada antes
de implementar la sincronizacion persistente.

## TD-014: Capacidades de modelos

Prioridad: alta.

No inferir capacidades a partir de nombres.

Completar su verificacion mediante metadatos,
documentacion y pruebas expresamente autorizadas.

## TD-015: Resiliencia de proveedores

Prioridad: alta.

Completar pruebas de traduccion de errores HTTP,
fallos de transporte y cancelacion real.

Definir reintentos acotados y reutilizacion de
clientes para operaciones frecuentes.

No reintentar indiscriminadamente solicitudes
que puedan consumir cuotas.

## Politica

Ningun pendiente debe eliminarse del registro
sin implementacion y validacion verificables.

## Resolucion parcial TD-010

Fecha: 2026-12-15.

Corregida la colision de nombres entre restricciones
unicas compuestas de ai_routes.

Migracion correctiva: 8e21c407bd62.

Se incorporaron pruebas de preservacion de datos,
integridad referencial y reversibilidad.

Validacion local aprobada.

Permanece pendiente la certificacion de compatibilidad
con PostgreSQL.

## TD-016: Cobertura del descubrimiento externo

Prioridad: alta.

El listado real de Gemini no incluye Gemini Live,
aunque se realizaron pruebas experimentales de audio.

El catalogo debera distinguir registros manuales
y automaticos.

La ausencia de un modelo registrado manualmente
en un listado automatico no debera provocar
su desactivacion.

## TD-017: Trazabilidad del catalogo

Prioridad: alta.

Incorporar fechas de descubrimiento, ultima deteccion,
ultima verificacion y procedencia de los metadatos.

Distinguir disponibilidad tecnica, autorizacion
y condiciones economicas.

## Seguimiento del incremento 01.7

TD-008: implementada sincronizacion agrupada.
Pendiente validar rendimiento con catalogos grandes.

TD-013: implementada persistencia de operaciones
y limites de tokens. Pendiente validacion.

TD-016: implementada diferenciacion entre registros
manuales y descubiertos. Pendiente administracion
segura de registros manuales.

TD-017: implementada trazabilidad temporal.
Pendiente flujo de verificacion efectiva.

## TD-018: Coordinacion de escrituras administrativas

Prioridad: alta.

La revision del catalogo protege sincronizaciones
concurrentes.

Las futuras operaciones administrativas sobre modelos
deberan participar en un mecanismo compatible de
control de concurrencia.

Incorporar pruebas con multiples procesos y carga.

## TD-019: Procedencia de capacidades

Prioridad: alta.

Actualmente se conserva la union de capacidades
existentes y descubiertas.

Separar evidencia declarada, verificada y obsoleta
antes de habilitar inferencia automatica.

La presencia de una capacidad historica no implica
que continue disponible.

## TD-020: Restricciones de nuevos metadatos

Prioridad: media.

Los limites de tokens, origen y fechas se validan
en el dominio.

Evaluar restricciones SQL adicionales mediante
una migracion segura que preserve las relaciones.

## Seguimiento del incremento 01.8

TD-004: incorporados casos de uso administrativos
y CLI local. Pendiente API HTTP autenticada y
administracion completa de modelos y rutas.

TD-011: incorporada validacion de referencias de
credenciales en la CLI. Pendiente centralizar
la validacion en el dominio e integrar la carga
segura de secretos con el ciclo de vida del servidor.

TD-016: pendiente registro administrativo manual
de modelos que no aparecen en el descubrimiento.

## TD-021: Contratos de salida administrativa

Prioridad: media.

La CLI proporciona resultados JSON explicitos.

Definir esquemas de salida reutilizables y
versionados antes de implementar la API HTTP.

## TD-022: Cobertura de CLI

Prioridad: media.

Incorporar pruebas de procesos completos, codigos
de salida, errores y ausencia de secretos en stdout
y stderr.

## TD-023: Configuraciones experimentales anteriores

Prioridad: media.

Migrar las configuraciones experimentales de
Gemini hacia el catalogo y resolvedor de credenciales.

Retirar las configuraciones antiguas solamente
cuando existan reemplazos funcionales y validados.

## Seguimiento del incremento 01.9A

TD-011: implementada resolucion automatica de secretos
mediante variables de entorno y archivo privado.

Pendiente validar la referencia desde todos los
casos de uso administrativos, definir configuraciones
por adaptador y completar el ciclo de vida del motor.

TD-023: permanece pendiente retirar la configuracion
experimental anterior de Gemini cuando todos sus
usos hayan sido sustituidos y validados.

## TD-024: Proteccion de secretos en reposo

Prioridad: alta antes de un despliegue compartido.

El archivo .env.secrets no esta cifrado.

Documentar permisos de acceso y evaluar integracion
con gestores de secretos del sistema operativo.

No incluir secretos en respaldos no protegidos.

## TD-025: Ciclo de vida de credenciales

Prioridad: alta antes de habilitar inferencia.

La resolucion actual permite rotacion mediante
lecturas bajo demanda.

Las operaciones frecuentes deberan reutilizar
clientes y gestionar rotacion, invalidacion y
cierre seguro de recursos sin bloquear el servidor.

## Cierre parcial TD-011

Resolucion automatica de credenciales implementada
y validada mediante sincronizacion real.

Permanece pendiente la validacion transversal de
referencias, la configuracion especifica por adaptador
y la integracion definitiva con el lifespan.

TD-024 y TD-025 permanecen abiertos.

## Cierre del incremento 01.9B

TD-016: resuelto para el alcance actual.
Registro manual y preservacion tras sincronizacion
validados con Gemini 4 Live.

TD-018: resuelto para las operaciones administrativas
implementadas. Extender a futuras operaciones.

TD-021: esquemas de salida implementados y validados.
Pendiente versionado HTTP.

TD-026, TD-027, TD-028 y TD-029 permanecen abiertos.

## Seguimiento del incremento 01.9C

TD-014: implementada evaluacion independiente de
evidencias. Pendiente ejecutar verificaciones reales.

TD-017: incorporada trazabilidad temporal por
capacidad. Pendiente actualizar la semantica del
campo historico last_verified_at de AIModel.

TD-018: incorporadas las escrituras de evidencias
al mecanismo de revisiones administrativas.

TD-019: separados catalog_hints y evidencias
efectivas. Pendiente integrar esta distincion
en el router y retirar usos ambiguos del campo
historico capabilities.

## TD-030: Ejecutor de pruebas tecnicas

Prioridad: alta.

Construir casos de uso autorizados para verificar
capacidades mediante adaptadores.

Registrar resultados, procedencia y referencias
a artefactos tecnicos.

No ejecutar pruebas externas sin verificar
previamente la politica economica.

El repositorio interno admite evidencias tecnicas,
pero su procedencia todavia no se autentica.

## TD-031: Vigencia y revocacion de disponibilidad

Prioridad: alta.

La disponibilidad del modelo y las capacidades
son conceptos independientes.

Implementar verificaciones de disponibilidad
para modelos manuales y criterios de caducidad.

No marcar modelos disponibles automaticamente
mediante observaciones de capacidades.

## TD-032: Autorizacion de inferencia consistente

Prioridad: critica antes de habilitar inferencia.

El reporte de capacidades es una consulta
informativa y no una autorizacion atomica.

El router debera reevaluar autorizaciones,
evidencias y condiciones economicas al ejecutar.

Resolver concurrencia entre revocaciones,
seleccion de modelos y operaciones en curso.

## TD-033: Infraestructura de escritura compartida

Prioridad: media.

Los repositorios administrativos y de evidencias
comparten patrones de incremento de revision
y auditoria transaccional.

Extraer una infraestructura comun cuando se
incorporen las operaciones economicas, evitando
duplicacion de reglas de escritura.

## TD-034: Gobierno de evidencias

Prioridad: alta antes del despliegue compartido.

Definir periodos maximos de vigencia por capacidad,
retencion, procedencia autenticada y proteccion
del historial.

Actualmente la vigencia se indica explicitamente
en cada observacion administrativa.

## Cierre del incremento 01.9C

TD-014: infraestructura de evidencias validada.
Pendiente verificacion tecnica real.

TD-018: coordinacion de escrituras de evidencias
validada.

TD-019: separacion entre indicios y evidencias
implementada y validada.
Pendiente integracion con el router.

TD-030 a TD-034 permanecen abiertos.

## Seguimiento del incremento 01.9D

TD-001: implementada politica economica restrictiva.

Pendiente integrar obligatoriamente el control
economico con cada ejecucion externa.

TD-018: configuracion economica incorporada
a las revisiones del catalogo.

TD-029: incorporada prueba de reservas concurrentes
dentro de un proceso con sesiones independientes.
Pendientes pruebas multiproceso y carga sostenida.

TD-032: incorporada revalidacion economica previa
al despacho.

Pendiente autorizacion integral de capacidades,
disponibilidad y coordinacion con el envio real.

TD-033: permanece pendiente extraer infraestructura
comun de revisiones y auditoria.

## TD-035: Cuotas externas y superpuestas

Prioridad: critica antes de ampliar proveedores.

Las cuotas locales no conocen el consumo externo.

Un modelo puede estar sujeto simultaneamente
a restricciones por modelo, proyecto y operacion.

Implementar grupos superpuestos y vinculacion
segura de identidades economicas de proyectos.

## TD-036: Recuperacion de reservas

Prioridad: critica antes de habilitar inferencia.

Implementar consulta administrativa del ledger,
recuperacion tras caidas y conciliacion de
operaciones despachadas sin resultado.

Incorporar correlacion de solicitudes y
proteccion frente a reintentos duplicados.

## TD-037: Sesiones Live

Prioridad: alta.

Implementar reservas y contabilizacion continua,
limites de duracion, concurrencia de sesiones,
tokens de audio y cancelacion controlada.

No utilizar cuotas de solicitudes convencionales
como sustituto del control de sesiones Live.

## TD-038: Procedencia economica

Prioridad: alta.

Vincular las confirmaciones de gratuidad al
proyecto real y a la identidad de facturacion.

Revalidar ante rotaciones de credenciales
o cambios en las condiciones del proveedor.

Mantener historial completo de evidencias economicas.

## TD-039: Ejecucion autorizada

Prioridad: critica.

Construir un unico gateway de inferencia que
obligue a reservar, revalidar, despachar y conciliar.

Impedir reintentos externos sin nuevas autorizaciones.

Incorporar estimadores conservadores de tokens,
limites de salida y cancelacion segura.

## TD-040: Escalabilidad economica

Prioridad: media.

La coordinacion economica actual serializa
escrituras mediante una fila global.

Evaluar bloqueos por grupo, indices adicionales,
retencion del ledger y portabilidad PostgreSQL.

## TD-041: CLI economica

Prioridad: media.

Integrar la CLI economica con el dispatcher
administrativo principal.

Definir esquemas versionados de salida y
pruebas completas de procesos administrativos.

## Cierre del incremento 01.9D

TD-001: infraestructura economica validada.
Pendiente aplicacion obligatoria en el gateway.

TD-018: escrituras economicas coordinadas
con las revisiones del catalogo.

TD-029: concurrencia de reservas validada
mediante sesiones independientes.

TD-032: revalidacion economica previa al
despacho implementada y validada.

TD-035 a TD-041 permanecen abiertos.

Priorizar TD-036 y TD-039 antes de habilitar
las primeras operaciones reales de inferencia.

## Seguimiento del incremento 02.1

TD-001: conectado el gobierno economico
al nuevo gateway de inferencia.

Pendiente comprobar que todos los futuros puntos
de entrada utilizan exclusivamente el gateway.

TD-032: incorporada revalidacion de destinos,
capacidades y autorizaciones administrativas.

Pendiente autorizacion tecnica y economica
atomica previa al despacho.

TD-036: permanece abierto.

Priorizar recuperacion de reservas pendientes
antes de conectar adaptadores externos reales.

TD-039: implementado gateway inicial de ejecucion.

Pendiente estimacion conservadora, recuperacion
persistente, adaptadores reales y restricciones
sobre reintentos internos del proveedor.

## TD-042: Cancelacion y recuperacion duradera

Prioridad: critica antes de habilitar inferencia real.

Una cancelacion repetida, cierre abrupto del proceso
o fallo de persistencia puede interrumpir
la conciliacion de reservas.

Implementar recuperacion duradera e identificadores
de correlacion.

No asumir consumo cero ante un resultado desconocido.

## TD-043: Autorizacion integral de despacho

Prioridad: critica antes de habilitar inferencia real.

Existe una ventana entre la revalidacion tecnica
y el despacho economico.

Integrar revision esperada del catalogo y vigencia
de evidencias con la transaccion de despacho.

Definir semantica de revocacion para operaciones
ya autorizadas y operaciones en curso.

## TD-044: Limites de solicitudes

Prioridad: alta antes de exponer una API publica.

Los contratos iniciales validan mensajes y
presupuestos de tokens.

Pendiente incorporar limites configurables de
cantidad de mensajes, tamano de entradas,
contexto acumulado y recursos de procesamiento.

## TD-045: Validacion semantica de respuestas

Prioridad: alta antes del adaptador real.

El contrato de texto representa respuestas,
motivos de finalizacion y consumo.

Los adaptadores deben validar estrictamente
las respuestas externas, incluyendo metadatos,
categorias adicionales de tokens y resultados
bloqueados por politicas del proveedor.

## Cierre del incremento 02.1

TD-001: integracion economica del gateway validada.
Pendiente garantizar su uso obligatorio desde
todos los futuros puntos de entrada.

TD-032: revalidacion tecnica y administrativa
validada mediante pruebas seleccionadas.

TD-039: gateway inicial validado.
Pendientes adaptadores reales, estimacion
conservadora y recuperacion persistente.

TD-036 y TD-042:
prioridad inmediata para el incremento 02.2.

TD-043:
resolver antes de habilitar inferencia externa.

TD-044 y TD-045:
permanecen abiertos.

## Seguimiento del incremento 02.2A

TD-036: implementada inspeccion administrativa
del ledger y recuperacion de reservas.

Pendientes correlacion persistente de solicitudes
e idempotencia de ejecucion externa.

TD-042: incorporado mecanismo administrativo
de recuperacion duradera.

Pendiente recuperacion automatica coordinada
con el ciclo de vida de los ejecutores.

TD-043: permanece abierto.

Resolver en el incremento 02.2B antes de habilitar
adaptadores externos reales.

TD-033: reutilizada infraestructura economica
mediante herencia de repositorios.

Pendiente extraer coordinador transaccional comun.

## TD-046: Identidad y ciclo de vida de ejecutores

Prioridad: alta antes del funcionamiento continuo.

La recuperacion requiere confirmacion administrativa
de que los procesos de inferencia estan detenidos.

Implementar identificadores de ejecutores,
deteccion de actividad y recuperacion segura
de operaciones realmente abandonadas.

No inferir abandono solamente a partir de la edad.

## TD-047: Reconciliacion de consumo desconocido

Prioridad: alta.

Permitir incorporar posteriormente evidencias
fiables de consumo informado por el proveedor.

Preservar la trazabilidad del resultado original.

No liberar automaticamente grupos bloqueados
sin revisar la causa y las restricciones externas.

## TD-048: Consultas operativas del usage ledger

Prioridad: media.

La CLI inicial permite filtrado por estado
y consultas acotadas.

Pendientes paginacion mediante cursor,
filtros temporales, consultas de incidentes
y politicas de retencion.

Evaluar indices mediante mediciones reales
antes de optimizar.

## Cierre del incremento 02.2A

TD-036: recuperacion administrativa validada.
Pendiente identidad persistente de solicitudes.

TD-042: recuperacion duradera administrativa validada.
Pendiente recuperacion automatica coordinada.

TD-043: prioridad inmediata para 02.2B.

TD-033 y TD-046 a TD-048 permanecen abiertos.

## Seguimiento del incremento 02.2B

TD-032: incorporada autorizacion transaccional
en el repositorio de ejecucion autorizado.

Pendiente integracion obligatoria con el gateway.

TD-036: identidad persistente mediante UUID de reserva.

Pendiente propagacion desde las solicitudes
del motor de ejecucion.

TD-043: implementada comprobacion atomica
de revision, evidencias y economia.

Pendiente validacion e integracion.

TD-010: la autorizacion transaccional inicial
se restringe explicitamente a SQLite.

TD-033: existe logica compartida y parcialmente
duplicada entre repositorios economicos.

Extraer primitivas transaccionales comunes
antes de ampliar las modalidades de ejecucion.

## TD-049: Identidad semantica de solicitudes

Prioridad: alta.

El UUID permite rechazar nuevas reservas
con identificadores previamente utilizados.

Pendiente persistir un fingerprint del contenido
y el contexto original de autorizacion.

No reconstruir ni reanudar automaticamente
operaciones previamente reservadas.

## TD-050: Uso obligatorio de despacho autorizado

Prioridad: critica antes de inferencia real.

El repositorio economico anterior conserva
operaciones de bajo nivel.

InferenceGateway debe depender del contrato
AuthorizedExecutionRepository.

No exponer rutas alternativas capaces de
invocar adaptadores externos sin autorizacion.

## Integracion final del incremento 02.2B

TD-032: integrado despacho transaccional
en InferenceGateway.

Pendiente validacion local.

TD-036: incorporada identidad persistente
de solicitudes mediante UUID.

Pendiente persistencia de resultados
y correlacion con futuras sesiones.

TD-043: integrada autorizacion atomica
de despacho para SQLite.

Pendiente validacion local.

TD-050: sustituido el puerto economico
convencional del gateway por el contrato
AuthorizedExecutionRepository.

Pendiente garantizar que los futuros
adaptadores externos solo sean utilizados
mediante el Composition Root autorizado.

TD-049: permanece abierto.

TD-044: siguiente prioridad de implementacion.

TD-045: resolver durante la implementacion
del adaptador externo.

## TD-051: Retencion de identificadores

Prioridad: alta antes de implementar
politicas de eliminacion del usage ledger.

La identidad de solicitud utiliza la clave
primaria de la reserva economica.

Eliminar reservas permite reutilizar
sus identificadores anteriores.

Definir retencion de claves de idempotencia
independiente de la retencion de consumo.

## TD-052: Tratamiento de fallos de persistencia

Prioridad: alta.

El gateway conserva las reservas cuyo
resultado de despacho es incierto.

Pendiente clasificacion y sanitizacion
de errores inesperados de persistencia,
correlacion de incidentes y recuperacion
automatica coordinada.

## Cierre del incremento 02.2B

TD-032: despacho transaccional integrado
y validado localmente.

TD-043: resuelto para el motor SQLite.

TD-050: integracion obligatoria del repositorio
autorizado en el gateway completada.

Pendiente verificar el uso exclusivo del gateway
al incorporar adaptadores externos reales.

TD-036: identidad persistente de solicitudes
implementada y validada.

Pendientes correlacion con sesiones y persistencia
de resultados conversacionales.

TD-044: siguiente prioridad.

TD-045, TD-046, TD-047, TD-048, TD-049,
TD-051 y TD-052 permanecen abiertos.

## Seguimiento del incremento 02.3

TD-044: implementados limites de solicitudes
a nivel de dominio y aplicacion.

Pendientes limites HTTP y proteccion previa
a la construccion de contratos de dominio.

TD-039: incorporado estimador local configurable.

Pendientes adaptadores externos reales
y calibracion de perfiles.

TD-045: resolver durante la implementacion
del adaptador real de Gemini.

## TD-053: Calibracion de estimaciones

Prioridad: alta.

La heuristica basada en bytes UTF-8 no garantiza
un limite superior para todos los modelos.

Comparar estimaciones y consumo real.

Evaluar categorias adicionales de tokens.

Calibrar perfiles por proveedor y modelo.

Mantener bloqueos preventivos ante excesos
o consumos desconocidos.

## TD-054: Control del presupuesto de razonamiento

Prioridad: critica antes de inferencia real.

La reserva adicional contempla posibles tokens
de razonamiento, pero no limita su generacion.

Verificar las restricciones disponibles
para cada modelo y adaptador.

No habilitar operaciones sin una politica
conservadora de presupuesto y ejecucion.

## TD-055: Administracion de perfiles de estimacion

Prioridad: media.

Los perfiles se configuran localmente
mediante variables de entorno.

Pendientes persistencia, versionado,
auditoria y administracion desde el dashboard.

## TD-056: Limites de transporte

Prioridad: alta antes de exponer inferencia
mediante FastAPI o WebSocket.

Aplicar limites de tamano antes de deserializar.

Controlar concurrencia y recursos de procesamiento.

Los limites de dominio no sustituyen
la proteccion de transporte.

## Cierre del incremento 02.3

TD-044: limites de solicitudes implementados
y validados a nivel de aplicacion.

TD-039: estimador configurable integrado
y validado.

TD-045 y TD-054:
prioridad inmediata para el incremento 02.4.

TD-053: pendiente calibracion real.

TD-055 y TD-056 permanecen abiertos.

## Seguimiento del incremento 02.4

TD-039: implementado adaptador REST de Gemini.

Pendiente validacion integral y habilitacion
controlada mediante el gateway.

TD-045: incorporada validacion estructural
de respuestas Gemini.

Pendiente tratamiento de nuevas modalidades
y preservacion de consumo conocido ante
respuestas semanticamente invalidas.

TD-053: pendiente calibracion real.

TD-054: incorporados modos de razonamiento
configurables.

Pendiente confirmar sus restricciones
reales antes de ejecutar.

## TD-057: Prevalidacion de adaptadores

Prioridad: critica antes de inferencia real.

La configuracion de ejecucion y las
credenciales se validan actualmente
dentro del adaptador.

Una configuracion invalida puede detectarse
despues de reservar y despachar.

Incorporar prevalidacion local antes de
la autorizacion economica definitiva.

## TD-058: Ciclo de vida del cliente HTTP

Prioridad: media.

El adaptador utiliza un cliente HTTP
por operacion.

Evaluar reutilizacion de conexiones
mediante un cliente asociado al lifespan.

Medir rendimiento y consumo de recursos.

## TD-059: Desglose persistente de tokens

Prioridad: media.

Se conserva el consumo total y los
componentes basicos de entrada y salida.

Pendiente persistencia de razonamiento,
cache y otras categorias de consumo.

## TD-060: Clasificacion economica de errores HTTP

Prioridad: alta.

Los errores posteriores al despacho
se concilian como consumo desconocido.

Evaluar evidencia fiable de rechazos
sin consumo antes de permitir liberacion
de reservas o grupos.

## TD-061: Firmas y contexto del proveedor

Prioridad: alta antes de conversacion avanzada.

Los contratos actuales representan texto
y roles genericos.

Evaluar preservacion de firmas de razonamiento
y otros metadatos requeridos por modelos Gemini.

## TD-062: Sanitizacion de errores tipados

Prioridad: alta.

El gateway conserva errores ProviderError
para permitir clasificacion posterior.

Los adaptadores deben garantizar mensajes
sin credenciales ni contenido sensible.

Evaluar sanitizacion centralizada.

## Seguimiento del incremento 02.4B

TD-057: implementada prevalidacion local
de adaptadores antes de reservar recursos.

Pendiente validacion local.

TD-050: incorporado Composition Root operativo
con registro de preflight obligatorio.

Los constructores de bajo nivel permanecen
disponibles para pruebas y composicion interna.

TD-039: incorporadas pruebas integrales
del adaptador Gemini con el ledger economico.

Pendiente primera ejecucion real autorizada.

TD-053 y TD-054:
prioridad inmediata antes del primer probe real.

TD-058 a TD-062 permanecen abiertos.

## TD-063: Rotacion coordinada de credenciales

Prioridad: alta.

Las operaciones preparadas conservan
la credencial resuelta durante el preflight.

Pendiente coordinar cambios de secretos
con revisiones de credenciales y autorizaciones.

## TD-064: Aislamiento de adaptadores

Prioridad: alta antes de incorporar plugins
o adaptadores de terceros.

Los adaptadores son componentes internos
de confianza.

El gateway controla el flujo operativo,
pero Python no constituye una frontera
de aislamiento entre componentes.

Evaluar mecanismos de aislamiento cuando
se incorporen extensiones no confiables.

## Cierre del incremento 02.4

TD-057: resuelto para el adaptador Gemini.

TD-039: adaptador REST integrado y validado
mediante transporte simulado.

TD-050: Composition Root operativo validado.

TD-045: validacion estructural implementada.

TD-053 y TD-054: prioridad inmediata
para el incremento 02.5.

TD-058 a TD-064 permanecen abiertos.

Pendiente verificar comportamiento real
del proveedor y calibrar el consumo.

## Seguimiento del incremento 02.5A

TD-014: incorporado servicio de verificaciones
tecnicas para capacidad TEXT.

Pendiente primera verificacion externa.

TD-030: implementada persistencia automatizada
de evidencia tecnica.

Pendiente validacion local y real.

TD-034: vencimiento configurable de evidencias.

Pendiente politica de renovacion automatica.

TD-053 y TD-054:
prioridad inmediata para 02.5B.

## TD-065: Persistencia de resultados de probes

Prioridad: media.

Las evidencias positivas referencian una
reserva economica persistente.

Los resultados semanticos completos
no se almacenan actualmente.

Evaluar persistencia estructurada de resultados,
versiones de pruebas y causas de rechazo.

## TD-066: Recuperacion de evidencias tecnicas

Prioridad: alta.

La ejecucion economica y el registro
de evidencia son transacciones independientes.

Un fallo posterior a la conciliacion
puede impedir el registro de evidencia.

No repetir automaticamente la inferencia.

Evaluar persistencia de resultados intermedios
y recuperacion idempotente de evidencias.

## TD-067: Estrategias de verificacion

Prioridad: media.

La primera estrategia verifica capacidad TEXT
mediante un desafio de coincidencia exacta.

Incorporar estrategias independientes para
vision, audio, embeddings, structured output
y tool calling.

## TD-068: Renovacion de capacidades

Prioridad: media.

Las evidencias tienen vencimiento explicito.

Pendiente programacion de nuevas verificaciones
segun vigencia, disponibilidad y presupuesto.

No renovar capacidades revocadas
sin autorizacion correspondiente.

## TD-069: Vigencia de perfiles de ejecucion

Prioridad: alta.

Las evidencias actuales se vinculan al modelo
y a la reserva economica.

Pendiente vincularlas a una huella persistente
de configuracion de ejecucion, estimacion
y revision de credenciales.

Evaluar invalidacion de evidencias
ante cambios incompatibles de configuracion.

## Cierre del incremento 02.5A

TD-014: servicio de verificacion tecnica
implementado y validado para capacidad TEXT.

TD-030: persistencia automatizada de evidencias
validada mediante ejecuciones simuladas.

TD-034: vencimiento de evidencias validado.

TD-053 y TD-054:
prioridad inmediata para 02.5B.

TD-065 a TD-069 permanecen abiertos.

Pendiente primera verificacion real
contra un proveedor externo.

## TD-070: Unificacion de interfaces CLI

Prioridad: baja.

Las CLI administrativas existentes se encuentran
en vaguito/cli.

La CLI de verificaciones tecnicas se encuentra
en vaguito/modules/ai/cli.

Evaluar una estructura uniforme para los puntos
de entrada administrativos.

Mantener compatibilidad con comandos existentes.

No modificar durante la primera verificacion real.

## Cierre del incremento 02.5

TD-014: primera verificacion tecnica real
completada para capacidad TEXT.

TD-030: persistencia automatizada de
evidencia real validada.

TD-039: adaptador Gemini validado mediante
ejecucion externa real.

TD-053: primera muestra de calibracion.

Reserva: 1466 tokens.
Consumo real: 59 tokens.

Pendiente ampliar muestras antes de
modificar perfiles de estimacion.

TD-054: configuracion MINIMAL aceptada
por Gemini 3.5 Flash Lite en prueba real.

No constituye garantia absoluta de
consumo maximo de razonamiento.

TD-065 a TD-070 permanecen abiertos.

## TD-071: Instrumentacion de latencia de inferencia

Prioridad: media.

Primera ejecucion real:
16.95 segundos de duracion registrada.

Instrumentar tiempos independientes de:

- Resolucion de destino.
- Estimacion de tokens.
- Adapter preflight.
- Reserva economica.
- Despacho autorizado.
- Transporte HTTP.
- Respuesta del proveedor.
- Interpretacion de respuesta.
- Conciliacion economica.
- Persistencia de evidencia.

Utilizar posteriormente las metricas
para decisiones del Dynamic Model Router.

No establecer conclusiones estadisticas
a partir de una unica ejecucion.

## TD-072: Routing snapshot consistency

Prioridad: alta.

Las decisiones de routing representan
observaciones temporales del catalogo,
capacidades y estado economico.

La seleccion no garantiza que las condiciones
permanezcan vigentes hasta la ejecucion.

Implementar deteccion de cambios entre
descubrimiento, evaluacion y despacho.

Mantener las garantias transaccionales
del inference gateway.

Resolver durante 02.6B y 02.6D.

## TD-073: Routing candidate evaluation scalability

Prioridad: media.

Evitar consultas N+1 durante el descubrimiento
y evaluacion de candidatos.

Evaluar consultas agrupadas, limites
de candidatos y snapshots de lectura.

No realizar solicitudes externas durante
la seleccion.

Resolver progresivamente durante 02.6B.

## TD-074: Routing decision persistence

Prioridad: media.

Los contratos iniciales representan decisiones
de routing en memoria.

Evaluar persistencia de decisiones,
motivos de exclusion y politica de ranking.

Evitar almacenar contenido de usuario
o informacion sensible innecesaria.

Relacionar decisiones con solicitudes
y reservas economicas futuras.

## TD-075: Adaptive model ranking

Prioridad: baja.

El ranking inicial sera determinista
y basado en configuracion explicita.

Incorporar posteriormente:

- Latencia historica.
- Consumo real de tokens.
- Tasa de errores.
- Disponibilidad observada.
- Calidad por tipo de tarea.

Requiere instrumentacion y suficientes
muestras representativas.

Dependencia: TD-071.

No implementar durante 02.6A.

## Actualizacion TD-072

El repositorio existente de rutas permite
modificar prioridad y estado de habilitacion
sin incrementar la revision del proveedor.

La revision del catalogo no constituye
una version completa de una ruta.

La elegibilidad debe comprobar nuevamente:

- Identidad de la ruta.
- Proposito.
- Modelo asociado.
- Prioridad.
- Estado de habilitacion.

La integracion con el gateway debera
resolver cambios concurrentes de rutas.

## Actualizacion TD-073

Descubrimiento agrupado implementado.

Una consulta JOIN con proyeccion de columnas.

Limite de candidatos obligatorio.

Desbordamiento explicito sin truncamiento.

Pendiente evaluacion agrupada de elegibilidad
y medicion del numero total de consultas.

## Actualizacion TD-072

Implementada revalidacion de identidad
durante la elegibilidad tecnica.

Snapshot agrupado de rutas, modelos,
proveedores y evidencia reciente.

Cambios de prioridad detectados
independientemente de catalog_revision.

Pendiente revalidacion definitiva
durante la integracion con el gateway.

## Actualizacion TD-073

Lectura agrupada de snapshots implementada.

Consulta limitada por cantidad de candidatos.

No se recupera el historial completo
de evidencia tecnica.

Prueba instrumental del numero de consultas.

Pendiente lectura economica agrupada.

## TD-076: Typed preflight rejection reasons

Prioridad: media.

Los errores especificos de preparacion
pueden compartir ExecutionConfigurationError.

Introducir categorias tipadas para:

- Perfil inexistente.
- Credencial no disponible.
- Configuracion de generacion incompatible.
- Configuracion del adaptador invalida.

No interpretar mensajes de excepciones
para determinar motivos de rechazo.

## TD-077: Routing preflight overhead

Prioridad: media.

La elegibilidad tecnica puede construir
un callback de ejecucion por candidato.

El callback nunca se ejecuta.

La preparacion se repite posteriormente
en el inference gateway.

Evaluar una interfaz de validacion local
sin retencion innecesaria de credenciales
ni construccion repetida de payloads.

Preservar las garantias del preflight
antes de cualquier reserva economica.

Los preparadores registrados deben
respetar el contrato de operacion local.

## Actualizacion TD-072

Implementada revalidacion del estado
del catalogo durante la evaluacion economica.

La evaluacion tecnica y economica
utilizan snapshots separados.

La seleccion no representa una
autorizacion transaccional.

Pendiente revalidacion de ruta y
capacidades requeridas durante 02.6D.

## Actualizacion TD-073

Implementada lectura economica agrupada.

Agregaciones limitadas a grupos asociados
con los candidatos solicitados.

Expresiones SQL de consumo compartidas
con el repositorio economico transaccional.

Pendiente instrumentacion adicional
del numero de consultas y query plans.

## TD-078: Routing economic observation freshness

Prioridad: alta.

El consumo economico puede cambiar
despues de evaluar un candidato.

Las politicas y capacidades pueden vencer
entre evaluacion y ejecucion.

La autorizacion transaccional debe
revalidar todas las condiciones requeridas.

No reutilizar snapshots de routing
como autorizaciones de ejecucion.

Resolver durante 02.6D.

## TD-079: Economic rejection granularity

Prioridad: media.

Los motivos economicos actuales utilizan
categorias generales para:

- Cuotas insuficientes.
- Coordinacion no disponible.
- Retroceso del reloj.
- Grupos pendientes de conciliacion.

Evaluar motivos tipados mas especificos
para diagnosticos administrativos.

Evitar interpretar mensajes de excepciones.

## TD-080: Routing economic query performance

Prioridad: media.

Medir consultas agrupadas con volumenes
representativos del usage ledger.

Evaluar indices para despachos antiguos
y agregaciones por grupo economico.

Comprobar query plans antes de introducir
nuevas migraciones.

No optimizar prematuramente.

## Actualizacion TD-073

Composicion completa del router implementada.

Limite compartido entre descubrimiento,
snapshots tecnicos y snapshots economicos.

Prueba instrumental del flujo completo.

Pendiente benchmarking con volumenes
representativos y analisis de query plans.

## Actualizacion TD-075

RankingStrategy implementado.

PriorityRankingStrategy disponible
como estrategia inicial determinista.

Ranking adaptativo permanece pendiente
hasta disponer de metricas confiables.

Las restricciones tecnicas y economicas
no pueden ser compensadas mediante scoring.

## TD-081: Routing candidate limit portability

Prioridad: baja.

RoutingSettings establece un limite
operativo conservador de 256 candidatos.

El limite considera la cantidad de
parametros SQL de las consultas agrupadas.

Evaluar mecanismos de batching o tablas
temporales si el catalogo futuro requiere
evaluaciones superiores a este limite.

## TD-082: Ranking observation metadata

Prioridad: media.

RoutingDecision conserva el timestamp
de finalizacion de la seleccion.

Las observaciones tecnicas y economicas
pueden corresponder a momentos diferentes.

Evaluar timestamps individuales,
duraciones y trazabilidad de snapshots
para diagnostico avanzado.

La decision no constituye una garantia
de disponibilidad futura.

## Actualizacion TD-072 y TD-078

Revalidacion transaccional implementada
para ejecuciones vinculadas al router.

## TD-083: Persistent routing authorization binding

Prioridad: media.

El contexto de routing se conserva en memoria
durante la ejecucion autorizada.

Pendiente persistir su fingerprint para impedir
sustituciones entre reserva y despacho por
consumidores internos y facilitar auditoria.

## TD-084: Routed execution fallback

Prioridad: alta.

Definir errores recuperables y no recuperables.

Evitar ejecuciones duplicadas y reintentos
ante resultados economicos inciertos.

Implementar durante 02.7.

## TD-085: Fallback execution phase reporting

Prioridad: alta.

El gateway debe comunicar fases de fallo
confirmadas, sin inferirlas del tipo de error.

Resolver durante 02.7B.

## TD-086: Persistent logical execution identity

Prioridad: media.

Fallback posterior a una reserva cancelada
requiere proteccion persistente contra
ejecuciones logicas duplicadas.

## TD-087: Economic denial classification

Prioridad: media.

Diferenciar rechazos economicos locales
de fallos globales de coordinacion.

## Actualizacion TD-085

Reporte de fases implementado.

Pendiente integracion con el motor de fallback.

Los repositorios deben garantizar rollback confirmado
antes de propagar errores recuperables de reserva.

## Actualizacion TD-084 y TD-085

Motor de fallback y reporte de fases integrados.

Pendiente composicion operativa y pruebas end-to-end.

## TD-088: Shared execution result validation

Prioridad: baja.

Unificar validacion de resultados entre
RoutedInferenceGateway y FallbackEngine.

## Actualizacion TD-084 y TD-085

Fallback integrado con composicion operativa.

## TD-089: Shared gateway composition

Prioridad: baja.

Unificar construccion de dependencias entre
las composiciones routed y fallback.

Mantener compatibilidad con las interfaces
existentes.

## TD-090: Conversation execution consistency

Prioridad: alta.

Garantizar consistencia entre ejecuciones
economicas y persistencia de respuestas.

Evitar duplicados ante interrupciones.

Resolver durante Conversation Orchestration.

## TD-091: Conversation content limits

Prioridad: media.

Definir limites configurables de contenido,
contexto y almacenamiento.

Resolver durante Context Window & Token Budget.

## Actualizacion TD-090

El esquema impide duplicar identificadores
de ejecucion en mensajes del asistente.

Pendiente verificar la ejecucion finalizada
y garantizar consistencia durante la orquestacion.

## TD-092: Conversation storage portability

Prioridad: baja.

Validar concurrencia, aislamiento transaccional
y rendimiento sobre PostgreSQL antes de
habilitar motores alternativos.

SQLite permanece como motor principal.

## Actualizacion TD-091

Limites de contexto implementados.

Pendiente integracion con configuracion operativa,
estimacion de tokens y limites de almacenamiento.

## TD-093: Historical context compression

Prioridad: baja.

Evaluar resumen y recuperacion de historial omitido
durante la etapa 03 - Memory & Intelligence.

## Actualización TD-090 y TD-091

La orquestación contrasta la respuesta con el ledger antes del append.
La recuperación registra la pérdida de respuesta sin reconstruirla.
El contexto usa los mínimos efectivos y la estimación por candidato.
Quedan abiertos el presupuesto adaptativo y los límites de retención
del historial en disco.

## TD-094 — Coordinación de ejecutores fuera de SQLite local

La exclusión entre procesos cubre turnos de ConversationService y
sus dos recuperaciones bajo las condiciones de ADR-0021. Verificar el
bloqueo en Windows. Antes de usar varias máquinas o bases remotas,
diseñar y probar coordinación distribuida que impida despachos tardíos.
Otros clientes del gateway siguen requiriendo parada administrativa
para la recuperación económica. Evaluar identidad del operador si
se habilitan varios administradores.

## TD-095 — Aislamiento y ciclo de vida de la memoria

Prioridad alta antes de compartir una instalación o exponerla por red.

La memoria actual pertenece al único operador de la base local.
Para una instalación familiar se necesitan identidades verificadas, autorización
por usuario y dispositivo, aislamiento de lecturas y escrituras y pruebas
de acceso cruzado. Definir cifrado, retención, expiración, copias y tratamiento
de datos que el asistente pueda repetir en su respuesta. El borrado de una
fila no garantiza eliminación física ni revocación de solicitudes en curso.

## TD-096 — Selección asistida de recuerdos

Prioridad media. Evaluar sugerencias revisables, origen, relevancia y
presupuesto por candidato. Mantener el consentimiento de escritura y envío.
La selección actual por versión es deliberadamente manual. TD-093 sigue abierta.

## Actualización TD-096

Selección por temas, propuestas por frase, confirmación explícita,
versiones y presupuesto en bytes implementados en la consola interactiva.
Quedan pendientes el análisis semántico de expresiones libres, evaluación
de precisión con ejemplos en español y ajuste del presupuesto por candidato.
No hay procedencia persistente para propuestas ni gestión de varias personas.
La fecha de actualización y la versión pertenecen al dato aceptado.

## TD-097 — Alcance de las correcciones en otras sesiones

Un cambio confirmado dentro del chat separa su historial posterior.
Otra sesión abierta puede conservar texto previo en su propio historial.
Evaluar invalidación entre procesos y avisos al operador antes de enviar
un turno con datos corregidos o eliminados. El alcance del olvido y las
restricciones de la instalación individual de TD-095 siguen vigentes.

## TD-096 — Avance de interpretación semántica

El clasificador incorporado cubre una sola intención entre siete temas
con revisión humana. Quedan pendientes medir aciertos y abstenciones en
paráfrasis inéditas y evaluar múltiples intenciones. Mantener pruebas de
negaciones, terceros, inyección y valores literales.

## TD-098 — Retención de interpretaciones

Los turnos técnicos aislados se conservan como conversaciones ordinarias.
Definir una política de retención y diferenciación de estos registros antes
de exponer un listado general. Considerar conversaciones vacías por
interrupciones anteriores al reclamo. Preservar UUID, trazabilidad económica
y recuperación de pendientes al diseñar la purga.

## TD-099 — Selección y consentimiento en charla natural

Cada turno recibe todas las versiones aprobadas para la sesión. Evaluar
selección mínima según el contexto, revocación, cambios concurrentes,
historial sensible y políticas por usuario antes de ampliar el alcance.
La CLI tiene un límite por turnos y requiere un operador de confianza.
El lanzador externo de prueba depende de una política temporal compartida.
Diseñar permisos de sesión con alcance atómico antes de uso concurrente.

## TD-100 — Evaluación de memoria aprendida y avisos

Diseñar evidencia por turno, tratamiento de datos sensibles y de terceros,
correcciones, vencimientos y olvido antes de promover sugerencias. Evaluar
inferencias falsas y preferencias contradictorias. Un aviso proactivo debe
tener suscripción independiente, fuente verificable y control de duplicados.
Ver ADR-0025.

## TD-101 — Calidad de la extracción y retención del origen

La revisión exige alta explícita. Una clave nueva podría duplicar un
concepto existente. Los filtros de riesgo y retractación pueden excluir
declaraciones válidas o dejar pasar comentarios pasajeros. No hay revisión
de historial antiguo ni promoción automática. Medir errores con frases
inéditas y diseñar equivalencias, edición trazable y retención conjunta
de memory_origins, mensajes y turnos técnicos antes de ampliar el alcance.

## TD-102 — Selección semántica por turno

Medir omisiones y selecciones irrelevantes, exposición de nombres de claves,
latencia y consumo. El historial puede contener datos mencionados antes.
Evaluar cómo tratar referencias indirectas sin reenviar historial al selector.
Separar el acceso a datos actuales de la recuperación de preferencias. Una
respuesta personalizada no verifica fechas deportivas ni habilita avisos.

## TD-103 — Datos históricos y acceso por ámbito

Resolver claves homónimas y registros sin dueño. Cerrar con pruebas de
aislamiento del ADR-0028, migración en copia y verificación de recuperación.

## TD-104 — HTC en reposo

Medir detecciones omitidas, activaciones por TV, latencia, temperatura,
desconexiones y retorno al reposo. Registrar modelo y versión del sistema.
No depender de root para el protocolo de confianza.

## TD-105 — Privacidad y capacidad local

Probar denegación de destinos no permitidos antes de cualquier envío de
datos, incluidas claves. Medir degradación sin Internet en la PC disponible.
Sustituir permisos compartidos de los lanzadores de ensayo antes del uso
concurrente en el hogar.

## TD-106 — Dispositivos y efectos externos

Verificar cada capacidad real por equipo y agente. Ensayar órdenes
duplicadas, estado incierto, revocación y pérdida de conexión. Inventariar
por separado cada decodificador Flow.

## TD-107 — Actualidad de fuentes y avisos

Comprobar fecha, fuente, zona horaria, noticias repetidas, cancelación y
reinicio. Diferenciar un fallo de consulta de un resultado sin novedades.

## TD-108 — Biometría y eventos ambientales

Validar alta voluntaria, detección incierta, invitados, retiro de datos y
silencio local. Registrar métricas sin conservar audio o imágenes de rutina.

## TD-109 — Propagación y revocación de acceso

La política de 05.1 se prueba fuera de las rutas activas. Faltan un lector
persistente consistente, credenciales verificables, versiones transaccionales
y auditoría de decisiones sin contenido privado. Los bloques 05.2 a 05.5
deben integrar y probar denegaciones por UUID, listado y cambio de sesión
en los repositorios y antes de toda inferencia. Ver ADR-0029 y TD-103.

### Avance 05.2 · TD-103 y TD-109

Resueltas las claves homónimas en el repositorio de memoria y ensayada
la recuperación en SQLite sintético. Falta ensayar sobre una copia local,
asignar el histórico con revisión explícita e idempotente y vincular
autorización, historial y procedencia. El adaptador de aprendizaje de la
04 continúa escribiendo solo en el histórico. Ver ADR-0030.

### Avance 05.3a · TD-109

Perfil privado y selector con revalidación en pruebas. Pendientes el control
en el límite de despacho del motor, la propiedad de conversaciones y orígenes,
la recuperación por actor y la implementación persistente de IdentitySource.
El recorrido del operador sigue limitado al histórico. Ver ADR-0031.

### Avance 05.3b · TD-109

Historial normal y técnico, procedencia de aprendizaje y recuperación
filtrados por pertenencia. Ver ADR-0032. La sesión real, la auditoría y
el descarte automático de objetos de sesión al rotar la identidad siguen
pendientes. Revalidar también cerca del envío de cada intento al proveedor.
El control actual es previo al generador y posterior a la conciliación.
No reutilizar el servidor anterior sobre una base con historiales privados.

### Avance 05.4 · TD-109

Terminales y sesiones persistentes con rotación, vencimiento y revocación.
El perfil caduca al terminar cada petición. La auditoría cubre denegaciones
de la entrada privada local. Pendientes retención de eventos, custodia de
credenciales en destino, protección de transporte, límites de intentos y
revalidación de cada intento interno de proveedor. Antes de ofrecer revisión
en varias peticiones hay que vincular y descartar las propuestas por sesión
sin prolongar la autoridad del perfil. Ver ADR-0033.

### Avance 06.3 · TD-104 y TD-109

Invitado temporal, sin persistir secretos en el teléfono. El contador
refleja pongs recibidos y puede diferir de la PC si se perdió una respuesta.
Pendientes validación física por WiFi, persistencia de identidad protegida,
rotación explícita, resistencia a saturación antes de TLS, diagnóstico
de desconexión, audio y reposo. No asumir que un dispositivo rooteado
es confiable para perfiles privados. Ver ADR 0037.

### Avance 06.4 · TD-104

La prueba física 0009 confirmó recuperación WiFi y continuidad con pantalla
apagada durante un intervalo breve. Pendientes reposo prolongado y audio en
el HTC. El WAV del ADR 0038 prueba una reproducción en curso. La activación
desde reposo, el comportamiento sin USB y la persistencia después de reiniciar
requieren evidencia separada. No mantener despierto el equipo para simularla.

### Cierre funcional 06 · TD-104 y TD-109

[Hito 0010](milestones/0010-terminal-validation.md). Validados audio local
en curso, rechazo tras revocación con servidor activo y nueva alta en el
HTC. La continuidad observada con pantalla apagada y USB conectado cubre
diez minutos según el operador. En 07 medir reposo profundo, batería, temperatura
y recuperación sin USB. Quedan abiertas la identidad persistente, la
custodia tras reinicio y la resistencia a saturación antes de TLS.

### 07.2a · TD-104

La energía relativa distingue cambios del ambiente. Puede incluir TV
y música o perder voz débil. Revisar esos casos en el HTC y evaluar el
motor de activación por separado. No usar el contador para identificar
al hablante ni para habilitar envíos. Ver ADR 0040.
