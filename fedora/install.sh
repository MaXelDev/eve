#!/bin/bash
# Installe l'assistant sur Fedora (GNOME). Peut être relancé sans risque.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
modeles="${XDG_DATA_HOME:-$HOME/.local/share}/eve"
perso="${XDG_CONFIG_HOME:-$HOME/.config}/eve"
hf=https://huggingface.co

command -v claude >/dev/null || { echo "Installe d'abord Claude Code, puis connecte-toi avec « claude »."; exit 1; }

manquants=()
for paquet in playerctl brightnessctl; do command -v $paquet >/dev/null || manquants+=($paquet); done
if [ ${#manquants[@]} -gt 0 ]; then
  sudo dnf install -y "${manquants[@]}" || echo "Musique ou luminosité indisponibles : ${manquants[*]} non installé."
fi

echo "Environnement Python…"
[ -x .venv/bin/python ] || python3 -m venv .venv
if command -v uv >/dev/null; then uv pip install -q --python .venv/bin/python -r requirements.txt
else .venv/bin/python -m pip install -q -r requirements.txt; fi

# Téléchargement complet ou rien : un fichier coupé ne doit pas passer pour un modèle.
telecharger() { [ -e "$2" ] || { echo "Téléchargement de $(basename "$2")…"; curl -fL --progress-bar -o "$2.part" "$1" && mv "$2.part" "$2"; }; }
mkdir -p "$modeles"
for modele in sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8 sherpa-onnx-streaming-zipformer-fr-kroko-2025-08-06; do
  if [ ! -d "$modeles/$modele" ]; then
    telecharger "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$modele.tar.bz2" "$modeles/$modele.tar.bz2"
    mkdir -p "$modeles/extraction"
    tar xjf "$modeles/$modele.tar.bz2" -C "$modeles/extraction"
    mv "$modeles/extraction/$modele" "$modeles/$modele"
    rm "${modeles:?}/${modele:?}.tar.bz2"
  fi
done
echo "Voix…"
HF_HOME="$modeles/hf" .venv/bin/python - <<'PYTHON'
from pocket_tts import TTSModel
TTSModel.load_model(language="french").get_state_for_audio_prompt("estelle")
PYTHON

# Moteurs légers, utilisés en secours si les autres ne se chargent pas.
vosk=vosk-model-small-fr-0.22
if [ ! -d "$modeles/$vosk" ]; then
  telecharger "https://alphacephei.com/vosk/models/$vosk.zip" "$modeles/$vosk.zip"
  python3 -m zipfile -e "$modeles/$vosk.zip" "$modeles/"
  rm "${modeles:?}/${vosk:?}.zip"
fi
voix=fr_FR-siwis-medium.onnx
telecharger "$hf/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/$voix" "$modeles/$voix"
telecharger "$hf/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/$voix.json" "$modeles/$voix.json"

mkdir -p "$perso/agents"
chmod 700 "$perso"
[ -e "$perso/memoire.md" ] || install -m 600 /dev/null "$perso/memoire.md"
[ -e "$perso/perso.md" ] || { install -m 600 /dev/null "$perso/perso.md"; echo "# Règles personnelles" > "$perso/perso.md"; }

.venv/bin/python -m outils.raccourci ajouter
echo "Installé. Appuie sur le raccourci et parle."
