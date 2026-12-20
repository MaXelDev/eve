"""Texte vers voix avec Piper, phrase par phrase, dès que le texte arrive."""
import queue
import re
import subprocess
import threading
import time

from eve import config

# Fin de phrase suivie d'un espace ; « M. » ou « 14.30 » ne coupent pas.
FIN_PHRASE = re.compile(r"(?:(?<=\w\w[.!?…])|(?<=\s[!?]))\s+|\n+")


class Decoupeur:
    """Transforme un flux de texte en phrases complètes."""

    def __init__(self):
        self.reste = ""

    def ajouter(self, texte):
        *phrases, self.reste = FIN_PHRASE.split(self.reste + texte)
        return [p for p in phrases if p.strip()]

    def fin(self):
        reste, self.reste = self.reste, ""
        return [reste] if reste.strip() else []


def nettoyer(texte):
    """Retire ce qui ne se lit pas à voix haute."""
    texte = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", texte)
    texte = re.sub(r"https?://\S+", "un lien", texte)
    texte = re.sub(r"^\s*(?:[-*•]|#+)\s+", "", texte, flags=re.M)
    return re.sub(r"[*`_#]+", "", texte).strip()


class Voix(threading.Thread):
    """Lit les phrases reçues par `dire()` ; `finir()` attend la fin de la lecture."""

    def __init__(self, reglages, arret, au_son=lambda audio, taux, texte: None):
        super().__init__(daemon=True)
        self.modele = config.dossier("XDG_DATA_HOME", ".local/share") / reglages["modele"]
        self.arret = arret
        self.au_son = au_son  # prévenu juste avant la lecture de chaque phrase
        self.phrases = queue.Queue()
        self.premier_son = None
        self.erreur = None
        self.start()

    def dire(self, texte):
        if texte := nettoyer(texte):
            self.phrases.put(texte)

    def attendre(self):
        """Attend que tout ce qui a été demandé soit lu, sans terminer la voix."""
        lu = threading.Event()
        self.phrases.put(lu)
        while self.is_alive() and not lu.wait(0.05):
            pass

    def finir(self):
        self.phrases.put(None)
        self.join()
        if self.erreur:
            raise self.erreur

    def run(self):
        lecteur = None
        try:
            from piper_tts import PiperVoice

            piper = PiperVoice.load(str(self.modele))
            while (texte := self._suivante()) is not None:
                if isinstance(texte, threading.Event):
                    self._vider(lecteur)
                    lecteur = None
                    texte.set()
                    continue
                for son in piper.synthesize(texte):
                    if lecteur is None:
                        lecteur = subprocess.Popen(
                            ["pw-play", "--raw", "--rate", str(son.sample_rate), "--channels", "1", "--format", "s16", "-"],
                            stdin=subprocess.PIPE,
                        )
                        self.premier_son = self.premier_son or time.monotonic()
                    self.au_son(son.audio_int16_bytes, son.sample_rate, texte)
                    self._jouer(lecteur, son.audio_int16_bytes)
            self._vider(lecteur)
        except BrokenPipeError:
            if not self.arret.is_set():
                self.erreur = RuntimeError("la lecture audio s'est arrêtée (pw-play)")
        except Exception as e:  # rendue à l'appelant par finir()
            self.erreur = e
        finally:
            if lecteur:
                lecteur.terminate()
                lecteur.wait()

    def _vider(self, lecteur):
        """Laisse pw-play finir ce qu'il a reçu."""
        if lecteur:
            lecteur.stdin.close()
            while lecteur.poll() is None and not self.arret.wait(0.05):
                pass
            if lecteur.poll():
                raise BrokenPipeError

    def _suivante(self):
        while not self.arret.is_set():
            try:
                return self.phrases.get(timeout=0.1)
            except queue.Empty:
                pass
        return None

    def _jouer(self, lecteur, audio):
        # Petits morceaux : un arrêt demandé coupe la parole tout de suite.
        for i in range(0, len(audio), 4096):
            if self.arret.is_set():
                return
            lecteur.stdin.write(audio[i : i + 4096])
