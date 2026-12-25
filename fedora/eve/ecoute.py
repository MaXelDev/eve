"""Enregistre une phrase au micro et s'arrête seul au silence.

Essai : .venv/bin/python -m eve.ecoute sortie.wav
"""
import bisect
import math
import select
import signal
import subprocess
import sys
import threading
import wave
from array import array
from collections import deque

import webrtcvad

from eve import config, verrou

TAUX = 16000
TRAME_S = 0.02
TRAME = int(TAUX * TRAME_S) * 2  # octets : 16 bits mono
DEBUT = 10  # la parole commence quand 8 des 10 dernières trames sont vocales
DEBUT_MIN = 8
AVANT = 25  # trames gardées avant la parole, pour ne pas couper la première syllabe
LOIN = 0.4  # sous cette part du niveau de la voix, un son vient d'ailleurs : télé, conversation à côté
PAUSE = 15  # trames muettes après lesquelles on prévient qu'une pause commence
MICRO = ["pw-record", "--raw", "--rate", str(TAUX), "--channels", "1", "--format", "s16", "--latency", "20ms", "-"]


def trames_micro(arret):
    """Donne les trames du micro jusqu'à l'arrêt. Le micro est toujours refermé."""
    micro = subprocess.Popen(MICRO, stdout=subprocess.PIPE, bufsize=0, pipesize=1 << 20)  # 30 s d'avance si le PC est occupé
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


def force(trame):
    sons = array("h", trame)
    return math.sqrt(sum(x * x for x in sons) / len(sons))


def enregistrer(trames, est_parole, silence, attente, duree_max, a_la_pause=lambda: None, en_suspens=lambda: False, hesitation=0):
    """Renvoie l'audio de la phrase, ou None si personne n'a parlé.

    Un silence de `silence` secondes termine la phrase, ou de `hesitation` secondes tant que `en_suspens()` est vrai.
    Dans le bruit, `hesitation` secondes nettement moins fortes que la voix suffisent.
    """
    recentes = deque(maxlen=DEBUT)
    avant = deque(maxlen=AVANT)
    phrase = []
    muettes = 0
    forces = []  # niveaux des trames vocales, triés
    proches = deque(maxlen=round(1.05 * hesitation / TRAME_S))  # 5 % de marge pour les sons isolés
    lointaines = deque(maxlen=proches.maxlen)
    for n, trame in enumerate(trames, 1):
        parole = est_parole(trame)
        niveau = force(trame)
        if parole:
            bisect.insort(forces, niveau)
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
        if muettes == PAUSE:
            a_la_pause()
        fini = muettes * TRAME_S >= silence and (muettes * TRAME_S >= hesitation or not en_suspens())
        proche = parole and niveau >= LOIN * forces[len(forces) * 9 // 10]
        proches.append(proche)
        lointaines.append(parole and not proche)
        # Il faut du bruit continu : en silence, la voix a droit à toute son hésitation.
        if hesitation and sum(proches) <= proches.maxlen // 20 and sum(lointaines) >= proches.maxlen // 5 and len(proches) == proches.maxlen:
            fini = True
        if fini or len(phrase) * TRAME_S >= duree_max:
            break
    return b"".join(phrase) or None


def ecouter(reglages, arret, au_fil=lambda trame, parole: None, a_la_pause=lambda: None, en_suspens=lambda: False):
    """Écoute une phrase ; `au_fil` reçoit chaque trame dès qu'elle arrive, et si c'est de la parole."""
    vad = webrtcvad.Vad(reglages["sensibilite"])
    trames = trames_micro(arret)

    def est_parole(trame):
        parole = vad.is_speech(trame, TAUX)
        au_fil(trame, parole)
        return parole

    try:
        return enregistrer(
            trames,
            est_parole,
            reglages["silence"],
            reglages["attente"],
            reglages["duree_max"],
            a_la_pause,
            en_suspens,
            reglages["hesitation"],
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
