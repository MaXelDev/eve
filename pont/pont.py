"""Pont entre l'appli Ève et Claude Code, dans Termux. N'écoute que sur 127.0.0.1, avec un jeton.

L'appli envoie ce qu'elle a entendu (POST /demande) et reçoit, ligne par ligne en JSON :
  {"etat": "reflexion|confirmation|reponse"}   pour le réacteur
  {"dire": "phrase"}                             à lire à voix haute, dans l'ordre
  {"id": "…", "ecouter": "question"}             dire la question, écouter, puis POST /reponse {"id", "texte"}
  {"id": "…", "action": ["volume", "30"]}        exécuter, puis POST /reponse {"id", "texte": résultat}
  {"fin": true, "terminer": false}               réponse finie ; terminer = la conversation s'arrête
"""
import json
import os
import queue
import random
import re
import secrets
import shlex
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eve import cerveau, config, confirmation, session  # noqa: E402
from eve.voix import Decoupeur, nettoyer  # noqa: E402

PORT = 8765
REPOS = 300  # secondes sans demande avant d'arrêter Claude
ETAT = config.dossier("XDG_STATE_HOME", ".local/state")
VERROU_MEMOIRE = threading.Lock()
MEMOIRE = config.dossier("XDG_CONFIG_HOME", ".config") / "memoire.md"
EXCUSE = "Désolée, je n'arrive pas à joindre Claude."
CHERCHE = ("Je regarde.", "Voyons ça.", "Une seconde.", "Je vérifie.")
PATIENCE = ("Ça arrive.", "Encore un petit instant.", "J'y suis presque.")
ACCORD = ("Je le fais ?", "J'y vais ?", "C'est bon pour toi ?")
ADIEUX = ("Avec plaisir. À plus !", "De rien, à plus tard !", "Ça marche, à plus !")
SENSIBLE = re.compile(r"tel (appeler|sms) ")
# Faites par Shizuku (rish) quand il est disponible, sinon par l'appli, qui ouvre le réglage.
SYSTEME = {
    "wifi": "svc wifi {}able",
    "bluetooth": "svc bluetooth {}able",
    "donnees": "svc data {}able",
    "avion": "cmd connectivity airplane-mode {}able",
}
RISH = Path.home() / ".local/bin/rish"

_commande = cerveau.commande


def commande(reglages, identifiant, equipe):
    """Celle du PC, avec `tel` à la place de `pc`, et un « oui » à voix haute avant un appel ou un SMS."""
    c = _commande(reglages, identifiant, equipe)
    i = c.index("--settings") + 1
    r = json.loads(c[i])
    r["permissions"] = {"ask": ["Bash(tel appeler *)", "Bash(tel sms *)"]}
    c[i] = json.dumps(r)
    return ["Bash(tel *)" if x == "Bash(pc *)" else x for x in c]


cerveau.commande = commande


class Cerveau(cerveau.Cerveau):
    def _autoriser(self, message, confirmer):
        demande = message["request"]
        if demande.get("subtype") != "can_use_tool":
            return
        debut = time.monotonic()
        outil, entree = demande["tool_name"], demande["input"]
        sensible = outil in self.ecriture or (outil == "Bash" and SENSIBLE.match(entree.get("command", "")))
        raison = confirmer(outil, entree, self.lus) if sensible else "Cette action n'est pas autorisée."
        self.echeance += time.monotonic() - debut  # le temps de réponse de l'utilisateur ne compte pas
        reponse = {"behavior": "deny", "message": raison} if raison else {"behavior": "allow", "updatedInput": entree}
        self._envoyer({"type": "control_response", "response": {"subtype": "success", "request_id": message["request_id"], "response": reponse}})


