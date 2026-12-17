# ADR-0028 — Identidad, equipos y límites de acceso del hogar

Fecha 2026-12-17. Dirección acordada para la etapa 05. Contratos y esquema
pendientes de implementar y verificar.

## Problema

En la etapa 04, memory_entries identifica el recuerdo por una clave global.
La entrada nombre no puede representar dos personas a la vez. Las versiones
identifican datos concretos, pero un UUID no prueba autorización. El selector
automático también podría revelar claves de otra persona antes de leer valores.

## Decisión

Separar hogar, integrante, pertenencia, terminal y sesión. Una terminal
autenticada puede ser compartida. Su ubicación sugiere un destino, nunca la
identidad del hablante. La sesión resuelve un actor verificado o invitado,
un hogar, el canal de salida y permisos con vigencia limitada.

Una observación de voz o cámara no autoriza una operación sensible. Si cambia
el hablante o se pierde confianza, cortar el contexto privado antes de la
siguiente respuesta. Cambiar de identidad separa conversación, candidatos,
selección y permisos temporales. Una terminal colectiva no lee en voz alta
datos privados por el solo hecho de reconocer al dueño.

## Matriz mínima para pruebas

| Caso | Resultado esperado |
|---|---|
| A y B guardan nombre | Dos versiones independientes. Cada consulta propia devuelve solo la suya |
| B conoce el UUID de un recuerdo, origen o turno de A | Acceso denegado sin revelar contenido, claves ni existencia |
| Invitado consulta quién vive aquí | Sin acceso a perfiles, historial, aprendizaje ni muestras |
| Integrante consulta un dispositivo compartido | Solo operaciones y datos expresamente compartidos en su hogar |
| Misma clave en dos hogares | Ningún cruce por consulta, catálogo, paginación, modificación ni borrado |
| Terminal válida sin integrante autenticado | Invitado. Ninguna herencia de la sesión anterior |
| Terminal revocada después de seleccionar | Bloquear el siguiente uso antes del despacho |
| Cambio de persona durante la revisión | Descartar propuestas y exigir sesión nueva |
| Aviso privado en parlante compartido | Diferir o usar canal privado autorizado |
| Registro antiguo sin dueño | No aparece en catálogos personales ni compartidos |

Las denegaciones previas a inferencia deben dejar cero llamadas y cero
reservas nuevas. La auditoría registra decisión y correlación sin mensajes
privados ni credenciales. Una operación ya enviada se concilia, incluso si
el permiso se revoca después.

## Migración por diseñar en la 05

- Preservar claves originales, UUID, valores, fechas y enlaces de origen.
  La unicidad futura será por hogar, ámbito, propietario y clave, con
  invariantes explícitas para ámbitos que no tienen propietario individual.
- Separar los registros previos sin propietario identificado. No inferir
  dueños por el nombre almacenado, por el primer alta ni por el dispositivo.
- Ofrecer una asignación local revisable, explícita e idempotente. Considerar
  por separado recuerdos, historial, revisiones técnicas y auditoría.
- Ensayar con una copia y comparar recuentos, versiones y relaciones.
  Verificar restauración desde backup. Si ya existen claves homónimas,
  impedir que una reversión destructiva las reduzca a una clave global.

## Alternativas descartadas

Prefijar claves con nombres de personas no protege consultas por UUID ni
historial. Separar una base por terminal impediría compartir de manera
consistente preferencias desde dos habitaciones. Confiar en un modelo para
filtrar después de leer datos privados expondría información antes de decidir.

## Consecuencia

La etapa 05 empieza por contratos y pruebas de aislamiento. No incluye una
migración en esta entrega documental. La política de versiones de ADR-0022 y
los controles de ADR-0026 y ADR-0027 se conservan dentro del ámbito autorizado.
