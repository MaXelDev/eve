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


def veut_recommencer(demande):
    """Vrai si la demande est seulement « nouvelle conversation »."""
    sans_accent = unicodedata.normalize("NFD", demande.lower()).encode("ascii", "ignore").decode()
    mots = " ".join(re.findall(r"[a-z]+", sans_accent))
    return re.fullmatch(r"(?:(?:commence|demarre|ouvre|lance) )?(?:une )?nouvelles? conversations?(?: s il te plait)?", mots) is not None
