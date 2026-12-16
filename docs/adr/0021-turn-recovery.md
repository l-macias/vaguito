# ADR-0021 — Cierre administrativo de turnos locales

Estado propuesto para validación en destino.

## Exclusión del ejecutor

Ni la antigüedad ni la ausencia de reserva demuestran abandono. Un proceso
pausado antes del gateway todavía puede despachar. Una concesión que
vence por reloj también permitiría ese caso.

ConversationService mantiene un bloqueo de archivo desde antes de leer
la conversación hasta que termina submit, incluso durante la persistencia.
No mantiene una transacción SQL durante la inferencia. El sistema operativo
libera el bloqueo al cerrar el descriptor o finalizar el proceso. Windows
usa msvcrt.locking y Unix usa flock. La cancelación no garantiza que el
proveedor se haya detenido. Se conserva la obligación de conciliar el consumo.

Se usan 256 archivos posibles por base según el byte bajo del UUID.
Una colisión puede rechazar trabajo independiente de forma conservadora.
Solo se admite SQLite en archivo local, ruta estable, sin alias físicos,
sin URI, con permisos para crear archivos adyacentes. Todos los procesos
deben usar esta versión. No borrar ni reemplazar archivos de bloqueo en uso.
Un error de bloqueo impide operar. Ningún ejecutor anterior ni cliente
externo al servicio puede considerarse protegido por esta exclusión.

## Decisión y persistencia

La recuperación inicia BEGIN IMMEDIATE antes de leer el turno y su reserva.
La exclusión de escritores serializa recuperaciones y altas. Se prueba el
bloqueo del ejecutor sin esperar, evitando un interbloqueo con el escritor.
La recuperación económica también comprueba la exclusión dentro de su
transacción de escritura antes de modificar una reserva pendiente.
Un turno existente nunca vuelve a iniciar inferencia con el mismo UUID.

La operación exige confirmación offline, evidencia esperada y antigüedad
desde la última actividad relevante. Solo acepta ausencia comprobada en
esa lectura, cancelación o finalización consistente con inferencia de texto.
Reservas abiertas requieren el procedimiento económico de ADR-0012.
El proveedor puede haber consumido recursos aunque no se conozca la cifra.

El cierre comprueba el último mensaje, descarta una respuesta ya vinculada
y cambia pending a failed con comparación condicional. Guarda en la misma
transacción el UUID, la clasificación observada y la hora UTC. La clave
primaria admite una sola resolución. Una repetición terminal devuelve el
estado sin escribir. No se alteran mensajes, revisión del historial, cuotas
ni ledger. La lectura de estado distingue la evidencia actual de la decisión
registrada. Un rechazo normal del servicio carece de resolución administrativa.
