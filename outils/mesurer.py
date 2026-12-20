"""Mesure la chaîne complète avec le vrai Claude, sans micro ni haut-parleur.

.venv/bin/python -m outils.mesurer [nombre d'essais]
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from piper_tts import PiperVoice

from eve import config

CAS = {"sans agent": "Combien il reste de batterie ?", "avec agent Notion": "Quels sont mes devoirs pour cette semaine ?"}
MICRO = """#!/usr/bin/python3
import os, sys, time
d = os.path.dirname(__file__)
deja = os.path.exists(d + "/deja")
open(d + "/deja", "w").close()
son = (b"" if deja else open(d + "/phrase.raw", "rb").read()) + bytes(32000 * 20)
t = time.monotonic()
for i in range(0, len(son), 640):
    time.sleep(max(0, t + i / 32000 - time.monotonic()))
    sys.stdout.buffer.write(son[i:i + 640])
    sys.stdout.buffer.flush()
"""


def memoire(pid):
    """Mémoire réelle (PSS) du processus et de ses descendants, en Mo."""
    total, pile = 0, [pid]
    while pile:
        p = pile.pop()
        try:
            total += int(re.search(r"^Pss:\s+(\d+)", Path(f"/proc/{p}/smaps_rollup").read_text(), re.M)[1])
            for fil in os.listdir(f"/proc/{p}/task"):
                pile += map(int, Path(f"/proc/{p}/task/{fil}/children").read_text().split())
        except OSError:
            pass
    return total // 1024


def phrase(voix, texte):
    import numpy as np

    sons = list(voix.synthesize(texte))
    x = np.frombuffer(b"".join(s.audio_int16_bytes for s in sons), np.int16).astype(float)
    n = int(len(x) * 16000 / sons[0].sample_rate)
    return bytes(8000) + np.interp(np.arange(n) * len(x) / n, np.arange(len(x)), x).astype(np.int16).tobytes()


def essai(audio):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "phrase.raw").write_bytes(audio)
        for nom, code in (("pw-record", MICRO), ("pw-play", "#!/bin/sh\nexec cat >/dev/null\n"), ("notify-send", "#!/bin/sh\n")):
            Path(d, nom).write_text(code)
            Path(d, nom).chmod(0o755)
        env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}", "XDG_STATE_HOME": d, "XDG_RUNTIME_DIR": d}
        p = subprocess.Popen([sys.executable, "-m", "eve"], env=env, cwd=config.RACINE, stdout=subprocess.DEVNULL)
        pic = 0
        while p.poll() is None:
            pic = max(pic, memoire(p.pid))
            time.sleep(0.05)
        journal = Path(d, "eve/eve.log").read_text()
    lire = lambda motif: next(iter(re.findall(motif + r" (\d+\.\d+) s", journal)), "échec")
    return lire("transcription en"), lire("premier mot après"), lire("réponse en"), pic


def main(essais):
    voix = PiperVoice.load(str(config.dossier("XDG_DATA_HOME", ".local/share") / config.charger()["voix"]["modele"]))
    for nom, texte in CAS.items():
        audio = phrase(voix, texte)
        for n in range(essais):
            t, mot, total, pic = essai(audio)
            print(f"{nom}, essai {n + 1} : transcription {t} s, premier mot {mot} s, réponse complète {total} s, pic {pic} Mo", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
