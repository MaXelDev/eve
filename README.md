# EVE : assistant vocal pour Fedora, basé sur Claude Code

Tu appuies sur Super+E, tu parles, EVE répond à voix haute. Rien ne tourne entre deux utilisations.

## Installer

```
./install.sh
```

Il faut Fedora avec GNOME, et Claude Code déjà connecté à ton compte. Les services (Notion, Google Agenda, Gmail…) passent par les connecteurs de ton compte claude.ai. Le script peut être relancé sans risque ; `./uninstall.sh` fait l'inverse et demande avant de mettre tes données à la corbeille.

## Utiliser

- **Super+E** : EVE écoute, puis s'arrête seule au silence.
- **Super+E pendant l'écoute** : termine la phrase tout de suite.
- **Super+E pendant la réponse** : coupe tout.
- Après chaque réponse, EVE réécoute 6 secondes : continue à parler sans raccourci.
- « Nouvelle conversation » repart de zéro. C'est automatique après 15 minutes.
- « Lance le testeur sur NeXus » démarre un agent long à part, après ton « oui ». Une notification prévient à la fin ; « qu'a donné le testeur ? » lit le résultat.
- « Combien il me reste de quota ? » donne le forfait Claude restant.
- « Retiens que… » et « oublie que… » modifient la mémoire longue.

Toute action qui modifie un service est annoncée à voix haute et attend ton « oui ». Cette annonce est construite par le programme à partir de l'action réelle. Sans réponse claire, rien n'est fait.

## Le réacteur

Pendant l'utilisation, un réacteur animé flotte en bas de l'écran, au-dessus des fenêtres. Il ne prend ni la souris ni le clavier.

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
modele = "sonnet"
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

Pour un service sans connecteur (météo, ADE, TCL, n8n), ajoute plutôt une action dans `bin/pc` : une fonction, son nom dans `ACTIONS`, et une ligne dans `assistant/CLAUDE.md`.

## Sécurité

- Pendant la conversation, Claude ne peut lancer qu'une commande : `bin/pc`, aux actions fixes. `bin/garde` refuse tout le reste.
- `pc maj` passe par `pkexec` : le mot de passe est saisi dans la fenêtre de Fedora, jamais transmis à Claude.
- Ta voix est transcrite sur le PC. Le texte de la demande et ce que lisent les agents sont envoyés à Claude.
- Les hooks et les règles de `~/.claude` ne s'appliquent qu'aux agents longs. Rien n'y est modifié.

## Mesurer

```
.venv/bin/python -m outils.mesurer 3
```

Résultats du 20 décembre 2026 (Core i5-1340P, Haiku, trois essais chacun, réacteur affiché) :

| | Sans agent (batterie) | Avec l'agent Notion (devoirs) |
|---|---|---|
| Transcription après la phrase | 0,07 à 0,11 s | 0,08 à 0,10 s |
| Premier mot prononcé | 3,6 à 4,0 s | 1,1 à 1,9 s (« Je regarde. ») |
| Réponse complète reçue | 3,7 à 4,0 s | 6,5 à 9,9 s |
| Pic de mémoire | 379 Mo | 450 Mo |

Le réacteur seul : 34 Mo et 28 % d'un cœur.
