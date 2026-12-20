"""Retours pour l'utilisateur : réacteur animé, sinon notifications, et deux bips."""
import array
import json
import math
import os
import subprocess

from eve import config


class Retour:
    """Aucune panne d'affichage ou de son ne doit couper la conversation."""

    def __init__(self, reglages):
        self.reglages = reglages
        self.numero = None
        self.visuel = None
        self.trames = []
        if reglages["visuel"]:
            try:
                self.visuel = subprocess.Popen(
                    ["/usr/bin/python3", str(config.RACINE / "eve/visuel.py")],
                    stdin=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
                os.set_blocking(self.visuel.stdin.fileno(), False)
            except OSError:
                self.visuel = None

    def _envoyer(self, message):
        """Rend False si le réacteur ne tourne pas. Un message en trop est perdu, jamais attendu."""
        if not self.visuel or self.visuel.poll() is not None:
            return False
        # Moins de 4096 octets : l'écriture passe en entier ou pas du tout.
        while len(ligne := json.dumps(message, ensure_ascii=False).encode() + b"\n") > 4096:
            message["texte"] = message["texte"][: len(message["texte"]) * 3 // 4]
        try:
            os.write(self.visuel.stdin.fileno(), ligne)
        except BlockingIOError:
            pass
        except OSError:
            return False
        return True

    def etat(self, nom, titre, texte=""):
        """Nouvelle phase : ecoute, reflexion, confirmation ou reponse."""
        if not self._envoyer({"etat": nom, "texte": texte[:400]}):
            self.notifier(titre, texte)

    def micro(self, trame):
        """Volume du micro, toutes les 40 ms."""
        self.trames.append(trame)
        if self.visuel and len(self.trames) >= 2:
            son = array.array("h", b"".join(self.trames))
            self._envoyer({"niveau": volume(math.sqrt(sum(x * x for x in son) / len(son)))})
            self.trames.clear()

    def voix(self, audio, taux, texte):
        """Volume de la phrase qui va être lue, une valeur par 50 ms."""
        if not self.visuel:
            return
        import numpy as np

        pas = taux // 20
        son = np.frombuffer(audio, np.int16).astype(float)
        niveaux = [volume(math.sqrt((son[i : i + pas] ** 2).mean())) for i in range(0, len(son), pas)]
        self._envoyer({"voix": niveaux[:400], "texte": texte[:300]})

    def notifier(self, titre, texte=""):
        if not self.reglages["notifications"]:
            return
        commande = ["notify-send", "--print-id", "-a", "EVE", "-h", "boolean:transient:true"]
        if self.numero:
            commande += ["--replace-id", self.numero]
        try:
            r = subprocess.run([*commande, "--", titre, texte], capture_output=True, text=True, timeout=2)
            self.numero = r.stdout.strip() or self.numero
        except (OSError, subprocess.TimeoutExpired):
            pass

    def bip(self, frequence):
        """70 ms : trop court pour être pris pour de la parole par le micro."""
        if not self.reglages["sons"]:
            return
        n = int(48000 * 0.07)
        son = array.array("h", (int(6000 * math.sin(math.pi * i / n) * math.sin(2 * math.pi * frequence * i / 48000)) for i in range(n)))
        try:
            p = subprocess.Popen(["pw-play", "--raw", "--rate", "48000", "--channels", "1", "--format", "s16", "-"], stdin=subprocess.PIPE)
            p.stdin.write(son.tobytes())
            p.stdin.close()
        except OSError:
            pass

    def fermer(self):
        """Le réacteur s'efface quand son entrée se ferme."""
        if not self.visuel:
            return
        self.visuel.stdin.close()
        try:
            self.visuel.wait(1.5)
        except subprocess.TimeoutExpired:
            self.visuel.kill()
            self.visuel.wait()


def volume(efficace):
    """Niveau de 0 à 100 sur une échelle proche de l'oreille : -50 dB à -14 dB."""
    db = 20 * math.log10(max(efficace, 1) / 32768)
    return round(min(1, max(0, (db + 50) / 36)) * 100)
