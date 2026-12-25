"""Annonce à voix haute de l'action exacte demandée par Claude, et lecture du oui ou non."""
import json
import re
import shlex
import subprocess
from datetime import datetime
from pathlib import Path

from eve import config
from eve.dates import JOURS, MOIS

INTERDIT = {
    "create_event": ("attendees", "attendeeEmails"),
    "update_event": ("addedAttendees", "addedAttendeeEmails", "removedAttendeeEmails"),
    "notion-update-page": ("allow_deleting_content",),
}


def agent_verifie(commande):
    """(chemin du dossier, None) ou (None, raison) pour une commande « pc agent »."""
    try:
        _, _, nom, dossier, *_ = shlex.split(commande)
    except ValueError:
        return None, "Commande illisible : pc agent NOM DOSSIER CONSIGNE, chacun entre guillemets."
    r = subprocess.run([str(config.RACINE / "bin/pc"), "verifier", nom, dossier], capture_output=True, text=True)
    return (None, r.stderr.strip()) if r.returncode else (r.stdout.strip(), None)


def refus(outil, entree):
    """Raison de refuser sans même demander, ou None."""
    court = outil.split("__")[-1]
    if court == "Bash":
        return agent_verifie(entree["command"])[1]
    if any(entree.get(champ) for champ in INTERDIT.get(court, ())):
        return "Interdit par la voix : cette action préviendrait d'autres personnes ou supprimerait du contenu."
    if court == "notion-update-page" and entree.get("command") not in ("update_properties", "insert_content"):
        return "Interdit par la voix : modifie seulement les propriétés, ou ajoute du contenu."
    return None


def quand(valeur):
    try:
        d = datetime.fromisoformat(valeur)
    except (TypeError, ValueError):
        return str(valeur)
    jour = f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"
    if len(valeur) <= 10:
        return jour
    if d.tzinfo:
        d = d.astimezone()
        jour = f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"
    return f"{jour} à {d.hour} heures" + (f" {d.minute}" if d.minute else "")


def noms(textes, identifiant):
    """Cherche dans les résultats déjà lus le titre de l'élément qui porte cet identifiant."""
    cherche = re.sub(r"[^a-z0-9]", "", str(identifiant).lower().split("?")[0].split("/")[-1])

    def parcourir(noeud):
        if isinstance(noeud, list):
            for n in noeud:
                yield from parcourir(n)
        elif isinstance(noeud, dict):
            valeurs = [re.sub(r"[^a-z0-9]", "", str(v).lower().split("?")[0].split("/")[-1]) for v in noeud.values() if isinstance(v, (str, int))]
            if cherche in valeurs:
                for cle in ("Content", "summary", "title", "subject"):
                    if isinstance(noeud.get(cle), str) and noeud[cle]:
                        yield noeud[cle]
            for n in noeud.values():
                yield from parcourir(n)

    for texte in reversed(textes):
        try:
            for nom in parcourir(json.loads(texte)):
                return nom
        except ValueError:
            continue
    return None


# Noms de colonnes courants, dits comme on les dirait ; les autres sont lus tels quels.
COLONNES = {"content": "", "name": "", "title": "", "nom": "", "titre": "", "subject": "matière ", "status": "statut ", "due": "pour ", "date": "pour ", "échéance": "pour "}


def proprietes(p):
    """Propriétés Notion dites simplement : « Fiche, matière ALG, pour mardi 12 janvier »."""
    dire = lambda cle, valeur: f"{COLONNES.get(cle.lower(), cle + ' ')}{valeur}"
    morceaux = []
    for cle, valeur in p.items():
        if cle.endswith((":is_datetime", ":end")) or valeur is None:
            continue
        if cle.startswith("date:"):
            morceaux.append(dire(cle.split(":")[1], quand(valeur)))
        else:
            morceaux.append(dire(cle, valeur))
    return ", ".join(morceaux)


