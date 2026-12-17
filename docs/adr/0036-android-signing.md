# ADR 0036 · Firma local de Vaguito Terminal

Aceptada · 17 de diciembre de 2026

El laboratorio conserva el identificador dev.vaguito.terminal.lab.
La terminal usa dev.vaguito.terminal y una clave estable bajo custodia del
operador. GitHub compila ambas variantes y ensaya la firma de una copia
con una clave descartable. Solo publica la variante release sin firmar
y el laboratorio de depuración como artefactos separados.

## Procedimiento

1. Descargar vaguito-android-unsigned del push de confianza que coincide
   con HEAD y extraerlo en una carpeta nueva fuera del repositorio.
   Contrastar el SHA-256 con el registro de Prepare unsigned terminal.
   El hash incluido en el ZIP por sí solo detecta errores de transferencia.
2. Instalar Build Tools 35.0.0 mediante sdkmanager en ~/.vaguito/sdk
   o indicar VAGUITO_ANDROID_SDK. VAGUITO_JAVA permite elegir el ejecutable.
3. Mantener ~/.vaguito/signing/terminal.p12 (alias vaguito-terminal)
   fuera de Git y del teléfono. Conservar una copia cifrada y guardar
   la contraseña por separado. No distribuir credenciales a CI.
4. Desde la raíz ejecutar bash apps/android/tools/sign.sh "/ruta/extraida".
   Registrar la huella SHA-256 del certificado y cotejarla en cada actualización.
   Verificar v1 para API 23 y v2 antes de instalar vaguito-terminal.apk.

La firma permite mantener continuidad entre versiones de la app.
La identidad del servidor y la de cada terminal requieren mecanismos
independientes. En esta fase se rechazan permisos en el APK. Revisar
ese control al introducir el transporte autenticado.
