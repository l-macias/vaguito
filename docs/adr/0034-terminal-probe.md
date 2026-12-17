# ADR-0034 — Primer intercambio de la terminal

Etapa 06.1. El primer evento comprueba comunicación sin acceder a datos
personales, disparar una acción ni reservar cuota de IA.

## Contrato v1

El emisor genera un UUID distinto para cada prueba. El identificador
de la solicitud autenticada debe coincidir con el del mensaje. El cuerpo
JSON UTF-8 admite hasta 256 bytes y exactamente tres campos, sin duplicados.
La versión es el entero 1. El UUID usa guiones y minúsculas, con valor no nulo.

Solicitud de ejemplo

```json
{"v":1,"type":"ping","id":"1fcad437-c5f3-4581-a623-0f74519b235a"}
```

Respuesta esperada

```json
{"v":1,"type":"pong","id":"1fcad437-c5f3-4581-a623-0f74519b235a"}
```

El receptor rechaza tipos o campos desconocidos y respuestas que no correspondan
a la solicitud pendiente. Solo se devuelve la respuesta después de la admisión.
La validación del formato precede a la autenticación. Un cuerpo inválido no
consume un identificador de solicitud.

## Alcance

La terminal debe estar registrada y tener una sesión vigente de invitado.
Se admite canal privado o compartido. La operación solo confirma el evento.
Reutiliza la comprobación de credenciales, revocación, vencimiento, rechazo
de repeticiones y auditoría de 05.4. La ruta privada sigue excluyendo invitados.
La prueba usa una sesión independiente de las sesiones personales. Rotar la
sesión de una terminal cierra la anterior, por lo que no se debe hacer como
efecto implícito de un diagnóstico.

La implementación funciona dentro del proceso. LocalRequest se construye
internamente. No serializar ese objeto, secretos ni perfiles en el cuerpo
de diagnóstico. No se ofrece todavía un endpoint. El transporte de 06.2
deberá autenticar el servidor, proteger el intercambio y definir el alta y
la renovación antes de habilitar la LAN. Un pong aislado no prueba identidad.

## Verificación

Los vectores se prueban en test_terminal_probe.py. SQLite temporal verifica
ambos canales, credenciales inválidas, sesión personal, invitado, caducidad,
revocación y repetición simultánea en test_terminal_probe_integration.py.
Se comprueba que no se crean conversaciones ni reservas.