def decrire(outil, e, textes=()):
    """Phrase construite par le code à partir de l'action réelle, jamais par le modèle."""
    court = outil.split("__")[-1]
    element = lambda i: f"« {n} »" if (n := noms(textes, i)) else "un élément dont je n'ai pas retrouvé le nom"
    if court == "Bash":
        chemin, raison = agent_verifie(e["command"])
        if raison:
            return "Je lance un agent avec une commande que je n'arrive pas à lire"
        _, _, nom, _, *consigne = shlex.split(e["command"])
        dossier = Path(chemin).name
        return f"Je lance l'agent {nom} sur {dossier}, avec cette consigne : {' '.join(consigne)[:300].rstrip('. ')}"
    if court == "create_event":
        repete = ", répété" if e.get("recurrenceData") else ""
        return f"Je crée l'événement « {e.get('summary')} », {quand(e.get('startTime'))}{repete}"
    if court == "update_event":
        noms_champs = {"summary": "titre", "startTime": "début", "endTime": "fin", "location": "lieu", "description": "description"}
        change = ", ".join(f"{noms_champs.get(c, c)} {quand(v)}" for c, v in e.items() if c not in ("eventId", "calendarId", "notificationLevel"))
        return f"Je modifie l'événement {element(e.get('eventId'))} : {change}"
    if court == "notion-create-pages":
        return "J'ajoute dans Notion : " + " ; ".join(proprietes(p.get("properties", {})) for p in e.get("pages", []))
    if court == "notion-update-page":
        detail = proprietes(e.get("properties") or {}) or f"ajout de « {str(e.get('content'))[:150]} »"
        return f"Je modifie dans Notion {element(e.get('page_id'))} : {detail}"
    if court == "create_draft":
        return f"Je prépare un brouillon pour {', '.join(e.get('to') or ['personne'])}, objet « {e.get('subject', 'sans objet')} »"
    if court == "move_messages":
        qui = ", ".join(element(u) for u in e.get("uids", [])[:3])
        return f"Je déplace {len(e.get('uids', []))} mail vers {e.get('destination')} : {qui}"
    details = ", ".join(f"{c} {str(v)[:60]}" for c, v in list(e.items())[:5])
    return f"Je lance l'action {court.replace('_', ' ').replace('-', ' ')} : {details}"


# « pas » y figure sans vouloir dire non.
OUI_AVEC_PAS = re.compile(r"\b(pourquoi pas|pas de (?:souci|problème|soucis|problèmes)|y a pas de (?:souci|problème)|sans (?:souci|problème)|je dis pas non|c'est pas de refus)\b")
NON = re.compile(
    r"\b(non|nan|nope|no|pas|annule[rz]?|annulé|arrête[rz]?|stop|attends|attendez|jamais|laisse|oublie|négatif|hors de question|surtout pas|touche à rien|rien du tout)\b"
)
# « Oui mais plutôt vendredi » : ce n'est plus l'action annoncée.
NUANCE = re.compile(r"\b(mais|plutôt|sauf|change[rz]?|remplace[rz]?|à la place|au lieu|enfin|d'abord|seulement|par contre)\b")
OUI = re.compile(
    r"\b(oui|ouais|ouai|ouaip|oué|oue|oé|oe|mouais|ouep|wé|yes|yep|ok|okay|okey|oki|d'accord|d'acc|dac|vas[- ]?y|vsy|vazy|allez[- ]y|je confirme|confirmé|confirme|"
    r"valide|validé|je valide|c'est bon|parfait|nickel|impec|impeccable|carrément|grave|bien sûr|évidemment|absolument|exactement|tout à fait|"
    r"volontiers|avec plaisir|ça marche|ça roule|ça me va|je veux bien|fais[- ]le|fais ça|fais[- ]la|affirmatif|banco)\b"
)
# Trop courants pour valoir « oui » au milieu d'une phrase.
OUI_COURT = re.compile(r"\b(si|go|let's go|allez|allez hop|hop|lance|envoie|fais|top|super|génial|exact|voilà|bien|bon|tranquille|tkt|t'inquiète|hum hum|mh mh|hmm hmm|mhm|s'il te plaît|s'il te plait|stp)\b")


def comprendre(texte="", avis=""):
    """True, False, ou None si ce n'est pas clair. Le non d'une seule écoute suffit.

    Pour un oui, le second avis (modèle français) doit l'entendre aussi : l'autre invente des « Yeah » dans le bruit.
    Un mot faible (« allez », « bien ») ne compte que si les deux écoutes vont dans ce sens.
    """
    lus = [_comprendre(e) for e in (texte, avis) if e]
    if False in lus:
        return False
    return True if lus and (lus[-1] == "oui" or None not in lus) else None


def _comprendre(reponse):
    """False, "oui", "faible" ou None."""
    texte = reponse.lower().replace("’", "'")
    reste = OUI_AVEC_PAS.sub(" ", texte)
    if NON.search(reste) or NUANCE.search(reste):
        return False
    mots = texte.split()
    # Un « bien sûr » au milieu d'une longue phrase peut venir de la télé.
    debut = texte if len(mots) <= 8 else " ".join(mots[:4])
    if OUI_AVEC_PAS.search(debut) or OUI.search(debut):
        return "oui"
    return "faible" if OUI_COURT.search(texte) and len(mots) <= 4 else None