class Echange:
    """Une demande en cours : ses événements partent vers l'appli, les réponses de l'appli reviennent ici."""

    def __init__(self):
        self.sortie = queue.Queue()
        self.attentes = {}
        self.arret = threading.Event()

    def envoyer(self, **evenement):
        self.sortie.put(evenement)

    def demander_appli(self, delai=60, **evenement):
        """Envoie une action ou une question à l'appli et attend sa réponse (None sans réponse)."""
        cle = secrets.token_hex(4)
        self.attentes[cle] = boite = queue.Queue()
        self.envoyer(id=cle, **evenement)
        try:
            return boite.get(timeout=delai)
        except queue.Empty:
            return None
        finally:
            self.attentes.pop(cle, None)


def annonce_tel(commande_tel):
    try:
        _, action, qui, *texte = shlex.split(commande_tel)
    except ValueError:
        return "Je lance une commande que je n'arrive pas à lire"
    return f"J'appelle {qui}" if action == "appeler" else f"J'envoie un SMS à {qui} : « {' '.join(texte)[:200]} »"


def demander_accord(ech, outil, entree, lus):
    """Annonce l'action et attend un oui. Rend None si c'est accepté, sinon la raison du refus (même règles que le PC)."""
    if outil == "Bash":
        question = annonce_tel(entree.get("command", ""))
    else:
        if raison := confirmation.refus(outil, entree):
            return raison
        question = confirmation.decrire(outil, entree, lus)
    ech.envoyer(etat="confirmation")
    accord, reponse = None, None
    for phrase in (f"{question}. {random.choice(ACCORD)}", "J'ai pas bien saisi. Je le fais, oui ou non ?"):
        reponse = ech.demander_appli(ecouter=phrase)
        accord = confirmation.comprendre(reponse or "")
        if accord is not None or ech.arret.is_set():
            break
    ech.envoyer(etat="reflexion")
    if accord:
        return None
    if not reponse:
        return "L'utilisateur n'a pas confirmé. Ne réessaie pas."
    return (
        f"Non effectué. L'utilisateur a répondu : « {reponse} ». S'il corrige un détail, refais la même action corrigée : "
        "elle lui sera de nouveau annoncée. Sinon, ne réessaie pas."
    )


def memoire(action, fait):
    """`tel retenir` et `tel oublier`, gérés ici : la mémoire est lue par Claude à chaque conversation."""
    mots = fait.lower().split()
    if not mots:
        return "Précise quoi."  # sans mot, « oublier » effacerait tout
    with VERROU_MEMOIRE:
        MEMOIRE.parent.mkdir(parents=True, exist_ok=True)
        lignes = MEMOIRE.read_text().splitlines() if MEMOIRE.exists() else []
        if action == "retenir":
            MEMOIRE.write_text("\n".join([*lignes, f"- {fait}"]) + "\n")
            return "Retenu."
        gardees = [ligne for ligne in lignes if not all(m in ligne.lower() for m in mots)]
        MEMOIRE.write_text("\n".join(gardees) + ("\n" if gardees else ""))
        return f"{len(lignes) - len(gardees)} fait(s) oublié(s)."


