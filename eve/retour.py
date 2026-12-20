"""Retours discrets : une notification mise à jour sur place et deux bips."""
import array
import math
import subprocess


class Retour:
    def __init__(self, reglages):
        self.reglages = reglages
        self.numero = None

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
            pass  # une notification ratée ne doit pas couper la conversation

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
