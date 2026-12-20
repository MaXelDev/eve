"""Point d'entrée : écoute, réfléchit, répond, puis réécoute quelques secondes."""
import logging
import logging.handlers
import os
import random
import signal
import sys
import threading
import time

from eve import config, confirmation, ecoute, session, verrou, voix as parole
from eve.cerveau import Cerveau, ErreurClaude
from eve.retour import Retour
from eve.transcription import Transcripteur

log = logging.getLogger("eve")
EXCUSE = "Désolé, je n'arrive pas à joindre Claude."
CHERCHE = ("Je regarde.", "Voyons ça.", "Attends, je regarde.", "Une seconde.", "Je vérifie.")
PATIENCE = ("Ça arrive.", "Encore un petit instant.", "J'y suis presque.", "C'est un peu long, mais j'y travaille.")
ACCORD = ("Je le fais ?", "J'y vais ?", "C'est bon pour toi ?")
ADIEUX = ("Avec plaisir. À plus !", "De rien, à plus tard !", "Ça marche, à plus !")


def preparer_log():
    dossier = config.dossier("XDG_STATE_HOME", ".local/state")
    os.umask(0o077)  # le log et la session contiennent ce qui est dit
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = logging.handlers.RotatingFileHandler(dossier / "eve.log", maxBytes=500_000, backupCount=1)
    fichier.addFilter(lambda ligne: ligne.name == "eve" or ligne.levelno >= logging.WARNING)  # sans le bavardage des modèles
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[fichier])


def entendre(reglages, arret, attente, retour, etat="ecoute", suite=False):
    """(texte, second avis) de la phrase, ou None si personne n'a parlé."""
    retour.etat(etat)
    retour.bip(880, 0.35 if suite else 1.0)  # plus discret au milieu d'une conversation
    for _ in range(2):  # un bruit pris pour de la parole ne met pas fin à la conversation
        transcripteur = Transcripteur(reglages["transcription"])

        def au_fil(trame, parole):
            transcripteur.ajouter(trame, parole)
            retour.micro(trame)

        audio = ecoute.ecouter({**reglages["ecoute"], "attente": attente}, arret, au_fil, transcripteur.pause, transcripteur.en_suspens)
        if audio:
            retour.etat("reflexion")
        debut = time.monotonic()
        texte, avis = transcripteur.fin()
        log.info("transcription en %.2f s après la phrase : %r, second avis %r", time.monotonic() - debut, texte, avis)
        if not audio or arret.is_set() and not texte:
            return None
        if texte or avis:
            return texte or avis, avis
        retour.etat(etat)
    return None


def demander_accord(voix, reglages, arret, retour, outil, entree, lus):
    """Annonce l'action et attend un oui. Rend None si c'est accepté, sinon la raison du refus."""
    if raison := confirmation.refus(outil, entree):
        return raison
    question = f"{confirmation.decrire(outil, entree, lus)}. {random.choice(ACCORD)}"
    accord, reponse = None, None
    retour.etat("confirmation")
    for phrase in (question, "J'ai pas bien saisi. Je le fais, oui ou non ?"):
        voix.dire(phrase)
        voix.attendre()
        if arret.is_set():
            break
        reponse = entendre(reglages, arret, reglages["ecoute"]["attente"], retour, "confirmation", suite=True)
        arret.clear()  # un appui pendant l'écoute termine la phrase, sans tout annuler
        accord = confirmation.comprendre(*reponse or ())
        if accord is not None:
            break
    if not arret.is_set():
        retour.etat("reflexion")
    log.info("confirmation %s : %s -> %s (%r)", outil, question, accord, reponse)
    if accord:
        return None
    if not reponse:
        return "L'utilisateur n'a pas confirmé. Ne réessaie pas."
    return (
        f"Non effectué. L'utilisateur a répondu : « {reponse[0]} ». S'il corrige un détail, refais la même action corrigée : "
        "elle lui sera de nouveau annoncée. Sinon, ne réessaie pas."
    )


class Patience(threading.Thread):
    """Meuble les longs silences, comme quelqu'un qui cherche."""

    def __init__(self, dire, premier=3.0, ensuite=11.0):
        super().__init__(daemon=True)
        self.dire, self.premier, self.ensuite = dire, premier, ensuite
        self.fini = threading.Event()
        self.pause = False
        self.actif()
        self.start()

    def actif(self):
        self.depuis = time.monotonic()

    def run(self):
        delai, phrases = self.premier, iter((random.choice(CHERCHE), *PATIENCE))
        while not self.fini.wait(0.1):
            if not self.pause and time.monotonic() - self.depuis > delai:
                if (phrase := next(phrases, None)) is None:
                    return
                self.dire(phrase)
                self.actif()
                delai = self.ensuite

    def terminer(self):
        self.fini.set()
        self.join()


