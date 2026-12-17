# ADR-0035 — Primera compilación Android

Etapa 06.2a. La terminal de referencia es un HTC M8 con Android 6.0.1,
API 23 y ABI armeabi-v7a. El inventario por USB detectó ADB 1.0.41 y
javac 26 en Windows. No encontró plataformas Android ni Build Tools en las
rutas habituales. WiFi activado no demuestra conectividad con el servidor.

## Decisión

Compilar un APK de laboratorio con GitHub Actions. Usar Java, vistas de
Android y recursos XML sin bibliotecas nativas ni dependencias de interfaz.
Esto permite comprobar el arranque en el teléfono antes de elegir otras
bibliotecas. Kotlin sigue siendo una opción para futuras necesidades.

El proyecto reside en apps/android. El flujo Android Lab usa JDK 17, Gradle
8.13 con SHA-256 fijado, Android Gradle Plugin 8.13.2, plataforma 35 y
Build Tools 35.0.0. El nivel mínimo es 23. La compilación se ejecuta al
subir cambios Android a feat/android-terminal, en el PR y en main.
El flujo del servidor permanece independiente.

## Evidencia y límites

ProbeCheck verifica el ejemplo de ADR-0034, correlación y rechazo de
respuestas repetidas. La respuesta aceptada por el cliente en este bloque
es la serialización compacta exacta que emite el servidor. El botón usa
un ejemplo local. No demuestra transporte, emparejamiento ni autenticación.

El flujo ejecuta lint, comprueba el nivel mínimo, el paquete de laboratorio,
la firma para API 23 y la ausencia de permisos solicitados. Publica
vaguito-lab.apk y SHA256SUMS dentro del artefacto vaguito-android-lab.
Solo descargar el artefacto del commit propio verificado. No versionar APK
ni claves. Esta firma debug es temporal y puede variar entre ejecuciones.
No desinstalar automáticamente ante un conflicto de firma. Definir una
firma persistente antes de guardar credenciales de una terminal vinculada.

## Prueba por USB en Git Bash

Con un solo teléfono conectado y depuración USB autorizada, después de
descargar el ZIP generado por Android Lab en el equipo de desarrollo.

```bash
(
  set -e
  carpeta=$(mktemp -d)
  unzip /d/Descargas/vaguito-android-lab.zip -d "$carpeta"
  cd "$carpeta"
  sha256sum -c SHA256SUMS
  /c/scrcpy/adb.exe -d install vaguito-lab.apk
)
```

Abrir Vaguito Lab desde el lanzador, pulsar el botón y registrar el resultado.
Sin permisos de red, micrófono o cámara. Sin modificaciones de la base SQLite.
Conservar el equipo fuera de la red del servidor hasta validar 06.2b.

## Referencias

- [Compatibilidad del complemento de Android](https://developer.android.com/build/releases/agp-8-13-0-release-notes)
- [Sumas oficiales de Gradle](https://gradle.org/release-checksums/)
- [Imagen del ejecutor de CI](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md)
