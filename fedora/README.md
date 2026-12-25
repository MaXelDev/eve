# Ève pour Fedora

[← Accueil du projet](../README.md)

Tu appuies sur Super+E, tu parles, EVE répond à voix haute. Rien ne tourne entre deux utilisations.

## Installer

```sh
mkdir -p ~/.app && cd ~/.app
curl -fL https://github.com/MaXelDev/eve/releases/latest/download/eve-fedora.tar.gz | tar xz
cd eve && ./install.sh
```

Il faut Fedora avec GNOME, et [Claude Code](https://code.claude.com/docs) déjà connecté à ton compte. Le raccourci pointe vers ce dossier : ne le déplace pas ensuite, ou relance `./install.sh`. Pour mettre à jour, relance les mêmes commandes : tes réglages sont dans `~/.config/eve` et ne bougent pas.
 Les services (Notion, Google Agenda, Gmail…) passent par les connecteurs de ton compte claude.ai. Prévois environ 2,5 Go de disque pour les modèles et l'environnement Python, et 3 Go de mémoire libre pendant une conversation. Le script peut être relancé sans risque ; `./uninstall.sh` fait l'inverse et demande avant de mettre tes données à la corbeille.

## Utiliser

- **Super+E** : EVE écoute, puis répond quand tu as fini. Si ta phrase est en suspens (« ajoute un devoir pour… »), elle te laisse le temps.
- **Super+E pendant l'écoute** : termine la phrase tout de suite.
- **Super+E pendant la réponse** : lui coupe la parole, et elle t'écoute aussitôt. Sans rien dire, un nouvel appui la ferme.
- « Merci, c'est tout » ou « stop » termine la conversation.
- Après chaque réponse, EVE réécoute 8 secondes : continue à parler sans raccourci.
- « Nouvelle conversation » repart de zéro. C'est automatique après 15 minutes.
- « Lance le testeur sur mon site » démarre un agent long à part, après ton « oui ». Une notification prévient à la fin ; « qu'a donné le testeur ? » lit le résultat.
- « Combien il me reste de quota ? » donne le forfait Claude restant, si tu as ton propre script `~/.claude/hooks/quota.py` qui l'affiche.
- « Retiens que… » et « oublie que… » modifient la mémoire longue.

Toute action qui modifie un service est annoncée à voix haute et attend ton accord : « oui », « ouais », « vas-y », « carrément », « pas de souci »… « Non, plutôt vendredi » la corrige, et elle te l'annonce à nouveau. Cette annonce est construite par le programme à partir de l'action réelle. Un « oui » doit être entendu par les deux modèles de transcription : au banc, 320 bruits seuls et 120 refus n'ont donné aucun faux « oui ». Sans réponse claire, rien n'est fait.

## Le réacteur

Pendant l'utilisation, un réacteur animé flotte en bas de l'écran, au-dessus des fenêtres, sans aucun texte. Il ne prend ni la souris ni le clavier.

- **Cyan** : EVE écoute, les barres suivent ta voix, puis la sienne quand elle répond.
- **Or** : elle réfléchit.
- **Orange** : elle attend ton « oui » ou ton « non ».

Pour des notifications à la place : `visuel = false` dans la section `[retour]`.

## Régler

Les réglages par défaut sont dans `config.toml`. Pour les changer, crée `~/.config/eve/config.toml` avec seulement les lignes voulues :

```toml
[ecoute]
silence = 1.2

[claude]
modele = "haiku"
```

Si elle entend mal un nom propre, recopie la liste `vocabulaire` de `config.toml` dans ton fichier et ajoute-le.

Sur un PC avec peu de mémoire, choisis les moteurs légers, moins justes et plus robotiques (environ 450 Mo au lieu de 2,2 Go) :

```toml
[transcription]
moteur = "vosk"

[voix]
moteur = "piper"
```

| Fichier | Contenu |
|---|---|
| `assistant/CLAUDE.md` | règles générales de l'assistant |
| `~/.config/eve/perso.md` | tes règles personnelles |
| `~/.config/eve/memoire.md` | les faits à retenir |
| `~/.config/eve/agents/` | tes agents, prioritaires sur ceux du dépôt |
| `~/.local/state/eve/eve.log` | journal : ce qui est entendu, répondu, et les temps |

## Ajouter un agent

Tes agents de `~/.claude/agents` sont pris en compte automatiquement :

- **Uniquement des outils MCP ou web** : il répond pendant la conversation. Ses outils de lecture sont libres, les autres demandent ton « oui ».
- **Il lance des commandes ou modifie des fichiers** : il travaille à part, dans une session Claude normale avec tes hooks et tes règles, en mode auto.

Pour une version pensée pour l'oral, réservée à EVE :

Crée `~/.config/eve/agents/meteo.md`. Il est pris en compte à l'appui suivant, sans toucher aux autres :

```markdown
---
description: Quand utiliser cet agent, en une ligne.
connecteur: claude.ai Nom du connecteur
lecture: outil_1, outil_2
ecriture: outil_3
---
Consignes précises : bases et champs exacts, réponse en une à trois phrases.
```

- `connecteur` : son nom exact dans `claude mcp list`. Retire-le de `connecteurs_bloques` s'il y figure.
- `lecture` : outils utilisés librement. `ecriture` : outils qui demandent ton « oui ».
- `modele` (facultatif) : un autre modèle que celui de la configuration.

Pour désactiver un agent : `desactives = ["gmail"]` dans la section `[agents]`.

Pour un service sans connecteur (météo, transports, domotique), ajoute plutôt une action dans `bin/pc` : une fonction, son nom dans `ACTIONS`, et une ligne dans `assistant/CLAUDE.md`.

## Sécurité

- Pendant la conversation, Claude ne peut lancer qu'une commande : `bin/pc`, aux actions fixes. `bin/garde` refuse tout le reste.
- `pc maj` passe par `pkexec` : le mot de passe est saisi dans la fenêtre de Fedora, jamais transmis à Claude.
- Ta voix est transcrite sur le PC. Le texte de la demande et ce que lisent les agents sont envoyés à Claude.
- Les hooks et les règles de `~/.claude` ne s'appliquent qu'aux agents longs. Rien n'y est modifié.

## Moteurs

| Rôle | Modèle | Licence |
|---|---|---|
| Transcription | NVIDIA Parakeet TDT 0.6B v3, par sherpa-onnx | CC-BY 4.0 |
| Second avis | Kroko, zipformer français | voir le README du modèle |
| Voix | Kyutai Pocket TTS, voix « estelle » | CC-BY 4.0 |
| Secours | Vosk et Piper | voir chaque projet |

Mots faux sur 80 enregistrements publics de vraies personnes (FLEURS et LibriSpeech français) : 3 à 4 % avec Parakeet, 16 à 18 % avec Vosk.

Demandes comprises par Claude, sur 160 phrases en voix de synthèse : 96 % au calme, 85 % avec un ventilateur fort, 88 % avec un brouhaha à 15 dB sous la voix et 78 % avec une télé au même niveau. Dans le bruit, un micro-casque aide beaucoup.

## Mesurer

```
.venv/bin/python -m outils.mesurer 3   # utilise ton quota Claude
```

Résultats du 20 décembre 2026 (Core i5-1340P, Sonnet, trois essais chacun, réacteur affiché), pour la première demande d'une conversation, la plus lente :

| | Sans agent (batterie) | Avec l'agent Notion (devoirs) |
|---|---|---|
| Transcription après la phrase | 0 à 0,9 s | 0,3 à 0,5 s |
| Puis premier mot prononcé | 3,1 à 3,3 s | 1,4 à 1,7 s (« Je regarde. ») |
| Puis réponse complète reçue | 4,0 à 4,5 s | 13,4 à 15,3 s |
| Pic de mémoire | 2,2 Go | 2,2 Go |

Le réacteur seul : 39 Mo et 27 % d'un cœur.
