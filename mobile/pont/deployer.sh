#!/bin/sh
# Copie le pont et les modules d'Ève dans ~/eve du téléphone, par SSH (hôte « tel »).
set -eu
cd "$(dirname "$0")"
t=$(mktemp -d)
./assembler.sh "$t"
tar -C "$t" -cf - eve | ssh tel 'tar -xf - && mkdir -p ~/.config/eve/agents'
# Agents personnels (hors dépôt), s'il y en a sur ce PC.
[ -d "${XDG_CONFIG_HOME:-$HOME/.config}/eve/agents" ] && tar -C "${XDG_CONFIG_HOME:-$HOME/.config}/eve" -cf - agents | ssh tel 'tar -C ~/.config/eve -xf -'
rm -r "$t"
echo "déployé"
# Relance le pont s'il tournait (par son numéro de processus, jamais par son nom).
ssh tel 'p=~/.local/state/eve/pid; [ -f $p ] && kill $(cat $p) 2>/dev/null; sleep 1; mkdir -p ~/.local/state/eve; cd ~/eve && (nohup python3 pont.py > ~/.local/state/eve/pont.log 2>&1 &); sleep 3; cat ~/.local/state/eve/pont.log'
