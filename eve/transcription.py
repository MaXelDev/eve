"""Voix vers texte. Le modèle se charge pendant que l'utilisateur parle déjà."""
import json
import queue
import threading

from eve import config
from eve.ecoute import TAUX


class Vosk:
    def __init__(self, reglages, modeles):
        import vosk

        vosk.SetLogLevel(-1)
        self.reco = vosk.KaldiRecognizer(vosk.Model(str(modeles / reglages["modele_vosk"])), TAUX)
        self.morceaux = []

    def ajouter(self, trame):
        if self.reco.AcceptWaveform(trame):
            self.morceaux.append(json.loads(self.reco.Result())["text"])

    def texte(self):
        self.morceaux.append(json.loads(self.reco.FinalResult())["text"])
        return " ".join(m for m in self.morceaux if m)


class Whisper:
    def __init__(self, reglages, modeles):
        from pywhispercpp.model import Model

        self.modele = Model(str(modeles / reglages["modele_whisper"]), n_threads=4, print_progress=False, redirect_whispercpp_logs_to=None)
        self.audio = bytearray()

    def ajouter(self, trame):
        self.audio += trame

    def texte(self):
        import numpy as np

        son = np.frombuffer(self.audio, np.int16).astype(np.float32) / 32768
        return " ".join(s.text.strip() for s in self.modele.transcribe(son, language="fr"))


MOTEURS = {"vosk": Vosk, "whisper": Whisper}


class Transcripteur(threading.Thread):
    """Reçoit les trames au fil de l'eau ; `fin()` rend le texte."""

    def __init__(self, reglages):
        super().__init__(daemon=True)
        self.classe = MOTEURS[reglages["moteur"]]
        self.reglages = reglages
        self.trames = queue.Queue()
        self.resultat = ""
        self.erreur = None
        self.start()

    def run(self):
        try:
            moteur = self.classe(self.reglages, config.dossier("XDG_DATA_HOME", ".local/share"))
            while (trame := self.trames.get()) is not None:
                moteur.ajouter(trame)
            self.resultat = moteur.texte()
        except Exception as e:  # rendue à l'appelant par fin()
            self.erreur = e

    def ajouter(self, trame):
        self.trames.put(trame)

    def fin(self):
        self.trames.put(None)
        self.join()
        if self.erreur:
            raise self.erreur
        return self.resultat
