"""Dialogue avec `claude -p`, gardé ouvert le temps de la conversation."""
import json
import os
import re
import select
import subprocess
import time
from datetime import datetime

from eve import agents, config
from eve.dates import JOURS, MOIS


class ErreurClaude(Exception):
    pass


def consignes(equipe=()):
    """CLAUDE.md de l'assistant, les agents longs, puis les règles et la mémoire personnelles (hors dépôt)."""
    perso = config.dossier("XDG_CONFIG_HOME", ".config")
    fichiers = [config.RACINE / "assistant/CLAUDE.md", perso / "perso.md", perso / "memoire.md"]
    general, *reste = [f.read_text().strip() for f in fichiers if f.exists()]
    return "\n\n".join(p for p in (general, agents.a_part(equipe), *reste) if p)


def dater(demande, maintenant=None):
    d = maintenant or datetime.now()
    return f"[{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}, {d:%H:%M}] {demande}"


def commande(reglages, session, equipe):
    garde = {"type": "command", "command": f"'{config.RACINE}/bin/garde'"}
    utiles = {re.sub(r"[^a-zA-Z0-9_-]", "_", a.connecteur) for a in equipe}
    bloques = [n for n in reglages["connecteurs_bloques"] if re.sub(r"[^a-zA-Z0-9_-]", "_", n) not in utiles]
    reglages_claude = {
        "deniedMcpServers": [{"serverName": n} for n in bloques],
        "permissions": {"ask": ["Bash(pc agent *)"]},  # passe avant l'autorisation générale de pc
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [garde]}]},
    }
    c = ["claude", "-p", "--model", reglages["modele"]]
    c += ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages"]
    # Ni plugins, ni hooks, ni réglages de ~/.claude : 1 s avant la réponse au lieu de 3.
    c += ["--setting-sources", "project", "--disable-slash-commands", "--settings", json.dumps(reglages_claude)]
    # Toute action non autorisée d'avance est soumise à ce programme par l'entrée standard.
    c += ["--permission-prompt-tool", "stdio", "--system-prompt", consignes(equipe)]
    c += ["--tools", "Agent,ToolSearch,Bash,WebSearch", "--agents", json.dumps(agents.definitions(equipe, reglages["modele"]))]
    c += ["--allowedTools", "Agent", "Bash(pc *)", "WebSearch", *(o for a in equipe for o in a.lecture)]
    c += ["--effort", reglages["effort"]]
    if session:
        c += ["--resume", session]
    return c


