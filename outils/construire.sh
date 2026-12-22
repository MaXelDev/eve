#!/bin/sh
# Construit l'APK signé : appli/app/build/outputs/apk/release/app-release.apk
set -eu
cd "$(dirname "$0")/../appli"
. "$HOME/CodeProject/NEXUS/scripts/android-env.sh" 2>/dev/null || true
[ -f local.properties ] || echo "sdk.dir=${ANDROID_HOME:-$HOME/Android/Sdk}" > local.properties
EVE_SIGNATURE_MDP=$(secret-tool lookup service eve-mobile key signature) ./gradlew -q assembleRelease
ls -l app/build/outputs/apk/release/app-release.apk
