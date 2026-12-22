#!/bin/sh
# Copie le pont et les modules d'Ève (dépôt EVE voisin) dans ~/eve du téléphone, par SSH (hôte « tel »).
set -eu
cd "$(dirname "$0")"
eve=${EVE:-../../EVE}
t=$(mktemp -d)
mkdir -p "$t/eve/eve" "$t/eve/assistant/agents" "$t/eve/bin"
for m in __init__ agents cerveau config confirmation dates prononciation session voix; do cp "$eve/eve/$m.py" "$t/eve/eve/"; done
cp "$eve/config.toml" "$eve"/assistant/agents/*.md "$t/eve/" 2>/dev/null || true
mv "$t"/eve/*.md "$t/eve/assistant/agents/"
cp pont.py "$t/eve/"; cp bin/* "$t/eve/bin/"; cp assistant/CLAUDE.md "$t/eve/assistant/"
tar -C "$t" -cf - eve | ssh tel 'tar -xf - && chmod 755 eve/bin/* && mkdir -p ~/.config/eve/agents'
# Agents personnels (hors dépôt), s'il y en a sur ce PC.
[ -d "${XDG_CONFIG_HOME:-$HOME/.config}/eve/agents" ] && tar -C "${XDG_CONFIG_HOME:-$HOME/.config}/eve" -cf - agents | ssh tel 'tar -C ~/.config/eve -xf -'
rm -r "$t"
echo "déployé"
