"""Voix vers texte. Le modèle se charge pendant que l'utilisateur parle déjà, puis sert toute la conversation."""
import json
import logging
import queue
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from eve import config
from eve.ecoute import TAUX

log = logging.getLogger("eve")
FILS = 4  # au-delà, Parakeet ralentit
# Une phrase qui finit ainsi n'est pas terminée : on laisse le temps de chercher ses mots.
SUITE = set(
    "et ou mais donc car or puis de du des d le la les l un une à a au aux que qu qui dont où pour par avec sans dans sur sous en "
    "vers chez mon ma mes ton ta tes son sa ses notre votre leur ce cet cette ces je j tu il elle on c est si comme quand parce "
    "euh heu hum genre style alors".split()
)


def mots(texte):
    return re.findall(r"\w+", texte.lower())


def inachevee(texte):
    """Vrai si la phrase semble en suspens : « ajoute un devoir pour… »."""
    m = mots(texte)
    # « Vas-y », « lequel est-ce » : un mot isolé ou court reste une réponse complète.
    if re.search(r"-(je|tu|il|elle|on|ce|la|le)\W*$", texte.lower()):  # « quelle heure est-il », « fais-le »
        return False
    return len(m) > 1 and (m[-1] in SUITE or texte.rstrip().endswith((",", "…", "...")))


class Parakeet:
    """Le plus juste. Un petit modèle limité au français donne un second avis sur les mots douteux."""

    def __init__(self, reglages, modeles):
        import sherpa_onnx

        # Les deux modèles se chargent ensemble : 2 s au lieu de 3,5.
        avis = ThreadPoolExecutor(1).submit(self._second_avis, reglages, modeles)
        d = modeles / reglages["modele_parakeet"]
        self.reco = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"),
            decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"),
            tokens=str(d / "tokens.txt"),
            num_threads=FILS,
            model_type="nemo_transducer",
            decoding_method="modified_beam_search",
            hotwords_file=str(self._vocabulaire(reglages["vocabulaire"])),
            hotwords_score=3.0,
            blank_penalty=2.0,  # sinon ce décodage reste souvent muet quand il y a du bruit
            modeling_unit="bpe",
            bpe_vocab=str(d / "bpe.vocab"),
        )
        self.avis = avis.result()

    @staticmethod
    def _second_avis(reglages, modeles):
        import sherpa_onnx

        d = modeles / reglages["modele_avis"]
        if not reglages["modele_avis"] or not d.is_dir():
            return None
        return sherpa_onnx.OnlineRecognizer.from_transducer(
            encoder=str(d / "encoder.onnx"), decoder=str(d / "decoder.onnx"), joiner=str(d / "joiner.onnx"), tokens=str(d / "tokens.txt"), num_threads=1
        )

    @staticmethod
    def _vocabulaire(noms):
        from eve import agents

        fichier = config.dossier("XDG_STATE_HOME", ".local/state") / "vocabulaire.txt"
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text("".join(f"{n}\n" for n in [*noms, *(a.nom for a in agents.charger())]))
        return fichier

    def commencer(self):
        self.audio = bytearray()
        self.flux = self.avis.create_stream() if self.avis else None

    def ajouter(self, trame):
        import numpy as np

        self.audio += trame
        if self.flux:  # le second avis lit pendant qu'on parle : rien à relire à la fin
            self.flux.accept_waveform(TAUX, np.frombuffer(trame, np.int16).astype(np.float32) / 32768)
            while self.avis.is_ready(self.flux):
                self.avis.decode_stream(self.flux)

    def texte(self, fini=False):
        """(texte, second avis s'il est différent). Le second avis n'est complet qu'avec `fini`, une seule fois."""
        import numpy as np

        flux = self.reco.create_stream()
        flux.accept_waveform(TAUX, np.frombuffer(self.audio, np.int16).astype(np.float32) / 32768)
        self.reco.decode_stream(flux)
        return self.comparer(flux.result.text.strip(), fini)

    def comparer(self, texte, fini):
        """Ajoute le second avis au texte de Parakeet."""
        import numpy as np

        if not self.flux:
            return texte, ""
        if fini:
            self.flux.accept_waveform(TAUX, np.zeros(TAUX, np.float32))  # sinon la fin est coupée
            self.flux.input_finished()
            while self.avis.is_ready(self.flux):
                self.avis.decode_stream(self.flux)
        autre = self.avis.get_result(self.flux).strip()
        if fini and not autre and len(mots(texte)) <= 2:  # « Yeah. » : du bruit, pas une parole
            return "", ""
        return texte, "" if mots(autre) == mots(texte) else autre


