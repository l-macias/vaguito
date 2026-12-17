# ADR-0026 — Aprendizaje revisado con evidencia de origen

Propuesta en feat/intelligent-memory. Primer incremento de ADR-0025.

## Alcance

La consola natural permite habilitar una revisión voluntaria durante la
sesión. Se conservan en memoria del proceso frases candidatas de turnos
completados desde el último corte. No se importa historial antiguo.
Los filtros en español reducen preguntas, citas, terceros, negaciones,
secretos y expresiones temporales. Son heurísticas y pueden equivocarse.
Algunas retractaciones vacían todo el lote pendiente por precaución.
La conversación ordinaria sigue funcionando sin esta función.

## Extracción y revisión

El operador revisa las frases y decide si acepta una inferencia adicional.
Se numeran las frases sin incorporar perfil, respuestas del asistente ni
UUID en el cuerpo. Se reutiliza submit_isolated, el enrutamiento y el ledger.
La entrada y la respuesta técnica sí quedan registradas en SQLite, incluso
si se rechazan las propuestas. El proceso consume el lote antes de despachar.
Un error, una respuesta inválida o un timeout no provocan reenvío.

El protocolo de texto admite NINGUNA o hasta tres líneas de número, clave
y valor separados por barras verticales. La clave es abierta dentro del
contrato de ADR-0022. La validación exige un valor literal de la frase
referenciada y descarta el lote ante claves repetidas o formato inválido.
La coincidencia textual no garantiza veracidad ni buena categorización.
Se exige confirmación local individual. La sesión no amplía automáticamente
el conjunto de datos que comparte con el proveedor.

## Persistencia

La revisión 81d4b76c02fa añade memory_origins. Cada alta aprobada escribe
el recuerdo y su origen en una transacción. Un conflicto de clave no
sobrescribe información. El origen vincula la versión aprobada, el turno
del usuario, el turno de extracción y la hora de aprobación. Los turnos
deben estar completados. Se verifica la frase original y el identificador
de conversación técnica aislada. No se copian valores en la tabla de origen.

La versión identifica una decisión histórica. No se crea una referencia
a la fila mutable de memory_entries. Al editar o eliminar el recuerdo,
la auditoría queda asociada a la versión vieja y no se hereda ni se usa
para recuperar datos. El historial local conserva contenido. Una futura
purga debe contemplar las referencias a los turnos. El downgrade quita la
auditoría sin borrar las entradas. No usarlo como mecanismo de olvido.

## Decisiones pendientes

Evaluar precisión con lenguaje espontáneo, equivalencias entre claves,
correcciones, retención y selección pertinente antes de automatizar altas.
Una inferencia, una preferencia y un permiso de acción son cosas distintas.
No se programan notificaciones ni se ejecutan acciones en este incremento.
