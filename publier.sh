#!/bin/sh
# Prépare dans dist/ les fichiers d'une version : ./publier.sh (l'APK doit être construit avant, mobile/outils/construire.sh).
set -eu
cd "$(dirname "$0")"
rm -rf dist
mkdir dist
git archive --format=tar.gz --prefix=eve/ --add-file=LICENSE -o dist/eve-fedora.tar.gz HEAD:fedora
mobile/pont/assembler.sh dist
cp LICENSE dist/eve/
tar -C dist --owner=0 --group=0 -czf dist/eve-termux.tar.gz eve
rm -r dist/eve
cp mobile/installer-termux.sh dist/
cp mobile/appli/app/build/outputs/apk/release/app-release.apk dist/eve-android.apk
(cd dist && sha256sum -- * > SHA256SUMS && cat SHA256SUMS)
