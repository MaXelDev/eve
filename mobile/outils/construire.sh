#!/bin/sh
# Construit l'APK signé : appli/app/build/outputs/apk/release/app-release.apk
set -eu
cd "$(dirname "$0")/../appli"
# JDK 21 : celui de JAVA_HOME, sinon un JDK installé dans ~/.local/share/jdk.
[ -x "${JAVA_HOME:-}/bin/java" ] || export JAVA_HOME="$(ls -d "$HOME"/.local/share/jdk/jdk-21* 2>/dev/null | tail -1)"
[ -f local.properties ] || echo "sdk.dir=${ANDROID_HOME:-$HOME/Android/Sdk}" > local.properties
EVE_SIGNATURE_MDP=$(secret-tool lookup service eve-mobile key signature) ./gradlew -q assembleRelease
ls -l app/build/outputs/apk/release/app-release.apk
