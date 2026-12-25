# Ève

**Une assistante vocale en français, propulsée par Claude Code, pour Fedora et Android.** Tu parles, elle répond à voix haute et elle agit : agenda, mails, Notion, musique, réveils, applications…

*Ève is a French-speaking voice assistant built on Claude Code, for Fedora (GNOME) and Android (Termux). It understands and speaks French only.*

[![Licence MIT](https://img.shields.io/badge/licence-MIT-8AB4F8)](LICENSE)
[![Dernière version](https://img.shields.io/github/v/release/MaXelDev/eve?label=version)](https://github.com/MaXelDev/eve/releases/latest)

![Le réacteur d'Ève : cyan quand elle écoute, or quand elle réfléchit, orange quand elle attend un oui](docs/reacteur.png)

## Quelle version ?

| | [Fedora](fedora/README.md) | [Android](mobile/README.md) |
|---|---|---|
| Lancer | Super+E | icône, tuile ou bouton latéral |
| Voix et écoute | modèles locaux, sur le PC | celles d'Android |
| Agit sur | applis, dossiers, volume, musique, rappels, agents Claude Code | réveils, torche, musique, applis, itinéraires, appels, SMS |
| Il faut | Fedora avec GNOME, 2,5 Go de disque, 3 Go de mémoire libre | Android 12 ou plus, ARM 64 bits, Termux |

Les deux sont indépendantes : installe l'une, l'autre ou les deux. Dans les deux cas, il faut un **compte Claude qui donne accès à Claude Code** (abonnement Pro ou Max, par exemple). Ève consomme le quota de ce compte.

## Installer sur Fedora

Installe d'abord [Claude Code](https://code.claude.com/docs) et connecte-toi en lançant `claude`. Puis :

```sh
mkdir -p ~/.app && cd ~/.app
curl -fL https://github.com/MaXelDev/eve/releases/latest/download/eve-fedora.tar.gz | tar xz
cd eve && ./install.sh
```

Le raccourci pointe vers ce dossier : ne le déplace pas ensuite. Appuie sur **Super+E** et parle. Réglages, agents et désinstallation : [guide Fedora](fedora/README.md).

## Installer sur Android

Aucun PC n'est nécessaire. En résumé :

1. Installe **Termux** depuis [F-Droid](https://f-droid.org/packages/com.termux/).
2. Dans Termux :
   ```sh
   pkg upgrade -y
   curl -fsSL https://github.com/MaXelDev/eve/releases/latest/download/installer-termux.sh | bash
   claude
   ```
   Dans Claude, tape `/login`, connecte-toi, puis quitte avec `/exit`.
3. Installe [**eve-android.apk**](https://github.com/MaXelDev/eve/releases/latest/download/eve-android.apk), ouvre Ève et accepte les autorisations.

Le [guide Android](mobile/README.md) détaille chaque étape et les pannes courantes.

## Ce qui protège tes données

- **Rien n'écoute au repos** : le micro ne s'ouvre que quand tu lances Ève.
- **Un « oui » à voix haute** est demandé avant d'écrire dans un service, d'appeler ou d'envoyer un SMS. L'annonce est construite par le programme à partir de l'action réelle.
- **Une seule commande** est permise à Claude (`pc` ou `tel`), aux actions fixes. Un garde refuse tout le reste.
- **Aucune clé dans ce dépôt** : Ève passe par ton Claude Code et les connecteurs de ton compte claude.ai.
- Le texte de tes demandes et ce que lisent les agents sont envoyés à Claude. Sur Fedora, ta voix reste sur le PC ; sur Android, elle passe par la reconnaissance vocale du téléphone, qui peut utiliser Internet.

## État du projet

Projet personnel, fourni tel quel. La version Fedora est testée sur Fedora 44, la version Android sur un Galaxy S22. Les retours d'autres machines sont bienvenus dans les [issues](https://github.com/MaXelDev/eve/issues).

Ève n'est ni affiliée à Anthropic, ni approuvée par Anthropic.

## Licence

[MIT](LICENSE) pour le code. Les modèles de voix sont téléchargés à l'installation et gardent leurs licences ([liste](fedora/README.md#moteurs)).
