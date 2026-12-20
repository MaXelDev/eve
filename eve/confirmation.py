"""Annonce à voix haute de l'action exacte demandée par Claude, et lecture du oui ou non."""
import json
import re
import shlex
from datetime import datetime

from eve.dates import JOURS, MOIS

INTERDIT = {
    "create_event": ("attendees", "attendeeEmails"),
    "update_event": ("addedAttendees", "addedAttendeeEmails", "removedAttendeeEmails"),
    "notion-update-page": ("allow_deleting_content",),
}


def refus(outil, entree):
    """Raison de refuser sans même demander, ou None."""
    court = outil.split("__")[-1]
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


def proprietes(p):
    """Propriétés Notion dites simplement : « Subject ALG, Due mardi 12 janvier »."""
    morceaux = []
    for cle, valeur in p.items():
        if cle.endswith((":is_datetime", ":end")) or valeur is None:
            continue
        if cle.startswith("date:"):
            morceaux.append(f"{cle.split(':')[1]} {quand(valeur)}")
        else:
            morceaux.append(f"{cle} {valeur}")
    return ", ".join(morceaux)


def decrire(outil, e, textes=()):
    """Phrase construite par le code à partir de l'action réelle, jamais par le modèle."""
    court = outil.split("__")[-1]
    element = lambda i: f"« {n} »" if (n := noms(textes, i)) else "un élément dont je n'ai pas retrouvé le nom"
    if court == "Bash":
        try:
            _, _, nom, dossier, *consigne = shlex.split(e["command"])
        except ValueError:
            return "Je lance un agent avec une commande que je n'arrive pas à lire"
        return f"Je lance l'agent {nom} dans le dossier {dossier}, avec cette consigne : {' '.join(consigne)[:300].rstrip('. ')}"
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


OUI = re.compile(r"\b(oui|ouais|ok|okay|d'accord|vas[- ]y|confirme|je confirme|parfait|valide|c'est bon)\b")
NON = re.compile(r"\b(non|pas|annule[rz]?|arrête|stop|attends|jamais|laisse)\b")


def comprendre(reponse):
    """True, False, ou None si la réponse n'est pas claire. Le non l'emporte toujours."""
    texte = (reponse or "").lower().replace("’", "'")
    if NON.search(texte):
        return False
    return True if OUI.search(texte) else None
