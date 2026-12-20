"""Texte vers voix, phrase par phrase, dès que le texte arrive."""
import logging
import os
import queue
import re
import subprocess
import threading
import time

from eve import config
from eve.prononciation import prononcer

log = logging.getLogger("eve")

# Fin de phrase suivie d'un espace ; « M. » ou « 14.30 » ne coupent pas.
FIN_PHRASE = re.compile(r"(?:(?<=\w\w[.!?…])|(?<=\s[!?]))\s+|\n+")
# Une première phrase longue est dite dès sa première virgule : la voix commence plus tôt.
PREMIER_BOUT = re.compile(r"(.{30,}?[,;:])\s+(.*)", re.S)


class Decoupeur:
    """Transforme un flux de texte en phrases complètes."""

    def __init__(self):
        self.reste = ""
        self.debut = True

    def ajouter(self, texte):
        *phrases, self.reste = FIN_PHRASE.split(self.reste + texte)
        phrases = [p for p in phrases if p.strip()]
        if self.debut and not phrases and (bout := PREMIER_BOUT.match(self.reste)):
            phrases, self.reste = [bout[1]], bout[2]
        self.debut = self.debut and not phrases
        return phrases

    def fin(self):
        reste, self.reste = self.reste, ""
        return [reste] if reste.strip() else []


def nettoyer(texte):
    """Retire ce qui ne se lit pas à voix haute."""
    texte = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", texte)
    texte = re.sub(r"https?://\S+", "un lien", texte)
    texte = re.sub(r"^\s*(?:[-*•]|#+)\s+", "", texte, flags=re.M)
    return re.sub(r"[*`_#]+", "", texte).strip()


class Pocket:
    """La plus naturelle. Le son commence environ 0,1 s après le texte."""

    def __init__(self, reglages, modeles):
        # Tout vient du disque : aucune requête au moment de parler.
        os.environ |= {"HF_HOME": str(modeles / "hf"), "HF_HUB_OFFLINE": "1"}
        import torch
        from pocket_tts import TTSModel

        torch.set_num_threads(2)
        self.modele = TTSModel.load_model(language=reglages["modele_pocket"])
        self.voix = self.modele.get_state_for_audio_prompt(reglages["voix_pocket"])
        self.taux = self.modele.sample_rate

    def morceaux(self, texte, arret):
        for son in self.modele.generate_audio_stream(self.voix, texte, stop=arret):
            yield (son.clamp(-1, 1) * 32767).short().numpy().tobytes()


class Piper:
    """Légère et plus robotique."""

    def __init__(self, reglages, modeles):
        from piper_tts import PiperVoice

        self.modele = PiperVoice.load(str(modeles / reglages["modele_piper"]))
        self.taux = self.modele.config.sample_rate

    def morceaux(self, texte, arret):
        for son in self.modele.synthesize(texte):
            yield son.audio_int16_bytes


MOTEURS = {"pocket": Pocket, "piper": Piper}
_charges = {}
_un_seul = threading.Lock()


def charger(reglages):
    """Voix choisie, sinon Piper. Chargée une seule fois par conversation."""
    nom = reglages["moteur"]
    with _un_seul:
        if nom not in _charges:
            modeles = config.dossier("XDG_DATA_HOME", ".local/share")
            try:
                _charges[nom] = MOTEURS[nom](reglages, modeles)
            except Exception as e:
                if nom == "piper" or not (modeles / reglages["modele_piper"]).exists():
                    raise
                log.error("%s indisponible, Piper prend le relais : %r", nom, e)
                _charges[nom] = Piper(reglages, modeles)
        return _charges[nom]


def preparer(reglages):
    """Charge la voix en arrière-plan. Une erreur sera signalée au moment de parler."""

    def essayer():
        try:
            charger(reglages)
        except Exception as e:
            log.error("voix indisponible : %r", e)

    threading.Thread(target=essayer, daemon=True).start()


class Voix(threading.Thread):
    """Lit les phrases reçues par `dire()` ; `finir()` attend la fin de la lecture."""

    def __init__(self, reglages, arret, au_son=lambda audio, taux: None):
        super().__init__(daemon=True)
        self.reglages = reglages
        self.arret = arret
        self.au_son = au_son  # prévenu juste avant la lecture de chaque morceau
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
            moteur = charger(self.reglages)
            while (texte := self._suivante()) is not None:
                if isinstance(texte, threading.Event):
                    self._vider(lecteur)
                    lecteur = None
                    texte.set()
                    continue
                for son in moteur.morceaux(prononcer(texte), self.arret):
                    if lecteur is None:
                        lecteur = subprocess.Popen(
                            ["pw-play", "--raw", "--rate", str(moteur.taux), "--channels", "1", "--format", "s16", "-"],
                            stdin=subprocess.PIPE,
                        )
                        self.premier_son = self.premier_son or time.monotonic()
                    self.au_son(son, moteur.taux)
                    self._jouer(lecteur, son)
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