def repondre(demande, avis, cerveau, reglages, arret, retour):
    """Pose la demande à Claude et lit la réponse pendant qu'elle arrive. Rend le cerveau à garder."""
    debut = time.monotonic()
    voix = parole.Voix(reglages["voix"], arret, retour.voix)
    recu = []
    retour.etat("reflexion")
    patience = Patience(voix.dire)
    if avis:
        demande = f"{demande}\n[autre transcription de la même phrase : {avis}]"

    def essayer(c):
        decoupeur = parole.Decoupeur()

        def texte(bout):
            if not recu:
                log.info("premier texte de Claude après %.2f s", time.monotonic() - debut)
            recu.append(bout)
            patience.actif()
            for phrase in decoupeur.ajouter(bout):
                voix.dire(phrase)

        def occupe():
            for phrase in decoupeur.fin() or ([] if recu else [random.choice(CHERCHE)]):
                voix.dire(phrase)
                patience.premier = patience.ensuite
            patience.actif()

        def accord(*action):
            patience.pause = True
            try:
                return demander_accord(voix, reglages, arret, retour, *action)
            finally:
                patience.actif()
                patience.pause = False

        c.demander(demande, arret, texte, occupe, accord)
        for phrase in decoupeur.fin():
            voix.dire(phrase)

    try:
        try:
            essayer(cerveau)
        except ErreurClaude:
            if not cerveau.session or recu:
                raise
            log.warning("reprise impossible, nouvelle conversation")
            cerveau.fermer()
            cerveau = nouveau_cerveau(reglages, None)
            essayer(cerveau)
        if cerveau.session:
            session.ecrire(cerveau.session)
    except ErreurClaude as e:
        log.error("claude : %s", e)
        recu.append(EXCUSE)
        voix.dire(recu[-1])
    finally:
        patience.terminer()
    if not arret.is_set():
        retour.etat("reponse")
    voix.finir()
    if voix.premier_son:
        log.info("premier mot après %.2f s", voix.premier_son - debut)
    log.info("réponse en %.2f s : %r", time.monotonic() - debut, "".join(recu))
    return cerveau


def dire(phrase, reglages, arret, retour):
    voix = parole.Voix(reglages["voix"], arret, retour.voix)
    voix.dire(phrase)
    voix.finir()


def nouveau_cerveau(reglages, identifiant):
    return Cerveau(reglages["claude"], identifiant, reglages["agents"]["desactives"])


def converser(reglages, arret):
    attente = reglages["ecoute"]["attente"]
    retour = Retour(reglages["retour"])
    parole.preparer(reglages["voix"])
    # Lancés avant l'écoute : claude et la voix démarrent pendant que l'utilisateur parle.
    try:
        cerveau = nouveau_cerveau(reglages, session.lire(reglages["conversation"]["expiration"]))
    except ErreurClaude as e:
        log.error("claude : %s", e)
        dire(EXCUSE, reglages, arret, retour)
        retour.fermer()
        return
    suite = False
    try:
        while attente > 0:
            print("Parle…", flush=True)
            entendu = entendre(reglages, arret, attente, retour, suite=suite)
            if entendu is None:
                print("Rien entendu.")
                return
            demande, avis = entendu
            # Le 2e appui a terminé la phrase : il ne doit pas annuler la réponse.
            arret.clear()
            print(f"> {demande}", flush=True)
            if session.veut_recommencer(demande):
                session.oublier()
                cerveau.fermer()
                cerveau = nouveau_cerveau(reglages, None)
                dire("D'accord, on repart de zéro.", reglages, arret, retour)
            elif fin := session.adieu(demande):
                if fin != "chut":
                    retour.etat("reponse")
                    mot = "OK, on laisse tomber." if fin == "abandon" else "Bonne nuit, à demain !" if "nuit" in demande.lower() else random.choice(ADIEUX)
                    dire(mot, reglages, arret, retour)
                return
            else:
                cerveau = repondre(demande, avis, cerveau, reglages, arret, retour)
            suite, attente = True, reglages["conversation"]["suite"]
            if arret.is_set():
                # Appui pendant la réponse : elle se tait et réécoute, comme quand on coupe la parole à quelqu'un.
                arret.clear()
                cerveau.interrompre()
                attente = reglages["ecoute"]["attente"]
    finally:
        cerveau.fermer()
        retour.fermer()


def main():
    arret = threading.Event()
    # Dans un fil à part : un signal reçu pendant arret.clear() bloquerait sinon sur son verrou.
    signal.signal(signal.SIGUSR1, lambda *_: threading.Thread(target=arret.set).start())
    garde = verrou.prendre()
    if garde is None:
        return
    preparer_log()
    try:
        converser(config.charger(), arret)
    except Exception:
        log.exception("erreur")
        sys.exit("Erreur : voir ~/.local/state/eve/eve.log")


if __name__ == "__main__":
    main()