class Cerveau:
    """Un processus claude. Le lancer tôt : il démarre pendant que l'utilisateur parle."""

    def __init__(self, reglages, session=None, desactives=()):
        equipe = agents.charger(desactives)
        self.session = session
        self.delai_max = reglages["delai_max"]
        self.ecriture = {o for a in equipe for o in a.ecriture}
        self.lus = []  # résultats d'outils, pour nommer l'élément qu'une action modifie
        self.tampon = b""
        self.en_cours = False  # une réponse interrompue reste à vider avant la question suivante
        espace = config.dossier("XDG_DATA_HOME", ".local/share") / "espace"
        espace.mkdir(parents=True, exist_ok=True)
        connecteurs = any(a.connecteur for a in equipe)
        try:
            self.processus = subprocess.Popen(
                commande(reglages, session, equipe),
                cwd=espace,
                env={
                    **os.environ,
                    "PATH": f"{config.RACINE / 'bin'}:{os.environ['PATH']}",
                    # Sinon un agent peut partir en arrière-plan, et sa réponse ne serait jamais lue.
                    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
                    "ENABLE_CLAUDEAI_MCP_SERVERS": "true" if connecteurs else "false",
                },
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as e:
            raise ErreurClaude(f"claude ne se lance pas : {e}") from None

    def fermer(self):
        self.processus.terminate()
        self.processus.wait()
        self.processus.stdout.close()
        try:
            self.processus.stdin.close()
        except BrokenPipeError:
            pass

    def _envoyer(self, message):
        try:
            self.processus.stdin.write(json.dumps(message).encode() + b"\n")
            self.processus.stdin.flush()
        except BrokenPipeError:
            raise ErreurClaude("claude s'est arrêté") from None

    def _messages(self, arret):
        """Messages reçus, sans jamais rester bloqué si un arrêt est demandé."""
        while not arret.is_set():
            if time.monotonic() > self.echeance:
                raise ErreurClaude("délai dépassé")
            if not select.select([self.processus.stdout], [], [], 0.1)[0]:
                continue
            lu = os.read(self.processus.stdout.fileno(), 65536)
            if not lu:
                raise ErreurClaude("claude s'est arrêté")
            *completes, self.tampon = (self.tampon + lu).split(b"\n")
            for ligne in completes:
                try:
                    yield json.loads(ligne)
                except ValueError:
                    pass

    def demander(self, demande, arret, texte, occupe=lambda: None, confirmer=lambda *_: "Refusé."):
        """Pose une question et passe chaque bout de réponse à `texte`.

        `occupe()` est appelé quand un agent ou une recherche web commence. `confirmer(outil, entree, lus)` rend
        None pour accepter une action d'écriture, ou la raison du refus.
        """
        self.echeance = time.monotonic() + self.delai_max
        if self.en_cours:
            for m in self._messages(arret):
                if m.get("type") == "result":
                    break
                if m.get("type") == "control_request":
                    self._autoriser(m, lambda *_: "L'utilisateur a interrompu.")
        self.en_cours = True
        self._envoyer({"type": "user", "message": {"role": "user", "content": dater(demande)}})
        deja_parle = False
        for m in self._messages(arret):
            genre = m.get("type")
            if genre == "result":
                self.en_cours = False
                if m.get("is_error"):
                    raise ErreurClaude(str(m.get("result") or m.get("errors") or "erreur inconnue"))
                self.session = m["session_id"]
                return
            if genre == "control_request":
                self._autoriser(m, confirmer)
            elif genre == "user":
                self._noter(m)
            elif genre == "stream_event" and not m.get("parent_tool_use_id"):
                e = m["event"]
                if e["type"] == "content_block_start":
                    bloc = e["content_block"]
                    if bloc["type"] == "text" and deja_parle:
                        texte("\n")
                    elif bloc["type"] == "tool_use" and bloc["name"] in ("Agent", "Task", "WebSearch"):
                        occupe()
                elif e.get("delta", {}).get("type") == "text_delta":
                    deja_parle = True
                    texte(e["delta"]["text"])

    def interrompre(self):
        """Arrête la réponse en cours sans perdre la conversation."""
        if self.en_cours:
            self._envoyer({"type": "control_request", "request_id": "arret", "request": {"subtype": "interrupt"}})

    def _autoriser(self, message, confirmer):
        demande = message["request"]
        if demande.get("subtype") != "can_use_tool":
            return
        debut = time.monotonic()
        outil, entree = demande["tool_name"], demande["input"]
        sensible = outil in self.ecriture or (outil == "Bash" and entree.get("command", "").startswith("pc agent "))
        raison = confirmer(outil, entree, self.lus) if sensible else "Cette action n'est pas autorisée."
        self.echeance += time.monotonic() - debut  # le temps de réponse de l'utilisateur ne compte pas
        reponse = {"behavior": "deny", "message": raison} if raison else {"behavior": "allow", "updatedInput": entree}
        self._envoyer(
            {"type": "control_response", "response": {"subtype": "success", "request_id": message["request_id"], "response": reponse}}
        )

    def _noter(self, message):
        contenu = message["message"]["content"]
        for bloc in contenu if isinstance(contenu, list) else []:
            if bloc.get("type") == "tool_result":
                c = bloc.get("content")
                self.lus += [c] if isinstance(c, str) else [b["text"] for b in c or [] if b.get("type") == "text"]
