#!/bin/bash
# Retire le raccourci ; demande avant de mettre chaque dossier à la corbeille.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
python3 -m outils.raccourci retirer
demander() {
  [ -e "$2" ] || return 0
  read -rp "Mettre à la corbeille $1 ($2) ? [o/N] " r
  if [[ $r == [oO]* ]]; then gio trash "$2"; fi
}
demander "l'environnement Python" "$PWD/.venv"
demander "les modèles de voix" "${XDG_DATA_HOME:-$HOME/.local/share}/eve"
demander "le journal et la session" "${XDG_STATE_HOME:-$HOME/.local/state}/eve"
demander "tes règles, ta mémoire et tes agents" "${XDG_CONFIG_HOME:-$HOME/.config}/eve"
echo "Désinstallé. Le code et les paquets dnf (playerctl, brightnessctl) restent en place."
