#!/bin/sh
# Installe Ève sur le téléphone : appli (adb), autorisations, Shizuku, puis le pont dans Termux (ssh, hôte « tel »).
# Prérequis : débogage USB ou sans fil actif, Termux avec sshd, Claude Code connecté dans Termux (claude puis /login).
set -eu
cd "$(dirname "$0")/.."
P=fr.eve.mobile
apk=appli/app/build/outputs/apk/release/app-release.apk
[ -f "$apk" ] || outils/construire.sh
adb install -r "$apk" | tail -1
for p in android.permission.RECORD_AUDIO android.permission.READ_CONTACTS android.permission.CALL_PHONE \
         android.permission.SEND_SMS android.permission.POST_NOTIFICATIONS com.termux.permission.RUN_COMMAND; do
    adb shell pm grant $P $p
done
adb shell cmd notification allow_dnd $P  # silencieux et Ne pas déranger
# Termux doit pouvoir tourner en arrière-plan pour que le pont réponde.
adb shell cmd deviceidle whitelist +com.termux >/dev/null
# Shizuku (Wi-Fi, Bluetooth, mode avion, données) : à relancer après chaque redémarrage du téléphone.
if adb shell pm path moe.shizuku.privileged.api >/dev/null 2>&1; then
    adb shell cmd deviceidle whitelist +moe.shizuku.privileged.api >/dev/null
    dossier=$(adb shell pm path moe.shizuku.privileged.api | sed 's/package://; s/base.apk//' | tr -d '\r')
    adb shell "${dossier}lib/arm64/libshizuku.so" | tail -1 || echo "Shizuku ne démarre pas : Ève ouvrira les réglages à la place."
fi
pont/deployer.sh
echo "Ève est installée."
