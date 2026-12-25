"""Tests du pont, sur le PC : PYTHONPATH=../fedora python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "pont"))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
import pont  # noqa: E402


def garde(commande):
    return subprocess.run([sys.executable, str(RACINE / "pont/bin/garde")], input=json.dumps({"tool_input": {"command": commande}}),
                          capture_output=True, text=True).returncode


class Garde(unittest.TestCase):
    def test_tel_seul(self):
        self.assertEqual(garde('tel volume 30'), 0)
        self.assertEqual(garde('tel sms "Paul" "J\'arrive"'), 0)
        for mauvais in ("ls", "tel volume 3; rm x", "tel ouvrir $(id)", "tel a | b", "pc volume 3", "tel x\nrm y", ""):
            self.assertEqual(garde(mauvais), 2, mauvais)


class Commande(unittest.TestCase):
    def test_tel_et_accord(self):
        from eve import config
        c = pont.commande(config.charger()["claude"], None, [])
        self.assertIn("Bash(tel *)", c)
        self.assertNotIn("Bash(pc *)", c)
        reglages = json.loads(c[c.index("--settings") + 1])
        self.assertIn("Bash(tel sms *)", reglages["permissions"]["ask"])
        self.assertIn("garde", json.dumps(reglages))

    def test_annonce(self):
        self.assertEqual(pont.annonce_tel('tel appeler "Maman"'), "J'appelle Maman")
        self.assertEqual(pont.annonce_tel('tel sms "Paul" "J\'arrive" "vite"'), "J'envoie un SMS à Paul : « J'arrive vite »")
        self.assertIn("n'arrive pas", pont.annonce_tel('tel sms "Paul'))


class Accord(unittest.TestCase):
    def accord(self, *reponses):
        ech = pont.Echange()
        reponses = iter(reponses)
        ech.demander_appli = lambda **e: next(reponses)
        return pont.demander_accord(ech, "Bash", {"command": 'tel sms "Paul" "salut"'}, [])

    def test_oui_non_flou(self):
        self.assertIsNone(self.accord("ouais vas-y"))
        self.assertIn("Non effectué", self.accord("non"))
        self.assertIn("plutôt", self.accord("non plutôt à Pierre"))
        self.assertIsNone(self.accord("euh", "oui"))  # redemande une fois
        self.assertIn("pas confirmé", self.accord("", ""))


class Memoire(unittest.TestCase):
    def test_retenir_oublier(self):
        pont.MEMOIRE = Path(tempfile.mkdtemp()) / "memoire.md"
        self.assertEqual(pont.memoire("retenir", "mon train part à 8 h"), "Retenu.")
        pont.memoire("retenir", "j'aime le thé")
        self.assertIn("1 fait", pont.memoire("oublier", "train 8"))
        self.assertEqual(pont.MEMOIRE.read_text(), "- j'aime le thé\n")


class Serveur(unittest.TestCase):
    """Le serveur avec un faux Claude : jeton, action renvoyée à l'appli, arrêt."""

    @classmethod
    def setUpClass(cls):
        cls.jeton_fichier = Path(tempfile.mkdtemp()) / "jeton"
        cls.jeton_fichier.write_text("secret")

        class FauxPont(pont.Pont):
            def __init__(self):
                super().__init__({})

            def traiter(self, ech, demande):
                if demande == "action":
                    ech.envoyer(dire=self.action(["volume", "20"]))
                else:
                    ech.envoyer(dire="bonjour")
                return demande == "merci"

        cls.pont = FauxPont()
        cls.s = pont.serveur(cls.pont, cls.jeton_fichier, port=0)
        cls.port = cls.s.server_address[1]
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()

    def poster(self, chemin, corps, jeton="secret"):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{chemin}", json.dumps(corps).encode(), {"X-Eve": jeton})
        return urllib.request.urlopen(r, timeout=10)

    def test_jeton(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.poster("/etat", {}, "faux")
        self.assertEqual(e.exception.code, 403)

    def test_jeton_relu(self):
        self.jeton_fichier.write_text("nouveau")
        try:
            self.assertEqual(self.poster("/action", {"args": ["retenir", "x"]}, "nouveau").status, 200)
        finally:
            self.jeton_fichier.write_text("secret")

    def test_demande_et_action(self):
        vus = []
        with self.poster("/demande", {"texte": "action"}) as flux:
            for ligne in flux:
                e = json.loads(ligne)
                vus.append(e)
                if "action" in e:
                    self.poster("/reponse", {"id": e["id"], "texte": "Volume à 20 %."}).read()
        self.assertEqual(vus[0]["action"], ["volume", "20"])
        self.assertEqual(vus[1], {"dire": "Volume à 20 %."})
        self.assertEqual(vus[-1], {"fin": True, "terminer": False})

    def test_fin_de_conversation(self):
        with self.poster("/demande", {"texte": "merci"}) as flux:
            self.assertEqual(json.loads(list(flux)[-1]), {"fin": True, "terminer": True})

    def test_action_sans_appli(self):
        r = json.load(self.poster("/action", {"args": ["torche", "on"]}))
        self.assertIn("pas ouverte", r["resultat"])


if __name__ == "__main__":
    unittest.main()
