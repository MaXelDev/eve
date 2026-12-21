"""Écrit en toutes lettres ce que la voix ne sait pas lire : nombres, heures, dates, unités, sigles."""
import re

from num2words import num2words

from eve.dates import MOIS

UNITES = {
    "%": "pour cent", "€": "euros", "$": "dollars", "°C": "degrés", "°": "degrés", "Go": "gigaoctets", "Mo": "mégaoctets", "To": "téraoctets",
    "Ko": "kilooctets", "km/h": "kilomètres heure", "km": "kilomètres", "kg": "kilos", "cm": "centimètres", "mm": "millimètres", "m": "mètres",
    "min": "minutes", "s": "secondes", "ms": "millisecondes",
}
FEMININ = r"(?=\s+(?:heures?|minutes?|secondes?|fois|pages?|personnes?|notifications?|tâches?|choses?|semaines?|journées?|matières?|séances?)\b)"
NOMS = dict(zip("BCDFGHJKLMNPQRSTVWXZ", "bé cé dé effe gé hache ji ka elle emme enne pé ku erre esse té vé double-vé ixe zède".split()))


def lettres(n, genre=""):
    mot = num2words(int(n), lang="fr")
    return mot + "e" if genre == "f" and re.search(r"\bun$", mot) else mot


def heure(h, m):
    dite = "minuit" if int(h) == 0 else "midi" if int(h) == 12 else f"{lettres(h, 'f')} heure{'s' * (int(h) > 1)}"
    return dite + (f" {lettres(m, 'f')}" if m and int(m) else "")


def date(j, m, a=None):
    return f"{'premier' if int(j) == 1 else lettres(j)} {MOIS[int(m) - 1]}" + (f" {lettres(a)}" if a else "")


def prononcer(texte):
    texte = re.sub(r"\bEVE\b", "Ève", texte)  # son prénom, pas un sigle à épeler
    r = lambda motif, par, drapeaux=0: re.sub(motif, par, texte, flags=drapeaux)
    texte = texte.replace("\u202f", " ").replace("\u00a0", " ")
    texte = r(r"\b(0?[1-9]|[12]\d|3[01])/(0?[1-9]|1[0-2])(?:/(\d{4}))?\b", lambda m: date(*m.groups()))
    texte = r(r"\b([01]?\d|2[0-3]) ?(?:h|H|heures?) ?([0-5]\d)?\b(?! ?\d)", lambda m: heure(*m.groups()))
    texte = r(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lambda m: heure(*m.groups()))
    texte = r(r"(?<=\d) (?=\d{3}\b)", "")  # 12 000
    texte = r(r"\b\d+(?:\.\d+){2,}\b", lambda m: m[0].replace(".", " point "))  # version 1.2.0
    texte = r(r"\b(\d+)[.,](\d\d) ?€", r"\1 euros \2")
    texte = r(r"\b1er\b", "premier")
    texte = r(r"\b(\d+)(?:e|ème|eme)\b", lambda m: num2words(int(m[1]), lang="fr", to="ordinal"))
    unites = "|".join(re.escape(u) for u in sorted(UNITES, key=len, reverse=True))
    texte = r(rf"(?<=\d) ?({unites})(?![\w/])", lambda m: " " + UNITES[m[1]])
    texte = r(r"(?<![\w,.])-(?=\d)", "moins ")
    # « 12,05 » : les zéros après la virgule se disent.
    virgule = lambda m: f"{lettres(m[1])} virgule " + " ".join(["zéro"] * (len(m[2]) - len(m[2].lstrip("0"))) + ([lettres(m[2])] if int(m[2]) else []))
    texte = r(r"(\d+)[.,](\d{1,3})(?![\d.])", virgule)
    texte = r(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)", " ")  # 3TC, B204
    texte = r(r"\b(\d+)\b" + FEMININ, lambda m: lettres(m[1], "f"))
    texte = r(r"\d+", lambda m: " ".join("zéro" for _ in range(len(m[0]) - len(m[0].lstrip("0")) - (int(m[0]) == 0))) + (" " if m[0][0] == "0" and int(m[0]) else "") + lettres(m[0]))
    # Un sigle sans voyelle s'épelle : GNS, SQL.
    texte = r(r"\b[BCDFGHJKLMNPQRSTVWXZ]{3,5}\b", lambda m: " ".join(NOMS[c] for c in m[0]))
    return texte.replace("&", " et ").replace("=", " égale ").replace("~", "environ ")
