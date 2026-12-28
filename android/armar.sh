#!/bin/bash
# Arma Selecta-Android.apk con las herramientas de Android, sin Gradle.
# Uso: armar.sh <versión> <número>. La firma va afuera del repositorio: CLAVES=carpeta con firma.jks y firma.txt
set -e; cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$LOCALAPPDATA/Android/Sdk}"; SDK="${SDK//\\//}"; BT="$SDK/build-tools/${BT:-36.1.0}"; AJ="$SDK/platforms/${PLAT:-android-36.1}/android.jar"
T="$(mktemp -d)"; command -v cygpath >/dev/null && T="$(cygpath -m "$T")"
[ -f "$CLAVES/firma.jks" ] || { echo "Falta la firma en CLAVES"; exit 1; }
mkdir -p "$T/assets"; cp ../movil/* "$T/assets/"
"$BT/aapt2" compile --dir res -o "$T/r.zip"
"$BT/aapt2" link -o "$T/a.apk" -I "$AJ" -A "$T/assets" --manifest AndroidManifest.xml --min-sdk-version 29 --target-sdk-version 34 --version-name "$1" --version-code "$2" "$T/r.zip"
javac -encoding UTF-8 -source 17 -target 17 -Xlint:-options -cp "$AJ" -d "$T/c" src/libre/selecta/*.java
java -cp "$BT/lib/d8.jar" com.android.tools.r8.D8 --release --min-api 29 --lib "$AJ" --output "$T" "$T"/c/libre/selecta/*.class
python -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1],'a',8).write(sys.argv[2],'classes.dex')" "$T/a.apk" "$T/classes.dex"
"$BT/zipalign" -f 4 "$T/a.apk" "$T/b.apk"
java -jar "$BT/lib/apksigner.jar" sign --ks "$CLAVES/firma.jks" --ks-pass "file:$CLAVES/firma.txt" --out ../Selecta-Android.apk "$T/b.apk"
java -jar "$BT/lib/apksigner.jar" verify ../Selecta-Android.apk; rm -rf "$T" ../Selecta-Android.apk.idsig; echo "Lista: $1"
