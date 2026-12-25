# Ève pour Android

[← Accueil du projet](../README.md)

Ève tourne entièrement sur le téléphone : une petite appli écoute, parle et agit, et le vrai Claude Code réfléchit dans [Termux](https://termux.dev), avec ton compte Claude.

```
Appli Ève (Kotlin)  ──HTTP 127.0.0.1 + jeton──▶  pont.py (Termux)  ──▶  claude -p
 micro, voix, réacteur,  ◀── phrases, actions ───                       (Notion, Gmail, agenda…)
 actions du téléphone
```

## Installer

Il faut Android 12 ou plus, un processeur ARM 64 bits, environ 1 Go libre et un compte Claude qui donne accès à Claude Code. Garde l'ordre : Termux d'abord, Ève ensuite.

### 1. Termux

Termux est un terminal Linux pour Android. Installe-le depuis [F-Droid](https://f-droid.org/packages/com.termux/) ou [GitHub](https://github.com/termux/termux-app/releases), **pas depuis le Play Store**, dont la version est différente.

Ouvre Termux et tape :

```sh
pkg upgrade -y
curl -fsSL https://github.com/MaXelDev/eve/releases/latest/download/installer-termux.sh | bash
```

Le script installe Python, Claude Code et le pont d'Ève, puis autorise les applis à lancer des commandes dans Termux. Tu peux [le lire avant](installer-termux.sh). Compte plusieurs minutes selon ta connexion.

> **À savoir** : l'option `allow-external-apps` qu'il active permet à toute appli *à qui tu donnes l'autorisation* « Exécuter des commandes dans Termux » de s'en servir. Ne la donne qu'à Ève.

### 2. Ton compte Claude

Toujours dans Termux :

```sh
claude
```

Tape `/login`, ouvre le lien, connecte-toi, puis quitte avec `/exit`. C'est à faire une seule fois.

### 3. L'appli

1. Télécharge [**eve-android.apk**](https://github.com/MaXelDev/eve/releases/latest/download/eve-android.apk) et ouvre-le. Android demande d'autoriser ton navigateur à installer des applis : accepte.
2. Ouvre **Ève** et accepte les autorisations : micro, contacts, téléphone, SMS, notifications et « Exécuter des commandes dans Termux ». Micro et Termux sont indispensables ; sans les autres, seules les actions concernées ne marchent pas.
3. Parle !

Si Android grise une autorisation (« paramètre restreint »), va dans Réglages → Applications → Ève → ⋮ → **Autoriser les paramètres restreints**, puis recommence.

### 4. Conseillé

- **Batterie** : Réglages → Applications → Termux → Batterie → **Non restreinte**. Sinon Android peut arrêter le pont.
- **Bouton latéral** : Réglages → Applications → Choisir les applis par défaut → Assistant numérique → **Ève**.
- **Tuile** : ajoute « Ève » aux réglages rapides.
- **Silencieux et Ne pas déranger** : Réglages → Accès spécial → Ne pas déranger → autorise Ève.
- **Français hors ligne** : télécharge le français dans les réglages de reconnaissance et de synthèse vocales de Google.

## Utiliser

- Lance Ève et parle. Après chaque réponse, elle réécoute.
- **Touche l'écran** pour lui couper la parole ; « merci, c'est tout » termine la conversation.
- « Mets un réveil à sept heures », « allume la torche », « ouvre Spotify », « itinéraire vers la gare », « appelle Maman », « envoie un SMS à Paul »…
- « Parle plus vite », « change de voix », « retiens que… », « oublie que… ».
- Les services (Notion, Gmail, Google Agenda) passent par les connecteurs activés sur ton compte claude.ai.

Un appel ou un SMS attend toujours ton « oui ».

### Wi-Fi, Bluetooth, données et mode avion

Android interdit aux applis de les changer : Ève ouvre le bon réglage et tu touches l'interrupteur. Pour qu'elle le fasse seule, installe [Shizuku](https://shizuku.rikka.app), démarre-le (à refaire à chaque redémarrage du téléphone) et place son programme `rish` dans `~/.local/bin/rish` de Termux. C'est facultatif.

## Mettre à jour

Relance la commande `curl … | bash` dans Termux et installe le nouvel APK par-dessus l'ancien. Ta mémoire et ta connexion sont gardées.

## Pannes courantes

| Problème | Solution |
|---|---|
| « Je n'arrive pas à joindre Termux » | Ouvre Termux une fois et réessaie. Vérifie l'autorisation « Exécuter des commandes dans Termux » d'Ève et la batterie non restreinte. |
| Cette autorisation n'existe pas | Ève a été installée avant Termux : désinstalle Ève et réinstalle-la. |
| « Je n'arrive pas à joindre Claude » | Lance `claude` dans Termux : connexion expirée ou quota épuisé. |
| Elle n'entend rien | Vérifie le micro et le français dans les réglages de reconnaissance vocale de Google. |
| L'APK refuse de se mettre à jour | L'ancien vient d'une autre signature : désinstalle-le d'abord. |

Journal du pont, s'il a été lancé à la main : `python3 ~/eve/pont.py` dans Termux affiche les erreurs.

## Désinstaller

Désinstalle l'appli, puis dans Termux :

```sh
rm -rf ~/eve ~/.local/state/eve ~/.config/eve ~/.local/claude $PREFIX/bin/claude
```

## Développer

- APK d'essai : `cd appli && ./gradlew assembleDebug` (JDK 21 et SDK Android 36).
- `outils/construire.sh` : APK signé. La clé reste hors du dépôt (`~/.config/eve-mobile/eve.jks`), son mot de passe dans le trousseau GNOME (`service eve-mobile key signature`).
- `outils/installer.sh` : construit et installe tout depuis un PC, avec le débogage USB ou sans fil et Termux joignable en SSH sous le nom `tel` (`pkg install openssh`).
- `pont/deployer.sh` : copie seulement le pont, puis le relance.
- `outils/faux_appli.py JETON "demande"` : joue l'appli face au pont (avec `ssh -L 8765:127.0.0.1:8765 tel`).
- Tests, depuis `mobile/`, avec l'environnement de la version Fedora installé : `PYTHONPATH=../fedora ../fedora/.venv/bin/python -m unittest discover -s tests`.
