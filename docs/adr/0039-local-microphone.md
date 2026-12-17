# ADR 0039 · Medición local de micrófono

07.1 · Terminal 05 · Rama propuesta `feat/voice` desde main tras integrar 06.

El operador inicia cada prueba desde la app visible. Solo la variante
release declara RECORD_AUDIO junto con INTERNET. El laboratorio sigue
sin permisos. La firma local verifica ambas entradas. Si falta permiso,
el primer toque muestra la solicitud de Android. Concederlo no inicia
la captura. Otro toque comienza una medición de hasta 20 segundos.

AudioRecord lee PCM mono de 16 bits a 16 kHz en un hilo separado. El
búfer de lectura admite 1600 muestras. Se calcula la amplitud eficaz
relativa al máximo digital y se muestra un mínimo de −90 dBFS. Los
extremos corresponden a lecturas del intervalo. Cero dBFS representa
el máximo digital. El valor no identifica voces ni mide presión sonora
calibrada. No hay clasificador de voz ni umbral de activación.

Los fragmentos de audio se sobrescriben tras procesarlos. Solo se
muestran cifras locales. No escribir muestras en disco, registros o red.
El reproductor local se detiene al iniciar. La medición termina por tiempo,
cancelación, pausa de la actividad o error y libera el dispositivo.
La prueba no requiere servidor. La pantalla apagada y la detección de la
palabra de activación pertenecen a la siguiente validación.

## Ensayo con scrcpy

1. Verificar TERMINAL / 05 en el HTC. Desplazarse hacia abajo. Tocar
   Probar micrófono y denegar el permiso una vez. Comprobar el aviso sin
   captura. Si Android dejó de preguntar, habilitarlo en Ajustes de la app.
2. Conceder permiso. Comprobar que el medidor sigue detenido hasta otro toque.
3. Iniciar y guardar silencio cinco segundos. Hablar a distancia habitual,
   volver a guardar silencio y esperar el fin automático. Anotar los
   niveles durante cada tramo y los extremos. Los valores menos negativos
   indican una señal mayor. Repetir si hubo ruido ajeno a la prueba.
4. Iniciar y detener manualmente. Repetir, salir con Inicio y volver.
   Verificar que no se reinicia solo y que otra medición funciona.
5. Confirmar reproducción local después de detener. Registrar problemas
   con permisos o entrada ausente sin compartir audio.
