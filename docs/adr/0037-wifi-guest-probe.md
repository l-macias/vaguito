# ADR 0037 · Primer enlace WiFi de invitado

17 de diciembre de 2026 · 06.2b y prueba inicial de 06.3

La consola del operador prepara un hogar aislado en una base SQLite temporal
con las migraciones reales. LocalSessions crea una terminal compartida y
una sesión de invitado de 900 segundos antes de escuchar. Una sola IPv4
privada local explícita, puerto TCP 38443 y una IPv4 de origen permitida.
El listener de diagnóstico está separado de FastAPI. No expone acciones,
datos, IA ni operaciones administrativas. Lab continúa sin permisos.
Release pide únicamente INTERNET. Esto actualiza el control de ADR 0036.

## Confianza y límites

El operador transfiere por ADB la IPv4 y huella SHA-256 completa de la hoja
TLS de este proceso. Es información pública. La clave TLS se genera por
ejecución, se carga desde PEM temporal cifrado y es independiente de la
firma del APK. Se comprueba la vigencia y huella exacta durante el handshake.
El reloj del teléfono debe estar en hora. El cliente usa TLS 1.2.
Sin aceptación automática de certificados desconocidos.

Código aleatorio de 12 dígitos mostrado en la PC, 180 segundos, cinco
intentos y un solo uso. No compartir la pantalla de la consola ni guardar
su salida. El código solo se presenta tras autenticar el servidor. Hasta
tres solicitudes simultáneas y 24 conexiones por minuto tras TLS, con
cuatro segundos para negociar y seis para la solicitud. Estos límites
no evitan saturación previa al handshake. Usar solo una LAN doméstica
de confianza y limitar el firewall al HTC. No publicar en Internet.

Una solicitud por conexión. VP1 seguido de 12 bytes ASCII canjea el código
por dos credenciales de 48 bytes cada una (UUID binario y secreto de 32
bytes, terminal primero). VG1 lleva ambas credenciales, UUID de solicitud,
longitud de dos bytes en orden de red y cuerpo de ADR 0034 de hasta 256
bytes. La respuesta comienza con longitud del mismo formato, cero ante
rechazo explícito. El cliente comprueba correlación. Cada 10 segundos
inicia una prueba nueva con UUID independiente. No repite el canje ni
prolonga la sesión. Si el canje se interrumpe, reiniciar el ensayo.

La identidad es temporal y las credenciales quedan en memoria. La app
descarta el vínculo al salir de la actividad por destrucción o desconectar.
Ctrl+C revoca en la PC. El cierre de la app por sí solo no revoca en la PC.
La siguiente ejecución crea otra identidad. No se presupone seguridad
física ni almacenamiento confiable en un HTC rooteado. No habilitar
datos privados. Ver [ensayo](../wifi-htc.md).
