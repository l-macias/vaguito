# Ensayo 06.3 · HTC M8 y PC

Git Bash en la raíz del repo. Mantener scrcpy por USB para controlar
el HTC. No configurar adb reverse ni adb tcpip. El APK usa WiFi.
Verificar fecha y hora en ambos equipos. Usar una red privada de confianza.

## Instalar sobre Terminal 02

Descargar el artefacto vaguito-android-unsigned del push propio en HEAD.
Usar el nombre exacto del ZIP recién descargado. Verificar la suma contra
el paso Prepare unsigned terminal. Conservar el APK firmado anterior.

```bash
(
  set -e
  carpeta=$(mktemp -d /d/Descargas/vaguito-03-XXXXXXXX)
  echo "$carpeta"
  unzip -q /d/Descargas/vaguito-android-unsigned.zip -d "$carpeta"
  export VAGUITO_JAVA="/c/Program Files/Java/jdk-26/bin/java.exe"
  bash apps/android/tools/sign.sh "$carpeta"
  C:/scrcpy/adb.exe -d install -r "$(cygpath -w "$carpeta/vaguito-terminal.apk")"
  C:/scrcpy/adb.exe -d shell am start -n dev.vaguito.terminal/dev.vaguito.terminal.MainActivity
)
```

Verificar TERMINAL / 03. Si hay un conflicto de firma detenerse y
comprobar el certificado. No desinstalar para resolverlo.

## Vincular

```bash
ipconfig
C:/scrcpy/adb.exe -d shell ip -4 addr show wlan0
```

Elegir la IPv4 de la PC que alcanza el WiFi del HTC y la del HTC sin
el sufijo /24 u otro prefijo. Reemplazar las dos direcciones del ejemplo.

```bash
uv run --locked python -X utf8 -m vaguito.cli.terminal --pc 192.168.1.10 --htc 192.168.1.21
```

Las migraciones del ensayo se ejecutan en una base temporal. Si Windows
bloquea la conexión, revisar la regla de entrada TCP 38443 para esa
IP del HTC en red privada. No desactivar el firewall.

1. En scrcpy desplazarse hacia abajo y seleccionar «Dirección y huella de la PC».
2. En otra consola ejecutar solo la línea ADB que acaba de imprimir la PC.
   Si hay texto previo, vaciar el campo primero. El código va por separado.
3. Teclear los 12 dígitos del segundo campo desde scrcpy y pulsar
   «Vincular y probar». No enviar capturas que incluyan el código.
4. Comparar «PC verificada · pong» y «Ping autenticado» en la PC.
   Deben avanzar los contadores. Para probar reconexión apagar WiFi desde
   scrcpy unos 20 segundos y reactivarlo dentro de la misma sesión. Mantener
   USB conectado. Si cambia la IP, iniciar otro ensayo con las IP nuevas.
5. Terminar con Ctrl+C en el servidor y comprobar «Terminal temporal
   revocada». Pulsar Desconectar en el HTC. Tras cerrar el servidor la app
   puede indicar reintento porque una caída de red es indistinguible.

Registrar el resultado real y cualquier interrupción. Quedan fuera de este
ensayo el audio, la persistencia entre reinicios y la pantalla apagada.
