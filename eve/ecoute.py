"""Enregistre une phrase au micro et s'arrête seul au silence.

Essai : .venv/bin/python -m eve.ecoute sortie.wav
"""
import select
import signal
import subprocess
import sys
import threading
import wave
from collections import deque

import webrtcvad

from eve import config, verrou

TAUX = 16000
TRAME_S = 0.02
TRAME = int(TAUX * TRAME_S) * 2  # octets : 16 bits mono
DEBUT = 10  # la parole commence quand 8 des 10 dernières trames sont vocales
DEBUT_MIN = 8
AVANT = 15  # trames gardées avant la parole, pour ne pas couper la première syllabe
MICRO = ["pw-record", "--raw", "--rate", str(TAUX), "--channels", "1", "--format", "s16", "--latency", "20ms", "-"]


def trames_micro(arret):
    """Donne les trames du micro jusqu'à l'arrêt. Le micro est toujours refermé."""
    micro = subprocess.Popen(MICRO, stdout=subprocess.PIPE, bufsize=0)
    tampon = b""
    try:
        while not arret.is_set():
            # Délai court : un micro muet ne doit pas bloquer l'arrêt demandé.
            if not select.select([micro.stdout], [], [], 0.1)[0]:
                continue
            lu = micro.stdout.read(4096)
            if not lu:
                raise RuntimeError("le micro s'est arrêté (pw-record)")
            tampon += lu
            while len(tampon) >= TRAME:
                yield tampon[:TRAME]
                tampon = tampon[TRAME:]
    finally:
        micro.terminate()
        micro.wait()
        micro.stdout.close()


def enregistrer(trames, est_parole, silence, attente, duree_max):
    """Renvoie l'audio de la phrase, ou None si personne n'a parlé."""
    recentes = deque(maxlen=DEBUT)
    avant = deque(maxlen=AVANT)
    phrase = []
    muettes = 0
    for n, trame in enumerate(trames, 1):
        parole = est_parole(trame)
        if not phrase:
            recentes.append(parole)
            avant.append(trame)
            if sum(recentes) >= DEBUT_MIN:
                phrase = list(avant)
            elif n * TRAME_S >= attente:
                return None
            continue
        phrase.append(trame)
        muettes = 0 if parole else muettes + 1
        if muettes * TRAME_S >= silence or len(phrase) * TRAME_S >= duree_max:
            break
    return b"".join(phrase) or None


def ecouter(reglages, arret, au_fil=lambda trame: None):
    """Écoute une phrase ; `au_fil` reçoit chaque trame dès qu'elle arrive."""
    vad = webrtcvad.Vad(reglages["sensibilite"])
    trames = trames_micro(arret)

    def est_parole(trame):
        au_fil(trame)
        return vad.is_speech(trame, TAUX)

    try:
        return enregistrer(
            trames,
            est_parole,
            reglages["silence"],
            reglages["attente"],
            reglages["duree_max"],
        )
    finally:
        trames.close()


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage : python -m eve.ecoute sortie.wav")
    arret = threading.Event()
    signal.signal(signal.SIGUSR1, lambda *_: arret.set())
    garde = verrou.prendre()
    if garde is None:
        print("Déjà en écoute : arrêt demandé.")
        return
    print("Parle…", flush=True)
    audio = ecouter(config.charger()["ecoute"], arret)
    if audio is None:
        print("Rien entendu.")
        return
    with wave.open(sys.argv[1], "wb") as f:
        f.setparams((1, 2, TAUX, 0, "NONE", ""))
        f.writeframes(audio)
    print(f"{len(audio) / 2 / TAUX:.1f} s enregistrées dans {sys.argv[1]}")


if __name__ == "__main__":
    main()
