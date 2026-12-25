# Ève mobile

Ève, l'assistante vocale d'[EVE](../EVE), sur un téléphone Android. Elle tourne entièrement sur le téléphone : le vrai Claude Code dans Termux, connecté à ton abonnement Claude, et une petite appli qui écoute, parle et agit sur le téléphone.

```
Appli Ève (Kotlin)  ──HTTP 127.0.0.1 + jeton──▶  pont.py (Termux)  ──stream-json──▶  claude -p
 micro, voix, réacteur,  ◀── phrases, actions ───   mêmes règles que le PC     (Notion, Gmail, agenda…)
 actions du téléphone
```

- **Écoute et voix** : la reconnaissance vocale et la voix d'Android, en français (hors ligne si le modèle est téléchargé).
- **Cerveau** : `claude -p` dans Termux, avec les consignes, les agents et les confirmations d'EVE (`eve/` est copié depuis le dépôt EVE).
- **Actions** (`tel …`, seule commande autorisée à Claude) : réveil, minuteur, torche, volume, silencieux, Ne pas déranger, musique, ouvrir une appli, itinéraire, batterie, réseau, appel et SMS (après un « oui » à voix haute).
- **Wi-Fi, Bluetooth, mode avion, données** : basculés par Shizuku s'il est démarré, sinon Ève ouvre le réglage et tu touches l'interrupteur.
- **Lancer Ève** : l'icône, la tuile des réglages rapides, ou l'appui long sur le bouton latéral si tu la choisis comme assistant numérique (Réglages → Applications → Choisir les applis par défaut → Assistant numérique).
- **Couper la parole** : touche l'écran ; « merci, c'est tout » termine la conversation.

## Installation

1. **Termux** (F-Droid), avec `pkg install openssh python nodejs-lts glibc-repo && pkg install glibc-runner`, puis `pip install num2words`.
2. **Claude Code dans Termux** : le paquet npm principal ne gère pas Android ; prendre le binaire Linux ARM et le lancer par le chargeur glibc :
   ```sh
   npm pack @anthropic-ai/claude-code-linux-arm64 && mkdir -p ~/.local/claude && tar -C ~/.local/claude -xzf anthropic-ai-claude-code-linux-arm64-*.tgz
   printf '#!/data/data/com.termux/files/usr/bin/sh\nunset LD_PRELOAD\nexec $PREFIX/glibc/lib/ld-linux-aarch64.so.1 $HOME/.local/claude/package/claude "$@"\n' > $PREFIX/bin/claude && chmod 700 $PREFIX/bin/claude
   claude   # puis /login, une fois
   ```
3. **Autoriser l'appli à lancer le pont** : `echo "allow-external-apps = true" >> ~/.termux/termux.properties`.
4. **Depuis le PC**, téléphone en débogage USB ou sans fil, Termux joignable en SSH sous le nom `tel` (`~/.ssh/config`) :
   ```sh
   outils/installer.sh
   ```
   Il construit l'APK signé, l'installe, donne les autorisations, démarre Shizuku s'il est installé, et copie le pont.

Shizuku doit être relancé après chaque redémarrage du téléphone (`outils/installer.sh` le fait, ou l'appli Shizuku par le débogage sans fil). Au premier basculement du Wi-Fi, Shizuku demande d'autoriser Termux.

## Développement

- `outils/construire.sh` : APK signé. La clé est hors dépôt (`~/.config/eve-mobile/eve.jks`), son mot de passe dans le trousseau GNOME (`service eve-mobile key signature`).
- `pont/deployer.sh` : copie le pont et les modules d'EVE dans Termux, puis le relance.
- `outils/faux_appli.py JETON "demande"` : joue l'appli face au pont (avec `ssh -L 8765:127.0.0.1:8765 tel`), sans rien exécuter.
- Tests du pont : `PYTHONPATH=../EVE ../EVE/.venv/bin/python -m unittest discover -s tests`.
- `outils/desinstaller.sh` : retire l'appli et le pont.

## Ce qui reste au repos

Rien qui écoute : le micro ne s'ouvre que quand tu lances Ève. Le pont (Python, quelques Mo) attend dans Termux ; Claude s'arrête après 5 minutes sans demande.

## Licence

MIT
