# Plan de tests Ève mobile (liste fixe)
Sources : R = README, F = fiche projet, C = assistant/CLAUDE.md, D = docstring « contrat » (pont.py, garde, confirmation.py), M = mission du 25-12, BS = bon sens (pas de crash, pas de perte de données, message clair).
Code : `test_complet.py` (les 10 tests de `test_pont.py` restent à part).

| Id | Catégorie | Action | Attendu | Source |
|----|-----------|--------|---------|--------|
| T001 | garde | commandes `tel` de la consigne | acceptées | C |
| T002 | garde | enchaînements, redirections, substitutions, variantes d'écriture | refusées (code 2) | D garde, C |
| T003 | garde | entrée illisible | refusée (code 2) | D garde |
| T004 | garde | motifs, accolades, tilde | refusés, ou transmis tels quels | D « action exacte » |
| T010 | annonce | appel, SMS, commandes incomplètes | annonce juste / « illisible » | R |
| T011 | annonce | SMS suivi d'un `#` | annonce = message envoyé | D « action exacte » |
| T012 | annonce | guillemet ouvert dans un `#` | le message envoyé a été lu | D « action exacte », R |
| T020 | mémoire | retenir, oublier (accents, dossier absent) | correct | C |
| T021 | mémoire | oublier "" ou "   " | rien n'est effacé | BS |
| T022 | mémoire | deux retenir simultanés | les deux gardés | BS, M |
| T030 | HTTP | jeton absent / faux, toutes routes | 403 | R, D |
| T031 | HTTP | jeton non ASCII | 403 | BS |
| T032 | HTTP | fichier jeton vide, requête sans jeton | 403 | R « avec un jeton » |
| T033 | HTTP | route inconnue, GET | 404 / 501 | BS |
| T034 | HTTP | JSON ou Content-Length cassés | 400 | BS |
| T035 | HTTP | JSON qui n'est pas un objet | une réponse HTTP | BS |
| T036 | HTTP | args null ou nombre | une réponse HTTP | BS |
| T037 | HTTP | texte null | pas « None » envoyé à Claude | BS |
| T038 | HTTP | demandes simultanées | 409, puis libre | M |
| T039 | HTTP | reponse / interrompre sans échange | réponse propre | BS |
| T040 | HTTP | interrompre pendant une question | attente libérée | D |
| T041 | HTTP | erreur interne | excuse dite | D « jamais muet » |
| T050 | conversation | demande simple | phrases nettoyées, session gardée | D, F |
| T051 | confirmation | SMS puis « oui » | autorisé après annonce | R |
| T052 | confirmation | non, flou, silence, correction | refusé | R |
| T053 | confirmation | autre outil soumis | refusé sans question | R « seule commande » |
| T054 | erreurs | claude s'arrête | un nouvel essai, excuse, puis repart | D |
| T055 | session | adieu, stop, nouvelle conversation | fin / remise à zéro | R |
| T056 | préchauffage | /etat | claude lancé, appel et SMS soumis à accord | F, R |
| T060 | repos | surveillance | arrêt après 5 min, jamais pendant un échange | R |
| T065 | système | rish réussit / échoue | Shizuku sinon appli | R |
| T070 | tel | arguments spéciaux | transmis tels quels | D tel |
| T071 | tel | mauvais jeton | message clair, code 1 | BS |
| T072 | tel | pont jamais lancé | message clair, sans trace Python | BS |
| T080 | démarrage | premier lancement | jeton aléatoire privé, pid | D |
| T081 | démarrage | second lancement | « déjà lancé », nouveau jeton repris | D Pont.kt |
| T082 | démarrage | argument jeton vide | requête sans jeton refusée | R |
| T090 | scripts | sh -n, bash -n | sans erreur | M |
| T091 | déploiement | modules copiés par deployer.sh | pont.py s'importe | D deployer |

## Checklist manuelle (téléphone)
- [ ] Première installation : ouvrir Ève, puis vérifier que `~/.local/state/eve/jeton` n'est pas vide.
- [ ] Appel et SMS : « oui », « non », silence ; contact homonyme ou nom partiel (« Paul » avec seulement « Jean-Paul »).
- [ ] Réveil, minuteur, torche, volume, silencieux, Ne pas déranger, musique, ouvrir, itinéraire, batterie, réseau.
- [ ] Wi-Fi, Bluetooth, avion, données, avec et sans Shizuku.
- [ ] Écoute, voix, coupure (toucher et voix), bouton latéral, tuile, toucher pendant une confirmation.
- [ ] Arrêt de claude après 5 min ; relance du pont par l'appli quand Samsung a tué Termux.
- [ ] Vérifier que Claude Code demande bien l'accord pour `tel sms` / `tel appeler` (règle `ask`).

## Historique
- 2026-12-25 : création (T001 à T091).
