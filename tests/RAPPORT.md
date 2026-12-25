# Rapport du 2026-12-25 (premier lancement)
**Résumé** : 49 tests, 37 passés (dont les 10 existants), 12 échoués, 0 instable (deux lancements identiques). Couverture non mesurée (coverage.py absent). APK debug compilé hors ligne sur une copie : OK.
**Comparaison** : pas de lancement précédent.

Commande : `PYTHONPATH=../EVE ../EVE/.venv/bin/python -m unittest discover -s tests`

## Échecs
| Id | Où | Gravité | Entrée | Attendu | Obtenu |
|----|----|---------|--------|---------|--------|
| T082, T032 | pont/deployer.sh:18, pont/pont.py:367-368 et :291 | haute | première installation : `pont.py ""` (le fichier jeton n'existe pas encore), puis POST sans en-tête X-Eve | 403 | 200 : aucune authentification jusqu'à la première ouverture d'Ève ; toute appli du téléphone peut piloter Claude (mails, Notion, et répondre « oui » elle-même) |
| T012 | pont/pont.py:101-104, pont/bin/garde:11 | haute | `tel sms "Paul" "texte jamais lu" #'` | le SMS est lu avant le « oui » | annonce « commande que je n'arrive pas à lire » ; un « oui » envoie le texte |
| T004 | pont/bin/garde:11 | haute | `tel sms "Paul" *` (aussi `x?`, `{un,deux}`, `~`, `tel appeler x*`) | refusé ou transmis tel quel | bash remplace par des noms de fichiers ou des mots ; l'annonce dit `*` |
| T011 | pont/pont.py:103 | basse | `tel sms "Paul" "rendez-vous" #annulé` | annonce « rendez-vous » | annonce « rendez-vous #annulé », envoie « rendez-vous » |
| T021 | pont/pont.py:142-144 | haute (perte de données) | POST /action `{"args":["oublier",""]}` ou `"   "` (`tel oublier ""` passe la garde) | rien d'effacé | toute la mémoire est effacée |
| T022 | pont/pont.py:135-145 | basse | deux `retenir` en même temps (lecture ralentie de 0,2 s) | 2 faits ajoutés | 1 seul |
| T031 | pont/pont.py:291 | basse | `X-Eve: é` | 403 | TypeError, connexion coupée sans réponse |
| T035 | pont/pont.py:304, :309, :319 | basse | corps `[]`, `5` ou `"a"` sur /action, /demande, /reponse (avec jeton) | réponse HTTP | connexion coupée |
| T036 | pont/pont.py:309 | basse | `{"args": null}` ou `{"args": 5}` | réponse HTTP | connexion coupée |
| T037 | pont/pont.py:319 | basse | `{"texte": null}` sur /demande | rien envoyé à Claude | la demande « None » part à Claude |
| T072 | pont/bin/tel:11-13 | basse | `tel torche on` sans fichier `port` | message clair | trace Python FileNotFoundError |

## Instables
Aucun.

## Relecture seule (non prouvé par un test)
- moyenne : Actions.kt:182 cherche le contact par sous-chaîne ; « appelle Paul » annonce « Paul » puis peut appeler « Jean-Paul » ou « Paulette » s'il est seul à correspondre. Un nom sans lettre latine devient "" (égal à tout autre nom non latin).
- basse : Actions.kt:144 `tel ouvrir ""` ouvre la première appli venue.
- basse : Actions.kt:61 aucune borne sur l'heure (`tel reveil 25 0` répond « Réveil réglé à 25 h 00 »).
- basse : Actions.kt:203 « SMS envoyé » sans vérifier le résultat de l'envoi.
- basse : Principale.kt:49 si la synthèse vocale échoue à démarrer, la conversation ne se termine jamais.
- basse : outils/installer.sh:8 n'appelle construire.sh que si l'APK manque (le README dit qu'il construit) ; :9 `| tail -1` masque un échec d'`adb install`.
- basse : outils/construire.sh, si secret-tool échoue, la construction continue sans signature.
- basse : pont.py, si l'appli disparaît pendant une question, le verrou est rendu alors que l'ancien fil attend encore : deux fils peuvent lire le même claude.

## Questions
- L'annonce d'un SMS est coupée à 200 caractères (pont.py:106) mais le message entier part. Voulu ?
- `tel oublier "thé"` efface aussi « théâtre » (sous-chaîne). Voulu ?

## Checklist manuelle
Voir PLAN.md.
