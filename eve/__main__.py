"""Point d'entrée : écoute, réfléchit, répond, puis réécoute quelques secondes."""
import logging
import logging.handlers
import os
import signal
import sys
import threading
import time

from eve import config, confirmation, ecoute, session, verrou
from eve.cerveau import Cerveau, ErreurClaude
from eve.retour import Retour
from eve.transcription import Transcripteur
from eve.voix import Decoupeur, Voix

log = logging.getLogger("eve")
EXCUSE = "Désolé, je n'arrive pas à joindre Claude."


def preparer_log():
    dossier = config.dossier("XDG_STATE_HOME", ".local/state")
    os.umask(0o077)  # le log et la session contiennent ce qui est dit
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = logging.handlers.RotatingFileHandler(dossier / "eve.log", maxBytes=500_000, backupCount=1)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[fichier])


def entendre(reglages, arret, attente, retour, question=""):
    """Texte de la phrase, ou None si personne n'a parlé."""
    if question:
        retour.etat("confirmation", "Confirmation", question)
    else:
        retour.etat("ecoute", "Je t'écoute")
    retour.bip(880)
    transcripteur = Transcripteur(reglages["transcription"])

    def au_fil(trame):
        transcripteur.ajouter(trame)
        retour.micro(trame)

    audio = ecoute.ecouter({**reglages["ecoute"], "attente": attente}, arret, au_fil)
    retour.bip(440)
    debut = time.monotonic()
    texte = transcripteur.fin()
    log.info("transcription en %.2f s après la phrase : %r", time.monotonic() - debut, texte)
    return texte or None if audio else None


def demander_accord(voix, reglages, arret, retour, outil, entree, lus):
    """Annonce l'action et attend un oui. Rend None si c'est accepté, sinon la raison du refus."""
    if raison := confirmation.refus(outil, entree):
        return raison
    question = f"{confirmation.decrire(outil, entree, lus)}. Je le fais ?"
    accord = None
    retour.etat("confirmation", "Confirmation", question)
    for phrase in (question, "Je n'ai pas compris. Oui ou non ?"):
        voix.dire(phrase)
        voix.attendre()
        if arret.is_set():
            break
        reponse = entendre(reglages, arret, reglages["ecoute"]["attente"], retour, question)
        arret.clear()  # un appui pendant l'écoute termine la phrase, sans tout annuler
        accord = confirmation.comprendre(reponse)
        if accord is not None:
            break
    if not arret.is_set():
        retour.etat("reflexion", "Je réfléchis")
    log.info("confirmation %s : %s -> %s", outil, question, accord)
    return None if accord else "L'utilisateur n'a pas confirmé. Ne réessaie pas."


def repondre(demande, cerveau, reglages, arret, retour):
    """Pose la demande à Claude et lit la réponse pendant qu'elle arrive. Rend le cerveau à garder."""
    debut = time.monotonic()
    voix = Voix(reglages["voix"], arret, retour.voix)
    recu = []
    retour.etat("reflexion", "Je réfléchis", demande)

    def essayer(c):
        decoupeur = Decoupeur()

        def texte(bout):
            recu.append(bout)
            for phrase in decoupeur.ajouter(bout):
                voix.dire(phrase)

        def occupe():
            for phrase in decoupeur.fin() or ([] if recu else ["Je regarde."]):
                voix.dire(phrase)

        c.demander(demande, arret, texte, occupe, lambda *action: demander_accord(voix, reglages, arret, retour, *action))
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
    if not arret.is_set():
        retour.etat("reponse", "EVE", "".join(recu))
    voix.finir()
    if voix.premier_son:
        log.info("premier mot après %.2f s", voix.premier_son - debut)
    log.info("réponse en %.2f s : %r", time.monotonic() - debut, "".join(recu))
    return cerveau


def nouveau_cerveau(reglages, identifiant):
    return Cerveau(reglages["claude"], identifiant, reglages["agents"]["desactives"])


def converser(reglages, arret):
    attente = reglages["ecoute"]["attente"]
    retour = Retour(reglages["retour"])
    # Lancé avant l'écoute : claude démarre pendant que l'utilisateur parle.
    try:
        cerveau = nouveau_cerveau(reglages, session.lire(reglages["conversation"]["expiration"]))
    except ErreurClaude as e:
        log.error("claude : %s", e)
        voix = Voix(reglages["voix"], arret, retour.voix)
        voix.dire(EXCUSE)
        voix.finir()
        retour.fermer()
        return
    try:
        while attente > 0:
            print("Parle…", flush=True)
            demande = entendre(reglages, arret, attente, retour)
            if demande is None:
                print("Rien entendu.")
                return
            # Le 2e appui a terminé la phrase : il ne doit pas annuler la réponse.
            arret.clear()
            print(f"> {demande}", flush=True)
            if session.veut_recommencer(demande):
                session.oublier()
                cerveau.fermer()
                cerveau = nouveau_cerveau(reglages, None)
                voix = Voix(reglages["voix"], arret, retour.voix)
                voix.dire("D'accord, on repart de zéro.")
                voix.finir()
            else:
                cerveau = repondre(demande, cerveau, reglages, arret, retour)
            if arret.is_set():
                return
            attente = reglages["conversation"]["suite"]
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
