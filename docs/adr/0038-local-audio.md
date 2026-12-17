# ADR 0038 · Prueba de salida de audio en la terminal

17 de diciembre de 2026 · Etapa 06.4

La variante release 04 incluye un WAV PCM mono de 16 bits a 22050 Hz.
El botón local inicia una única reproducción con MediaPlayer. Dos notas
al principio y tres a partir del segundo 10 permiten comparar el sonido
con pantalla encendida y apagada. El silencio intermedio pertenece al
mismo archivo. Detener, terminar, fallar o destruir la actividad libera
el reproductor. Se respeta el volumen multimedia del usuario. El botón
está disponible sin emparejar. Lab conserva su comportamiento.

No se incorporan permisos, micrófono, voz, descargas ni órdenes remotas.
Esta prueba mide continuidad de audio ya iniciado. No demuestra que se
pueda iniciar una reproducción estando suspendido ni que la red siga
disponible en reposo profundo.

## Ensayo desde Git Bash

1. Terminar la sesión anterior con Ctrl+C. Compilar por Android Lab,
   descargar el ZIP del commit correcto y seguir la instalación de
   [la guía del HTC](../wifi-htc.md). Verificar TERMINAL / 04.
2. Con volumen multimedia moderado, tocar «Probar audio» por scrcpy.
   Comprobar dos notas y luego tres. Verificar también que «Detener audio»
   interrumpe la prueba y permite volver a iniciarla.
3. Para la segunda pasada preparar el siguiente comando. Ejecutarlo tras
   las dos primeras notas y escuchar el HTC, con USB conectado.

```bash
C:/scrcpy/adb.exe -d shell input keyevent 223
sleep 14
C:/scrcpy/adb.exe -d shell input keyevent 224
C:/scrcpy/adb.exe -d shell input keyevent 82
```

4. Registrar si se oyen las tres notas antes de volver a encenderse.
   El mensaje de finalización por sí solo no confirma sonido audible.