class Vosk:
    """Léger et moins juste."""

    def __init__(self, reglages, modeles):
        import vosk

        vosk.SetLogLevel(-1)
        self.reco = vosk.KaldiRecognizer(vosk.Model(str(modeles / reglages["modele_vosk"])), TAUX)

    def commencer(self):
        self.reco.Reset()
        self.morceaux = []

    def ajouter(self, trame):
        if self.reco.AcceptWaveform(trame):
            self.morceaux.append(json.loads(self.reco.Result())["text"])

    def texte(self, fini=False):
        en_cours = json.loads(self.reco.PartialResult())["partial"]
        return " ".join(m for m in (*self.morceaux, en_cours) if m), ""

    def comparer(self, texte, fini):
        return texte, ""


MOTEURS = {"parakeet": Parakeet, "vosk": Vosk}
_charges = {}
REPRISE = 4  # trames de parole d'affilée qui rendent l'aperçu périmé ; moins, c'est un bruit de la pièce


def charger(reglages):
    """Moteur choisi, sinon Vosk : mieux vaut comprendre un peu moins bien que pas du tout."""
    nom = reglages["moteur"]
    if nom not in _charges:
        modeles = config.dossier("XDG_DATA_HOME", ".local/share")
        try:
            _charges[nom] = MOTEURS[nom](reglages, modeles)
        except Exception as e:
            if nom == "vosk" or not (modeles / reglages["modele_vosk"]).is_dir():
                raise
            log.error("%s indisponible, Vosk prend le relais : %r", nom, e)
            _charges[nom] = Vosk(reglages, modeles)
    return _charges[nom]


class Transcripteur(threading.Thread):
    """Reçoit les trames au fil de l'eau ; `fin()` rend le texte.

    À chaque pause, il transcrit déjà : si la phrase est finie, le texte est prêt sans attente.
    """

    def __init__(self, reglages):
        super().__init__(daemon=True)
        self.reglages = reglages
        self.trames = queue.Queue()
        self.apercu = None  # (texte, second avis) de tout ce qui a été dit, ou None s'il faut transcrire
        self.erreur = None
        self.start()

    def run(self):
        try:
            moteur = charger(self.reglages)
            moteur.commencer()
            suivies = 0  # trames de parole d'affilée
            while (recu := self.trames.get()) is not None:
                if recu == "pause":
                    self.apercu, suivies = moteur.texte(), 0
                    continue
                trame, parole = recu
                moteur.ajouter(trame)
                suivies = suivies + 1 if parole else 0
                if suivies >= REPRISE:
                    self.apercu = None
            self.apercu = moteur.comparer(self.apercu[0], True) if self.apercu else moteur.texte(True)
        except Exception as e:  # rendue à l'appelant par fin()
            self.erreur = e

    def ajouter(self, trame, parole=True):
        self.trames.put((trame, parole))

    def pause(self):
        self.trames.put("pause")

    def en_suspens(self):
        """Vrai si on ne sait pas encore ce qui a été dit, ou si la phrase n'est pas finie."""
        return not self.erreur and (self.apercu is None or inachevee(self.apercu[0]))

    def fin(self):
        self.trames.put(None)
        self.join()
        if self.erreur:
            raise self.erreur
        return self.apercu
