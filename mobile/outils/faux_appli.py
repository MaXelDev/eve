"""Joue le rôle de l'appli face au pont, pour tester sans téléphone en main.

python3 outils/faux_appli.py JETON "demande" [réponse aux confirmations]   (pont sur 127.0.0.1:8765, par ex. ssh -L)
"""
import json
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8765"


def poster(jeton, chemin, corps):
    r = urllib.request.Request(URL + chemin, json.dumps(corps).encode(), {"X-Eve": jeton})
    return urllib.request.urlopen(r, timeout=200)


def main(jeton, demande, accord="non"):
    debut = time.monotonic()
    premier = None
    with poster(jeton, "/demande", {"texte": demande}) as flux:
        for ligne in flux:
            e = json.loads(ligne)
            t = time.monotonic() - debut
            if "dire" in e:
                premier = premier or t
                print(f"{t:5.2f} s  dit : {e['dire']}")
            elif "action" in e:
                print(f"{t:5.2f} s  action : {e['action']}")
                poster(jeton, "/reponse", {"id": e["id"], "texte": f"Fait : {' '.join(e['action'])}."}).read()
            elif "ecouter" in e:
                print(f"{t:5.2f} s  demande : {e['ecouter']} → « {accord} »")
                poster(jeton, "/reponse", {"id": e["id"], "texte": accord}).read()
            elif "fin" in e:
                print(f"{t:5.2f} s  fin {e}, premier mot à {premier and round(premier, 2)} s")
            elif "etat" in e:
                print(f"{t:5.2f} s  état {e['etat']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
