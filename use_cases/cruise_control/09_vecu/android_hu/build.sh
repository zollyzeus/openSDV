#!/bin/bash
set -e
# Needs: Android SDK with build-tools;30.0.3 and platforms;android-23, a JDK 17 (d8) and a JDK 11 (javac).
# The tools do not quote paths, so run this from a copy whose path has no spaces (the repo path has one):
#   cp -r android_hu /tmp/hu_build && SDK=$HOME/android_sdk JAVA17=<jdk17>/bin bash /tmp/hu_build/build.sh
SDK=${SDK:-$HOME/android_sdk}
BT=$SDK/build-tools/30.0.3
PLATFORM=$SDK/platforms/android-23/android.jar
JAVA17=${JAVA17:?set JAVA17 to the bin dir of a JDK 17}
JAVAC=${JAVAC:-/usr/lib/jvm/java-1.11.0-openjdk-amd64/bin}
SRC=$(dirname "$(realpath "$0")")
mkdir -p $SRC/gen $SRC/bin $SRC/obj

echo "=== 1. aapt: package resources + generate R.java ==="
$BT/aapt package -f -m \
  -J $SRC/gen \
  -M $SRC/AndroidManifest.xml \
  -S $SRC/res \
  -I $PLATFORM \
  -F $SRC/bin/app_unaligned.apk

echo "=== 2. javac: compile ==="
$JAVAC/javac -source 1.8 -target 1.8 \
  -bootclasspath $PLATFORM \
  -classpath $PLATFORM \
  -d $SRC/obj \
  $SRC/gen/com/opensdv/climatehu/R.java \
  $SRC/src/com/opensdv/climatehu/MainActivity.java

echo "=== 3. d8: dex ==="
$JAVA17/java -cp $BT/lib/d8.jar com.android.tools.r8.D8 \
  --output $SRC/bin/ \
  --min-api 23 \
  $SRC/obj/com/opensdv/climatehu/*.class

echo "=== 4. aapt: add classes.dex ==="
cd $SRC/bin
$BT/aapt add app_unaligned.apk classes.dex

echo "=== 5. zipalign ==="
$BT/zipalign -f 4 app_unaligned.apk app_aligned.apk

echo "=== 6. generate debug keystore ==="
if [ ! -f $SRC/debug.keystore ]; then
  $JAVAC/keytool -genkeypair -v \
    -keystore $SRC/debug.keystore \
    -alias androiddebugkey \
    -keyalg RSA -keysize 2048 -validity 365 \
    -storepass android -keypass android \
    -dname "CN=openSDV ClimateHU, O=openSDV, C=DE" 2>&1 | tail -3
fi

echo "=== 7. apksigner: sign ==="
$BT/apksigner sign \
  --ks $SRC/debug.keystore \
  --ks-pass pass:android \
  --key-pass pass:android \
  --ks-key-alias androiddebugkey \
  --out $SRC/ClimateHU.apk \
  app_aligned.apk

echo ""
echo "=== BUILD DONE: $SRC/ClimateHU.apk ==="
ls -lh $SRC/ClimateHU.apk
