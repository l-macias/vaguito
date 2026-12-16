# Hito 0002 — Primera conversación real con contexto entre procesos

El 16 de diciembre de 2026, sobre main en `93828b8` y SQLite en
`78d251e46bf0`, Vaguito completó dos turnos de texto con
`google-primary` y `models/gemini-3.5-flash-lite` mediante la ruta
`conversation`. El modelo identifica esta prueba y se obtuvo del perfil local.

## Resultado observado

El operador ejecutó dos procesos de la CLI sobre la misma conversación.
En el primer mensaje indicó un nombre y un color favorito. En el segundo
preguntó por ambos sin repetirlos. La segunda respuesta recuperó los dos
datos correctamente. Se verificaron cuatro mensajes persistidos.

| Turno | UUID de ejecución | Estado | Consumo |
| --- | --- | --- | --- |
| 1 | `32fc1a2f-0f6f-51e4-895b-458a0b26e5ed` | completed | finalized_known |
| 2 | `58a86002-7e95-5839-844d-dccf19272246` | completed | finalized_known |

El script de prueba y la CLI imprimieron el mismo UUID una vez cada uno.
La salida confirma dos turnos distintos. Se omiten los textos privados.

## Controles y alcance

La preparación verificó evidencia de texto vigente y política local
`free_confirmed`. El grupo `flash-lite-primary` tenía cuatro solicitudes
locales restantes al comenzar. Se mantuvieron los límites de 2 RPM,
5.000 TPM y 5 solicitudes por ventana móvil de 24 horas.

La autorización temporal de inferencia se limitó a cinco minutos.
El script confirmó la restauración de la política original de solo pruebas
técnicas. El indicador operativo de Gemini se activó en los procesos de envío.
La salida no detalla tokens ni latencia. Los valores exactos de consumo
se pueden consultar en el ledger local mediante los UUID anteriores.

Esta prueba valida la recuperación del contexto reciente de una misma
conversación al reiniciar la CLI. Queda pendiente evaluar la memoria
de largo plazo entre conversaciones independientes.