class Pont:
    def __init__(self, reglages):
        self.reglages = reglages
        self.cerveau = None
        self.echange = None
        self.verrou = threading.Lock()
        self.verrou_cerveau = threading.Lock()
        self.dernier = time.monotonic()
        self.sans_shizuku = 0.0
        threading.Thread(target=self.surveiller, daemon=True).start()

    def prechauffer(self):
        with self.verrou_cerveau:
            try:
                self.obtenir_cerveau()
            except cerveau.ErreurClaude as e:
                print("claude :", e, file=sys.stderr, flush=True)

    def surveiller(self):
        """Arrête Claude après quelques minutes sans demande : rien ne tourne au repos."""
        while True:
            time.sleep(30)
            with self.verrou_cerveau:
                if self.cerveau and self.echange is None and time.monotonic() - self.dernier > REPOS:
                    self.cerveau.fermer()
                    self.cerveau = None

    def obtenir_cerveau(self, nouveau=False):
        self.dernier = time.monotonic()
        if nouveau or self.cerveau is None or self.cerveau.processus.poll() is not None:
            if self.cerveau:
                self.cerveau.fermer()
            ancienne = None if nouveau else session.lire(self.reglages["conversation"]["expiration"])
            self.cerveau = Cerveau(self.reglages["claude"], ancienne, self.reglages["agents"]["desactives"])
        return self.cerveau

    def action(self, args):
        """Une commande `tel` : rendue par Shizuku, la mémoire, ou l'appli."""
        if args[:1] in (["retenir"], ["oublier"]) and len(args) == 2:
            return memoire(*args)
        if len(args) == 2 and args[0] in SYSTEME and args[1] in ("on", "off") and RISH.exists() and time.monotonic() > self.sans_shizuku:
            try:
                r = subprocess.run([str(RISH), "-c", SYSTEME[args[0]].format("en" if args[1] == "on" else "dis")], capture_output=True, text=True, timeout=4)
                if r.returncode == 0:
                    return "C'est fait."
            except subprocess.TimeoutExpired:
                pass
            self.sans_shizuku = time.monotonic() + 600  # Shizuku arrêté (après un redémarrage) : l'appli ouvrira le réglage
        ech = self.echange
        if ech is None:
            return "Ève n'est pas ouverte sur le téléphone."
        return ech.demander_appli(action=args, delai=30) or "Le téléphone n'a pas répondu."

    def traiter(self, ech, demande):
        if session.veut_recommencer(demande):
            session.oublier()
            self.obtenir_cerveau(nouveau=True)
            ech.envoyer(dire="D'accord, on repart de zéro.")
            return False
        if fin := session.adieu(demande):
            if fin != "chut":
                ech.envoyer(dire="OK, on laisse tomber." if fin == "abandon" else "Bonne nuit, à demain !" if "nuit" in demande.lower() else random.choice(ADIEUX))
            return True
        ech.envoyer(etat="reflexion")
        recu, dernier = [], [time.monotonic()]
        fini = threading.Event()

        def patience():
            delai, phrases = 3.0, iter((random.choice(CHERCHE), *PATIENCE))
            while not fini.wait(0.1):
                if time.monotonic() - dernier[0] > delai and not ech.attentes:
                    if (phrase := next(phrases, None)) is None:
                        return
                    ech.envoyer(dire=phrase)
                    dernier[0], delai = time.monotonic(), 11.0

        threading.Thread(target=patience, daemon=True).start()

        def essayer(c):
            decoupeur = Decoupeur()

            def texte(bout):
                if not recu:
                    ech.envoyer(etat="reponse")
                recu.append(bout)
                dernier[0] = time.monotonic()
                for phrase in decoupeur.ajouter(bout):
                    ech.envoyer(dire=nettoyer(phrase))

            def occupe():
                for phrase in decoupeur.fin() or ([] if recu else [random.choice(CHERCHE)]):
                    ech.envoyer(dire=nettoyer(phrase))
                dernier[0] = time.monotonic() + 8  # pas de « ça arrive » juste après « je regarde »

            def accord(*a):
                try:
                    return demander_accord(ech, *a)
                finally:
                    dernier[0] = time.monotonic()

            c.demander(demande, ech.arret, texte, occupe, accord)
            for phrase in decoupeur.fin():
                ech.envoyer(dire=nettoyer(phrase))

        try:
            try:
                with self.verrou_cerveau:
                    c = self.obtenir_cerveau()
                essayer(c)
            except cerveau.ErreurClaude:
                if recu or ech.arret.is_set():
                    raise
                with self.verrou_cerveau:
                    c = self.obtenir_cerveau(nouveau=True)
                essayer(c)  # session expirée ou claude arrêté : on recommence
            if c.session:
                session.ecrire(c.session)
        except cerveau.ErreurClaude as e:
            print("claude :", e, file=sys.stderr, flush=True)
            if not ech.arret.is_set():
                ech.envoyer(dire=EXCUSE)
        finally:
            fini.set()
        return False


