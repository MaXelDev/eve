"""Sous-agents : un fichier .md chacun. À nom égal, le plus à droite l'emporte :
~/.claude/agents (ceux de Claude Code) < dépôt < ~/.config/eve/agents.
"""
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

from eve import config

# Premier mot connu du nom d'un outil MCP : « search_files » lit. Tout le reste demande un « oui ».
LIT = {"search", "list", "get", "read", "fetch", "query", "find", "suggest", "guide", "scrape", "download"}
ECRIT = {"create", "update", "delete", "send", "move", "set", "add", "remove", "copy", "label", "batch", "export", "reply"}
SANS_RISQUE = {"ToolSearch", "WebSearch", "WebFetch"}


@dataclass
class Agent:
    nom: str
    description: str
    modele: str
    consigne: str
    connecteur: str
    lecture: list  # outils utilisables librement
    ecriture: list  # outils qui demandent un « oui » à voix haute
    long: bool = False  # modifie des fichiers ou lance des commandes : travaille à part (pc agent)


def entete(fichier):
    """Champs et consigne d'un fichier d'agent. Accepte les listes YAML « - outil »."""
    _, haut, consigne = fichier.read_text().split("---\n", 2)
    champs, cle = {}, None
    for ligne in haut.splitlines():
        if cle and ligne[:1] in (" ", "-"):
            morceau = ligne.strip().removeprefix("- ")
            champs[cle] += (", " if ligne.strip().startswith("- ") and champs[cle] else " ") + morceau
        elif ":" in ligne:
            cle, valeur = ligne.split(":", 1)
            champs[cle] = valeur.strip().strip("\"'").lstrip(">|")
    return {c: v.strip() for c, v in champs.items()}, consigne.strip()


def lit_seulement(outil):
    mots = re.split(r"[_-]", outil.split("__")[-1])
    return next((m in LIT for m in mots if m in LIT | ECRIT), False)


def lire_claude(fichier):
    """Agent de Claude Code : ses outils décident s'il répond en direct ou travaille à part."""
    champs, consigne = entete(fichier)
    outils = [o.strip() for o in champs.get("tools", "").split(",") if o.strip()]
    mcp = [o for o in outils if o.startswith("mcp__")]
    return Agent(
        champs.get("name", fichier.stem),
        champs["description"],
        champs.get("model", "").replace("inherit", ""),
        consigne,
        mcp[0].split("__")[1] if mcp else "",
        [o for o in outils if o in SANS_RISQUE or (o in mcp and lit_seulement(o))],
        [o for o in mcp if not lit_seulement(o)],
        long=not outils or any(o not in mcp and o not in SANS_RISQUE for o in outils),
    )


def lire(fichier):
    champs, consigne = entete(fichier)
    connecteur = champs.get("connecteur", "")
    prefixe = f"mcp__{re.sub(r'[^a-zA-Z0-9_-]', '_', connecteur)}__" if connecteur else ""
    outils = lambda cle: [prefixe + o.strip() for o in champs.get(cle, "").split(",") if o.strip()]
    return Agent(
        fichier.stem,
        champs["description"],
        champs.get("modele", ""),
        consigne,
        connecteur,
        outils("lecture"),
        outils("ecriture"),
    )


def charger(desactives=()):
    sources = (
        (dossier_claude(), lire_claude),
        (config.RACINE / "assistant/agents", lire),
        (config.dossier("XDG_CONFIG_HOME", ".config") / "agents", lire),
    )
    trouves = {}
    for dossier, lecteur in sources:
        for f in sorted(dossier.glob("*.md")):
            try:
                agent = lecteur(f)
                trouves[agent.nom] = agent
            except (OSError, ValueError, KeyError) as e:  # un fichier abîmé ne prive pas des autres
                logging.getLogger("eve").warning("agent ignoré : %s (%r)", f, e)
    return [a for a in trouves.values() if a.nom not in desactives]


def dossier_claude():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "agents"


def a_part(agents):
    """Paragraphe du prompt système sur les agents longs."""
    longs = [f"- {a.nom} : {a.description}" for a in agents if a.long]
    if not longs:
        return ""
    return "\n".join(["## Agents longs", "À lancer seulement avec `pc agent`, jamais avec l'outil Agent :", *longs])


def definitions(agents, modele):
    """Valeur de l'option --agents."""
    return {
        a.nom: {
            "description": a.description,
            "prompt": a.consigne,
            "model": a.modele or modele,
            "tools": a.lecture + a.ecriture,
        }
        for a in agents
        if not a.long
    }
