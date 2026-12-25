#!/data/data/com.termux/files/usr/bin/bash
# Prépare Termux pour Ève : Python, Claude Code et le pont. À lancer dans Termux ; peut être relancé (mise à jour).
set -euo pipefail

installer() {   # fonction lue en entier avant de démarrer : avec « curl | bash », rien ne peut avaler la suite
archive=${EVE_ARCHIVE:-https://github.com/MaXelDev/eve/releases/latest/download/eve-termux.tar.gz}

[ -d /data/data/com.termux ] || { echo "À lancer dans Termux, sur le téléphone."; exit 1; }
[ "$(uname -m)" = aarch64 ] || { echo "Il faut un téléphone ARM 64 bits."; exit 1; }
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT   # t reste global pour ce nettoyage

echo "1/4 Paquets Termux…"
pkg install -y -o Dpkg::Options::=--force-confold python nodejs-lts glibc-repo
pkg install -y -o Dpkg::Options::=--force-confold glibc-runner   # vient du dépôt ajouté par glibc-repo
pip install -q num2words

echo "2/4 Claude Code (environ 350 Mo une fois installé)…"
# Le paquet npm principal ne gère pas Android : on prend le binaire Linux ARM, lancé par le chargeur glibc.
(cd "$t" && npm pack --silent @anthropic-ai/claude-code-linux-arm64 >/dev/null && mkdir claude && tar -C claude -xzf anthropic-ai-claude-code-linux-arm64-*.tgz)
mkdir -p ~/.local
rm -rf ~/.local/claude
mv "$t/claude" ~/.local/claude
chmod 700 ~/.local/claude/package/claude
printf '#!%s/bin/sh\nunset LD_PRELOAD\nexec $PREFIX/glibc/lib/ld-linux-aarch64.so.1 $HOME/.local/claude/package/claude "$@"\n' "$PREFIX" > "$t/lanceur"
chmod 700 "$t/lanceur"
mv "$t/lanceur" "$PREFIX/bin/claude"

echo "3/4 Pont d'Ève…"
curl -fsSL -o "$t/eve.tar.gz" "$archive"
tar -C "$t" -xzf "$t/eve.tar.gz"
pid=~/.local/state/eve/pid
if [ -f "$pid" ]; then kill "$(cat "$pid")" 2>/dev/null || true; rm -f "$pid"; fi   # l'appli relancera la nouvelle version
rm -rf ~/eve
mv "$t/eve" ~/eve
mkdir -p ~/.config/eve/agents

echo "4/4 Autoriser l'appli Ève à lancer le pont…"
mkdir -p ~/.termux
touch ~/.termux/termux.properties
grep -q '^ *allow-external-apps *= *true' ~/.termux/termux.properties || echo "allow-external-apps = true" >> ~/.termux/termux.properties
termux-reload-settings 2>/dev/null || true

claude --version
echo
echo "Terminé. Première fois : tape « claude », puis /login, pour connecter ton compte. Ensuite, ouvre l'appli Ève."
}

installer </dev/null
