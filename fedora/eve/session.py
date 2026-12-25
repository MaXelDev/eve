"""Mémoire courte : identifiant de la conversation en cours, avec expiration."""
import json
import re
import time
import unicodedata

from eve import config


def _fichier():
    return config.dossier("XDG_STATE_HOME", ".local/state") / "session.json"


def lire(expiration_min):
    try:
        s = json.loads(_fichier().read_text())
        return s["id"] if time.time() - s["date"] < expiration_min * 60 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ecrire(identifiant):
    _fichier().parent.mkdir(parents=True, exist_ok=True)
    _fichier().write_text(json.dumps({"id": identifiant, "date": time.time()}))


def oublier():
    _fichier().unlink(missing_ok=True)


def _simple(demande):
    sans_accent = unicodedata.normalize("NFD", demande.lower().replace("’", "'")).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z]+", sans_accent))


ADIEU = r"merci|c est tout|ca sera tout|ce sera tout|au revoir|bonne nuit|bonne soiree|bonne journee|a plus|a plus tard|a demain|a bientot|ciao|bye|rien d autre|c est bon merci"
ABANDON = r"laisse tomber|oublie|oublie ca|rien laisse"
CHUT = r"stop|tais toi|chut|ferme toi|arrete|arrete toi"
AUTOUR = r"ok|okay|bon|bah|ben|non|super|parfait|top|nickel|cool|genial|allez|eve|beaucoup|bien|c est|pour ce soir|pour l instant|pour le moment|pour aujourd hui|je te remercie|et|toi aussi|salut|ca va|rien"


def adieu(demande):
    """« merci » s'il prend congé, « abandon » s'il renonce, « chut » s'il veut juste le silence, sinon None."""
    mots = _simple(demande)
    for genre, coeur in (("chut", CHUT), ("abandon", ABANDON), ("merci", ADIEU)):
        if re.fullmatch(rf"(?:(?:{AUTOUR}|{ADIEU}) )*(?:{coeur})(?: (?:{AUTOUR}|{ADIEU}|{CHUT}))*", mots):
            return genre
    return None


def veut_recommencer(demande):
    """Vrai si la demande est seulement « nouvelle conversation »."""
    mots = _simple(demande)
    return re.fullmatch(r"(?:(?:commence|demarre|ouvre|lance) )?(?:une )?nouvelles? conversations?(?: s il te plait)?", mots) is not None
