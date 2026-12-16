# ADR-0022 — Memoria explícita por versión

Estado propuesto para revisión en la etapa 03.

## Alcance

Un operador administra datos breves en una instalación SQLite local.
El historial pertenece a cada conversación. Un recuerdo pertenece a la base
local y puede usarse en varias conversaciones. No hay extracción automática
ni conversión del historial al migrar. Ningún modelo tiene acceso de escritura.

## Decisión

El módulo memory separa la entidad, los casos de uso, el puerto de persistencia
y el repositorio SQLAlchemy. Cada clave identifica un dato y cada versión se
identifica con un UUID nuevo. La corrección reemplaza el valor solo si la versión
sigue vigente y el reloj no retrocedió. El borrado exige esa misma condición
de versión. Si se vuelve a crear la clave, un UUID anterior sigue siendo inválido.
La lectura de una selección se resuelve en una consulta y respeta el orden pedido.

La CLI permite elegir de una a ocho versiones para un turno. Sin selección
el servicio no consulta la tabla. Si una versión falta o cambió, se rechaza
el conjunto antes del reclamo del turno. La instantánea queda fijada al leerla.
Una corrección o un borrado posterior no interrumpe ese turno. No se mantiene
una transacción de memoria durante la inferencia.

El motor adjunta los datos como JSON en el último mensaje de usuario enviado
al proveedor. Conserva intactos la instrucción de sistema y el registro original.
El prefijo cuenta en los límites UTF-8 del mensaje y del contexto. Se mantienen
pares históricos completos y se rechaza el exceso de contenido imprescindible
sin truncar. Si el turno ya fue reclamado, un error de construcción conserva
el mensaje y aplica la transición habitual a failed antes de la inferencia.
El router recibe la solicitud completa para estimación, permisos y cuotas.

## Privacidad y límites

Los datos se tratan como texto sin autoridad. El formato JSON y la indicación
al modelo no garantizan inmunidad frente a instrucciones hostiles. Solo deben
usarse datos personales apropiados para el destino. No hay ejecución de acciones.
La CLI evita valores en argumentos, metadatos de listado y errores. Las claves,
los UUID y los tiempos son visibles. La base no está cifrada por este módulo.
Una respuesta puede repetir un dato y entrar en el historial de turnos futuros.
Olvidar borra la fila actual. No purga el historial, respaldos, WAL, datos
enviados ni copias del proveedor. Ver TD-095 y TD-096.