def serveur(pont, fichier, port=PORT):
    """`fichier` contient le jeton : relu à chaque requête, car l'appli peut le changer en relançant le pont."""
    class Requete(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *_):
            pass

        def repondre(self, code, corps):
            donnees = json.dumps(corps, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(donnees)))
            self.end_headers()
            self.wfile.write(donnees)

        def do_POST(self):
            jeton = fichier.read_text().strip()
            if not jeton or not secrets.compare_digest(self.headers.get("X-Eve", "").encode(errors="replace"), jeton.encode()):
                return self.repondre(403, {"erreur": "jeton"})
            try:
                corps = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self.repondre(400, {"erreur": "json"})
            if not isinstance(corps, dict) or not isinstance(corps.get("args", []), list):
                return self.repondre(400, {"erreur": "format"})
            chemin = self.path
            if chemin == "/etat":
                # L'appli s'ouvre : Claude démarre pendant que l'utilisateur parle.
                threading.Thread(target=pont.prechauffer, daemon=True).start()
                return self.repondre(200, {"pret": True})
            if chemin == "/reponse":
                ech = pont.echange
                boite = ech and ech.attentes.get(corps.get("id"))
                if boite:
                    boite.put(corps.get("texte") or "")
                return self.repondre(200, {"ok": bool(boite)})
            if chemin == "/action":
                return self.repondre(200, {"resultat": pont.action([str(a) for a in corps.get("args", [])])})
            if chemin == "/interrompre":
                if ech := pont.echange:
                    ech.arret.set()
                    for boite in list(ech.attentes.values()):
                        boite.put("")  # une question ou une action en attente ne bloque pas l'arrêt
                    if pont.cerveau:
                        pont.cerveau.interrompre()
                return self.repondre(200, {"ok": True})
            if chemin == "/demande":
                texte = str(corps.get("texte") or "").strip()
                return self.demande(texte) if texte else self.repondre(400, {"erreur": "vide"})
            return self.repondre(404, {"erreur": "inconnu"})

        def demande(self, texte):
            if not pont.verrou.acquire(blocking=False):
                return self.repondre(409, {"erreur": "occupé"})
            ech = pont.echange = Echange()
            pont.dernier = time.monotonic()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()

                def lancer():
                    try:
                        terminer = pont.traiter(ech, texte)
                    except Exception as e:  # le pont ne doit jamais rester muet
                        print("erreur :", repr(e), file=sys.stderr, flush=True)
                        ech.envoyer(dire=EXCUSE)
                        terminer = False
                    ech.envoyer(fin=True, terminer=terminer)

                threading.Thread(target=lancer, daemon=True).start()
                while True:
                    try:
                        evenement = ech.sortie.get(timeout=15)
                    except queue.Empty:
                        evenement = {"attente": True}  # garde la connexion vivante
                    self.wfile.write(json.dumps(evenement, ensure_ascii=False).encode() + b"\n")
                    self.wfile.flush()
                    if evenement.get("fin"):
                        break
            except OSError:  # l'appli s'est fermée : on arrête la réponse
                ech.arret.set()
                if pont.cerveau:
                    pont.cerveau.interrompre()
            finally:
                pont.echange = None
                pont.verrou.release()

    return ThreadingHTTPServer(("127.0.0.1", port), Requete)


def main():
    """pont.py [JETON] : le jeton vient de l'appli ; sans lui, celui déjà enregistré."""
    ETAT.mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    fichier = ETAT / "jeton"
    if sys.argv[1:] and sys.argv[1]:
        fichier.write_text(sys.argv[1])
    elif not fichier.exists() or not fichier.read_text().strip():
        fichier.write_text(secrets.token_urlsafe(24))
    (ETAT / "port").write_text(str(PORT))
    try:
        s = serveur(Pont(config.charger()), fichier)
    except OSError:
        sys.exit("pont déjà lancé")
    (ETAT / "pid").write_text(str(os.getpid()))
    print("pont prêt", flush=True)
    s.serve_forever()


if __name__ == "__main__":
    main()
