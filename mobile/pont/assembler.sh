#!/bin/sh
# Assemble dans DOSSIER/eve ce qui tourne dans Termux : le pont et les modules partagés avec la version Fedora.
set -eu
dest=$(mkdir -p "$1" && cd "$1" && pwd)/eve
cd "$(dirname "$0")"
pc=../../fedora
mkdir -p "$dest/eve" "$dest/assistant/agents" "$dest/bin"
for m in __init__ agents cerveau config confirmation dates prononciation session voix; do cp "$pc/eve/$m.py" "$dest/eve/"; done
cp "$pc/config.toml" pont.py "$dest/"
cp "$pc"/assistant/agents/*.md "$dest/assistant/agents/"
cp assistant/CLAUDE.md "$dest/assistant/"
cp bin/* "$dest/bin/"
chmod 755 "$dest"/bin/*
