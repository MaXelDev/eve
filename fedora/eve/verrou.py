"""Une seule instance à la fois : un deuxième lancement prévient la première avec SIGUSR1."""
import fcntl
import os
import signal
from pathlib import Path


def prendre(chemin=None):
    """Renvoie le fichier verrouillé (à garder ouvert), ou None si une instance tourne déjà.

    Installer le gestionnaire SIGUSR1 avant l'appel : sans lui, ce signal tue le processus.
    """
    chemin = chemin or Path(os.environ["XDG_RUNTIME_DIR"]) / "eve.lock"
    fichier = open(chemin, "a+")
    try:
        fcntl.flock(fichier, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        # Le noyau libère le verrou à la mort du processus : le PID lu est donc vivant.
        fichier.seek(0)
        pid = fichier.read().strip()
        fichier.close()
        if pid:
            os.kill(int(pid), signal.SIGUSR1)
        return None
    fichier.truncate(0)
    fichier.write(str(os.getpid()))
    fichier.flush()
    return fichier
