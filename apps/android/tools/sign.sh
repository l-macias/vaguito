#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
dir=${1:?Indicá el directorio del artefacto extraído con ruta absoluta}
sdk=${VAGUITO_ANDROID_SDK:-$HOME/.vaguito/sdk}
tools="$sdk/build-tools/35.0.0"
java=${VAGUITO_JAVA:-java}
key="$HOME/.vaguito/signing/terminal.p12"
apk="$dir/vaguito-terminal-unsigned.apk"
out="$dir/vaguito-terminal.apk"
fail() { echo "$1" >&2; exit 1; }
[[ -f "$key" && -f "$tools/lib/apksigner.jar" ]] || fail 'Falta la clave local o Build Tools 35.0.0.'
[[ ! -e "$out" ]] || fail 'Ya existe el APK de salida.'
head=$(git rev-parse --verify HEAD)
[[ $(cat "$dir/COMMIT") == "$head" ]] || fail 'El artefacto corresponde a otro commit.'
(cd "$dir" && grep -Ex '[a-f0-9]{64} [ *]vaguito-terminal-unsigned[.]apk' SHA256SUMS | sha256sum --check -) || fail 'Hash incorrecto.'
tmp=$(mktemp -d "$dir/.sign.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
"$tools/zipalign" -c 4 "$apk"
"$tools/aapt" dump badging "$apk" > "$tmp/info"
grep -F "package: name='dev.vaguito.terminal'" "$tmp/info"
grep -F "sdkVersion:'23'" "$tmp/info"
if grep -q '^application-debuggable' "$tmp/info"; then fail 'APK depurable.'; fi
"$tools/aapt" dump permissions "$apk" > "$tmp/permissions"
actual=$(grep 'uses-permission' "$tmp/permissions" | tr -d '\r' | sed 's/[[:space:]]*$//' | LC_ALL=C sort)
expected="uses-permission: name='android.permission.INTERNET'
uses-permission: name='android.permission.RECORD_AUDIO'"
[[ "$actual" == "$expected" ]] || fail 'Permisos inesperados.'
signer=("$java" -jar "$tools/lib/apksigner.jar")
if "${signer[@]}" verify "$apk" >/dev/null 2>&1; then fail 'El APK ya está firmado.'; fi
IFS= read -rs -p 'Contraseña local de terminal.p12: ' pass
echo
printf '%s\n' "$pass" | "${signer[@]}" sign --ks "$key" --ks-type PKCS12 \
  --ks-key-alias vaguito-terminal --ks-pass stdin --min-sdk-version 23 \
  --v1-signing-enabled true --v2-signing-enabled true --v4-signing-enabled false \
  --out "$tmp/signed.apk" "$apk"
unset pass
"${signer[@]}" verify --min-sdk-version 23 --verbose --print-certs "$tmp/signed.apk" | tee "$tmp/report"
grep -Eq '^Verified using v1 .*: true' "$tmp/report"
grep -Eq '^Verified using v2 .*: true' "$tmp/report"
mv "$tmp/signed.apk" "$out"
echo "Firma verificada. Archivo local $out"
