#!/bin/sh
# Builds android/build/edda.apk with the Android SDK's own tools (no Gradle). Install: adb install -r android/build/edda.apk
# Signed with your debug key unless EDDA_KEYSTORE (and EDDA_KEYSTORE_PASS) say otherwise.
set -e
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$HOME/Android/Sdk}"
BT="$SDK/build-tools/$(ls "$SDK/build-tools" | sort -V | tail -1)"
JAR="$SDK/platforms/android-36/android.jar"
KEY="${EDDA_KEYSTORE:-$HOME/.android/debug.keystore}"
rm -rf build && mkdir -p build/classes build/gen
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -I "$JAR" --manifest AndroidManifest.xml --min-sdk-version 30 --target-sdk-version 36 \
  --version-code 1 --version-name 1.0 --java build/gen -o build/base.apk build/res.zip
javac -nowarn --release 17 -classpath "$JAR" -d build/classes $(find src build/gen -name '*.java')
"$BT/d8" --min-api 30 --lib "$JAR" --output build $(find build/classes -name '*.class')
(cd build && zip -q base.apk classes.dex)
"$BT/zipalign" -f 4 build/base.apk build/aligned.apk
"$BT/apksigner" sign --ks "$KEY" --ks-pass "pass:${EDDA_KEYSTORE_PASS:-android}" --out build/edda.apk build/aligned.apk
echo "android/build/edda.apk"
