#!/bin/sh
# Retire Ève du téléphone : l'appli et le pont dans Termux. Termux, Claude Code et Shizuku restent (à désinstaller à la main si voulu).
set -u
ssh tel 'p=~/.local/state/eve/pid; [ -f $p ] && kill $(cat $p) 2>/dev/null; rm -rf ~/eve ~/.local/state/eve ~/.local/share/eve ~/.config/eve'
adb uninstall fr.eve.mobile
echo "Ève est désinstallée."
