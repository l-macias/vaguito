# ADR-0033 — Terminales y sesiones locales revocables

Etapa 05.4 · 17 de diciembre de 2026. Continúa [ADR-0032](0032-private-conversations.md).

## Frontera de confianza

El operador del servidor registra la terminal en un hogar existente, fija
el canal y elige manualmente una pertenencia activa del mismo hogar. Puede
elegir invitado. Solo el operador usa enroll, rotate, revoke_session y
revoke_terminal. Nunca publicar esos métodos como operaciones del teléfono.
La sesión dura 15 minutos por defecto, con un máximo inicial de una hora
y vencimiento absoluto UTC. No se renueva al hablar. Una terminal admite
una única sesión vigente, incluso con rotaciones concurrentes.

LocalRequest contiene dos credenciales y un UUID de petición. El servidor
obtiene la persona desde SQLite. Cada credencial tiene un identificador y
32 bytes aleatorios independientes. Solo se guarda el SHA-256 del secreto.
El servidor compara los verificadores con compare_digest. Las credenciales
se entregan en memoria al emitirlas. Nunca pasarlas por argumentos, mensajes,
registros, archivos del proyecto ni variables de configuración compartidas.

## Recorrido

1. LocalSessions.private_request verifica ambas credenciales, el vínculo,
   la pertenencia, el canal, la revocación y el intervalo de vigencia.
   Invitados y canales compartidos quedan fuera del recorrido privado.
2. La admisión consume el par sesión y UUID en una transacción SQLite
   antes del trabajo. Si falla el proceso o se desconoce la respuesta,
   inspeccionar el turno. No repetir el mensaje con un identificador nuevo.
3. La fuente persistente vuelve a consultar la identidad en cada control
   del perfil. Se invalida al salir del contexto. El resultado se entrega
   una vez cerrado ese contexto. No conservar el perfil ni lanzar trabajos
   separados con él. La revocación no deshace un efecto ya confirmado.
4. LocalChat.send conecta una petición con un turno gobernado y comprueba
   la salida. El texto se guarda en el historial correspondiente. No adjunta
   automáticamente recuerdos ni habilita aprendizaje o acciones.
5. Las denegaciones AccessDenied que salen del contexto se auditan después
   de revertir la operación fallida. Se guarda un UUID del evento, el resumen
   del par sesión y petición, la fase y la hora. No se almacenan frases,
   secretos, identificadores de integrantes ni UUID de sesión en la auditoría.
   El error público es uniforme. Las operaciones administrativas son locales
   y quedan fuera de esta auditoría de solicitudes privadas.

## Migración y límites

La revisión d71f39c284ae agrega cuatro tablas vacías sobre c78f104a9de2.
No asigna historiales ni crea terminales. La reversión se bloquea con datos
de autenticación o auditoría. Los comprobantes de solicitudes se depuran
al admitir una nueva petición después del vencimiento. Las sesiones
revocadas y denegaciones conservan su registro hasta definir retención.

Es una interfaz interna en el proceso del servidor. Una copia de ambas
credenciales permitiría emitir nuevas solicitudes hasta revocación o
vencimiento. La deduplicación por UUID no protege el transporte. En 06
definir emparejamiento, autenticación de servidor, cifrado, custodia en el
dispositivo y límites de intentos antes de habilitar la red. No hay
reconocimiento de voz ni autenticación automática del hablante.

Referencias de diseño de OWASP sobre
[sesiones](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
y [registros](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html).
