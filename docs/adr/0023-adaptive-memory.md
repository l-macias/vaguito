# ADR-0023 — Selección asistida de memoria en una consola local

Estado propuesto para revisión en feat/adaptive-memory.

## Decisión

Una consola interactiva interpreta la línea actual del operador mediante
reglas en español. Las declaraciones reconocidas producen propuestas en
memoria del proceso. Cada propuesta muestra el dato y, si existe, el valor
anterior. Solo una confirmación afirmativa aplica esa operación al servicio
de memoria de ADR-0022. Se descartan propuestas rechazadas. No se interpreta
el texto de la respuesta de un modelo como orden ni como confirmación.

La selección se limita a siete claves conocidas, consultadas mediante una
sola lectura por clave de interés en conjunto (SQL IN). Las coincidencias
directas preceden a las asociaciones y se desempata según el orden de los
temas en el módulo de español. Otras claves siguen disponibles por CLI
explícita. No hay exploración de valores del resto del almacén.

Se mide el prefijo serializado real con el mensaje actual en bytes UTF-8.
La consola inicia conversaciones sin instrucción de sistema. Si faltara espacio
para un recuerdo, se indica y se impide el envío parcial. El motor de turnos
sigue construyendo el historial acotado y el router mantiene la estimación
por modelo y las comprobaciones económicas del request completo.

## Concurrencia y privacidad

Cada propuesta se confirma por separado, sin transacción abierta durante la
espera. Una escritura confirmada no se revierte si otra propuesta se rechaza.
La revisión se vincula al UUID de la versión observada. Un cambio concurrente
invalida la modificación o el olvido pendiente. Si se pide olvidar un valor
concreto, debe coincidir con el actual sin distinguir mayúsculas.

El modo local no crea turnos. El modo con proveedor requiere habilitación
operativa, configuración de solo modelos gratuitos, revisión de los valores
y confirmación de cada envío. Al ejecutar se vuelven a resolver los UUID
aceptados. Un cambio previo a esa lectura impide el turno. Después rige la
instantánea de ADR-0022. Los mensajes anteriores pueden incluir respuestas
que repitan datos. La consola separa el historial al confirmar una modificación
local. Para cambios desde otros procesos se debe usar /nuevo.

Se reutiliza la tabla existente. Sin cambios de esquema, credenciales,
permisos, rutas, cuotas ni dependencias. La consola es para un operador de
confianza con acceso local a su base. Las reglas lingüísticas son acotadas y
los filtros de secretos no son exhaustivos. No hay clasificación semántica
general, ejecución de acciones ni aislamiento entre usuarios.
