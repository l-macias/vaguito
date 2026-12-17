# 0010 · Audio, revocación y recuperación en HTC M8

17 de diciembre de 2026 · Android 6.0.1, API 23 · Terminal 04

Completa la evidencia de [WiFi y reconexión](0009-htc-wifi.md). El operador
controló el HTC mediante scrcpy por USB. El intercambio de la app usó WiFi.

| Ensayo físico | Resultado observado |
|---|---|
| [Audio local](../adr/0038-local-audio.md) | Se oyeron dos notas y luego tres. Al apagar la pantalla entre los grupos se oyó el final. |
| Pantalla apagada con USB | La PC siguió recibiendo pings durante diez minutos según el operador. No se obtuvo una lectura de Doze. |
| Cierre del servidor | El HTC pasó al estado de reintento. |
| Revocación con servidor activo | Tras dos pings aceptados, el servidor revocó la primera terminal y rechazó una solicitud nueva de esa identidad. |
| Recuperación | Con la misma huella TLS y un segundo código de un uso, la nueva terminal obtuvo dos pings autenticados. |

## Cómo reproducir la revocación

El lanzador externo vaguito_revocacion.py usa la base temporal y las
sesiones de invitado de [ADR 0037](../adr/0037-wifi-guest-probe.md).
Con el servidor habitual detenido, ejecutar desde la raíz del repositorio
en Git Bash, sustituyendo las direcciones por las actuales del ensayo.

```bash
uv run --locked python -X utf8 /d/Descargas/vaguito_revocacion.py --pc "$IP_PC" --htc "$IP_HTC"
```

Vincular desde scrcpy siguiendo la [guía](../wifi-htc.md). Esperar el rechazo
explícito tras el segundo ping. Conservar el primer campo, ingresar el código
nuevo y volver a vincular. Comprobar los dos pings de la segunda alta y el
cierre automático. No incluir códigos de un uso en registros compartidos.

## Alcance

La recuperación exige un alta nueva. La prueba de corte WiFi conservó
la sesión existente. El rechazo de una terminal sin vincular se verificó
en las pruebas de integración. No se midieron reposo profundo, autonomía
sin USB ni recuperación tras reinicio. El ensayo tampoco establece si se
puede iniciar audio desde reposo. No se habilitaron micrófono ni cámara.
