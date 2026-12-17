# ADR 0040 · Actividad sonora local

Etapa 07.2a · Terminal 06 · Prueba de viabilidad previa a la palabra de activación.

La medición reutiliza los permisos, los 20 segundos en primer plano y el
cierre de [ADR 0039](0039-local-microphone.md). Mantiene el nivel actual
y los extremos. Cada ejecución comienza sin información previa. Las lecturas
parciales se acumulan hasta 800 muestras PCM mono a 16 kHz (50 ms).
Se sobrescribe el bloque al calcular su nivel y al salir. El historial
solo contiene niveles enteros en memoria. No se transmite ni guarda audio.

Los primeros tres segundos estiman el fondo. Cada 250 ms se recalcula
el percentil 25 de los últimos ocho segundos disponibles. El margen para
entrar es la diferencia entre la mediana y ese percentil, más 5 dB, acotado
entre 7 y 14 dB. Tres bloques consecutivos sobre el umbral o iguales a él
inician un evento. Diez por debajo del fondo más la mitad entera del
margen lo terminan. El contador registra inicios. Son parámetros de ensayo,
sin calibración específica por habitación. Un sonido prolongado puede
incorporarse al fondo. La TV puede producir eventos.

Este indicador no reconoce palabras ni hablantes. No concede acceso, activa
órdenes ni filtra el audio para un futuro motor de activación. El motor
deberá poder evaluar también comienzos de palabra de baja intensidad.

## Ensayo físico

1. En Terminal 06 tocar Detectar sonidos. Guardar silencio hasta ver Ambiente.
2. Decir una frase corta, esperar dos segundos y decir otra diferente.
   Esperar el resumen. Comparar el contador con los dos inicios esperados.
3. Si hay eventos extra, observar si ocurren antes de hablar o durante las
   pausas. Anotar si había televisión, música u otras personas. No tomar
   los eventos como prueba de reconocimiento de voz.
4. Detener manualmente y reiniciar. Comprobar la nueva calibración y el
   contador vacío. Al salir de la pantalla debe detenerse la captura.
