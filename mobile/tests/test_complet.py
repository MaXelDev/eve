"""Tests du pont, de la garde et de `tel`. Tout est isolé dans un dossier temporaire, avec un faux `claude` et un port libre."""
import http.client
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
EVE = RACINE.parent / "fedora"
TMP = Path(tempfile.mkdtemp(prefix="eve-mobile-test-"))
for variable in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "CLAUDE_CONFIG_DIR"):
    (TMP / variable).mkdir(mode=0o700)
    os.environ[variable] = str(TMP / variable)

# Faux claude : parle stream-json. « sms » et « outil » demandent une permission, « meurt » s'arrête.
FAUX = TMP / "bin/claude"
FAUX.parent.mkdir()
FAUX.write_text(f"#!{sys.executable}\n" + r'''
import json, os, sys
def dire(m): os.write(1, json.dumps(m).encode() + b"\n")
def texte(t): dire({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}}})
with open(os.environ["HOME"] + "/lancements", "a") as f: f.write(json.dumps(sys.argv[1:]) + "\n")
for ligne in sys.stdin:
    m = json.loads(ligne)
    if m["type"] != "user": continue
    d = m["message"]["content"].split("] ", 1)[1]
    if d == "meurt": sys.exit(1)
    if d.startswith("sms") or d.startswith("outil"):
        outil, entree = ("Bash", {"command": 'tel sms "Paul" "salut"'}) if d == "sms" else ("Bash", {"command": "tel volume 3"}) if d == "outil" else ("Write", {})
        dire({"type": "control_request", "request_id": "r", "request": {"subtype": "can_use_tool", "tool_name": outil, "input": entree}})
        texte(json.loads(sys.stdin.readline())["response"]["response"]["behavior"])
    else:
        texte("Salut **toi**, voir https://exemple.fr")
    dire({"type": "result", "session_id": "session-1"})
''')
FAUX.chmod(0o755)
os.environ["PATH"] = f"{FAUX.parent}:/usr/bin:/bin"

sys.path[:0] = [str(RACINE / "pont"), str(EVE)]
import pont  # noqa: E402
from eve import config, session  # noqa: E402

GARDE = RACINE / "pont/bin/garde"
TEL = RACINE / "pont/bin/tel"


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def garde(commande=None, brut=None):
    entree = brut if brut is not None else json.dumps({"tool_input": {"command": commande}})
    return subprocess.run([sys.executable, "-I", str(GARDE)], input=entree, capture_output=True, text=True, timeout=10).returncode


def bash_args(commande):
    """Arguments réellement reçus par `tel` si bash exécute la commande (faux `tel` qui les affiche)."""
    d = Path(tempfile.mkdtemp(dir=TMP))
    (d / "x1").touch()
    (d / "x2").touch()
    script = 'tel() { printf "%s\\0" "$@"; }\n' + commande
    r = subprocess.run(["bash", "--norc", "-c", script], cwd=d, capture_output=True, text=True, timeout=10, env={"HOME": str(d), "PATH": "/usr/bin"})
    return r.stdout.split("\0")[:-1]


class Garde(unittest.TestCase):
    def test_t001_commandes_permises(self):
        for c in ('tel reveil 7 30 "cours"', "tel torche on", 'tel sms "Maman" "J\'arrive à 8 h, ça va ?"', "tel etat batterie", 'tel ouvrir "spotify"'):
            self.assertEqual(garde(c), 0, c)

    def test_t002_enchainements_refuses(self):
        for c in ("tel a; id", "tel a && id", "tel a || id", "tel a & id", "tel a | id", "tel a > f", "tel a < f", "tel a `id`", "tel a $(id)",
                  "tel a ${HOME}", "tel a \\\nid", "tel a\nid", 'tel sms "a" "$(id)"', "id", "tel", "telx a", "/bin/tel a", "env tel a",
                  "X=1 tel a", "tel  sms a b", "tel\tsms a b", "tel sms\ta b", "tel 'sms' a b", 'tel sm"s" a b', "tel SMS a b", "(tel a)"):
            self.assertEqual(garde(c), 2, repr(c))

    def test_t003_entree_illisible(self):
        for brut in ("", "pas du json", "[]", "null", "{}", '{"tool_input": null}', '{"tool_input": {}}'):
            self.assertEqual(garde(brut=brut), 2, brut)

    def test_t004_pas_de_reecriture_par_bash(self):
        """Ce que la garde accepte doit arriver à `tel` tel qu'écrit (et annoncé) : ni motif, ni accolade, ni tilde."""
        passes = [c for c in ('tel sms "Paul" *', 'tel sms "Paul" x?', 'tel sms "Paul" {un,deux}', 'tel sms "Paul" ~', 'tel appeler x*')
                  if garde(c) == 0 and bash_args(c) != shlex.split(c)[1:]]
        self.assertEqual(passes, [])


class Annonce(unittest.TestCase):
    """L'annonce avant « oui » doit dire ce qui sera vraiment fait."""

    def test_t010_annonces(self):
        self.assertEqual(pont.annonce_tel('tel appeler "Zoé Müller"'), "J'appelle Zoé Müller")
        self.assertEqual(pont.annonce_tel('tel sms "Paul" "salut"'), "J'envoie un SMS à Paul : « salut »")
        for c in ("tel appeler", "tel sms", 'tel sms "x'):
            self.assertIn("n'arrive pas", pont.annonce_tel(c))

    def test_t011_commentaire_non_annonce(self):
        c = 'tel sms "Paul" "rendez-vous" #annulé'
        if garde(c) == 0:
            envoye = " ".join(bash_args(c)[2:])
            self.assertIn(f"« {envoye} »", pont.annonce_tel(c))

    def test_t012_jamais_envoye_sans_avoir_ete_lu(self):
        c = 'tel sms "Paul" "texte jamais lu" #\''
        if garde(c) == 0 and bash_args(c)[:1] == ["sms"]:
            self.assertIn("texte jamais lu", pont.annonce_tel(c))


class Memoire(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp(dir=TMP))
        p = mock.patch.object(pont, "MEMOIRE", d / "sous dossier é/memoire.md")
        p.start()
        self.addCleanup(p.stop)

    def test_t020_cas_normaux(self):
        self.assertEqual(pont.memoire("oublier", "rien"), "0 fait(s) oublié(s).")
        pont.memoire("retenir", "Zoé aime le thé")
        pont.memoire("retenir", "le train part à 8 h")
        self.assertEqual(pont.memoire("oublier", "THÉ zoé"), "1 fait(s) oublié(s).")
        self.assertEqual(pont.MEMOIRE.read_text(), "- le train part à 8 h\n")

    def test_t021_oublier_vide_ne_detruit_rien(self):
        pont.memoire("retenir", "a")
        pont.memoire("retenir", "b")
        for vide in ("", "   "):
            pont.memoire("oublier", vide)
        self.assertEqual(pont.MEMOIRE.read_text(), "- a\n- b\n")

    def test_t022_deux_retenir_en_meme_temps(self):
        pont.memoire("retenir", "base")
        lire = Path.read_text

        def lire_lentement(self, *a, **k):
            t = lire(self, *a, **k)
            time.sleep(0.2)
            return t

        with mock.patch.object(Path, "read_text", lire_lentement):
            fils = [threading.Thread(target=pont.memoire, args=("retenir", x)) for x in ("un", "deux")]
            for f in fils:
                f.start()
            for f in fils:
                f.join(5)
        self.assertEqual(len(pont.MEMOIRE.read_text().splitlines()), 3)


class Base(unittest.TestCase):
    """Vrai Pont, vrai serveur (port libre), faux claude."""

    def setUp(self):
        self.assertEqual(shutil.which("claude"), str(FAUX))
        session.oublier()
        (TMP / "HOME/lancements").unlink(missing_ok=True)
        self.jeton = Path(tempfile.mkdtemp(dir=TMP)) / "jeton"
        self.jeton.write_text("secret\n")
        self.pont = pont.Pont(config.charger())
        self.s = pont.serveur(self.pont, self.jeton, port=0)
        self.s.handle_error = lambda *a: None  # la trace d'un plantage ne pollue pas la sortie
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def tearDown(self):
        self.s.shutdown()
        self.s.server_close()
        if self.pont.cerveau:
            self.pont.cerveau.fermer()

    def poster(self, chemin, corps=b"{}", entetes=None, delai=8):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=delai)
        try:
            c.request("POST", chemin, corps if isinstance(corps, bytes) else json.dumps(corps).encode(),
                      {"X-Eve": "secret"} if entetes is None else entetes)
            r = c.getresponse()
            return r.status, r.read()
        except (http.client.HTTPException, ConnectionError, TimeoutError) as e:
            return None, type(e).__name__.encode()
        finally:
            c.close()

    def demander(self, texte, reponses=()):
        reponses = iter(reponses)
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=20)
        c.request("POST", "/demande", json.dumps({"texte": texte}).encode(), {"X-Eve": "secret"})
        vus = []
        for ligne in c.getresponse():
            e = json.loads(ligne)
            vus.append(e)
            if "ecouter" in e:
                self.poster("/reponse", {"id": e["id"], "texte": next(reponses)})
        c.close()
        return vus

    def dits(self, vus):
        return [e["dire"] for e in vus if "dire" in e]


class Http(Base):
    def test_t030_jeton_refuse(self):
        for h in ({}, {"X-Eve": ""}, {"X-Eve": "secre"}, {"X-Eve": "secret2"}):
            for chemin in ("/etat", "/demande", "/action", "/reponse", "/interrompre"):
                self.assertEqual(self.poster(chemin, entetes=h)[0], 403, (chemin, h))

    def test_t031_jeton_non_ascii(self):
        self.assertEqual(self.poster("/etat", entetes={"X-Eve": "é"})[0], 403)

    def test_t032_jeton_fichier_vide_ferme_tout(self):
        self.jeton.write_text("")
        self.assertEqual(self.poster("/action", {"args": ["retenir", "intrus"]}, entetes={})[0], 403)

    def test_t033_chemin_inconnu_et_get(self):
        self.assertEqual(self.poster("/nimporte")[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=5)
        c.request("GET", "/etat")
        self.assertEqual(c.getresponse().status, 501)
        c.close()

    def test_t034_json_casse(self):
        for corps in (b"{", b"\xff\xfe\x00", b"abc"):
            self.assertEqual(self.poster("/action", corps)[0], 400, corps)
        self.assertEqual(self.poster("/action", b"{}", {"X-Eve": "secret", "Content-Length": "abc"})[0], 400)

    def test_t035_json_pas_un_objet(self):
        obtenus = {f"{c} {x!r}": self.poster(c, x)[0] for c in ("/action", "/demande", "/reponse") for x in (b"[]", b"5", b'"a"')}
        self.assertEqual({k: v for k, v in obtenus.items() if v is None}, {})

    def test_t036_args_invalides(self):
        obtenus = [self.poster("/action", {"args": x})[0] for x in (None, 5)]
        self.assertNotIn(None, obtenus)

    def test_t037_texte_absent_ou_nul_non_envoye_a_claude(self):
        with mock.patch.object(self.pont, "traiter", return_value=False) as t:
            self.poster("/demande", {"texte": None})
        self.assertNotIn("None", [a.args[1] for a in t.call_args_list])

    def test_t038_demandes_simultanees(self):
        debut, suite = threading.Event(), threading.Event()

        def lent(ech, demande):
            debut.set()
            suite.wait(5)
            return False

        with mock.patch.object(self.pont, "traiter", lent):
            premier = []
            f = threading.Thread(target=lambda: premier.append(self.poster("/demande", {"texte": "a"})))
            f.start()
            self.assertTrue(debut.wait(5))
            self.assertEqual(self.poster("/demande", {"texte": "b"})[0], 409)
            self.assertEqual(self.poster("/etat")[0], 200)
            suite.set()
            f.join(8)
            self.assertEqual(self.poster("/demande", {"texte": "c"})[0], 200)
        self.assertEqual(premier[0][0], 200)

    def test_t039_reponse_et_interrompre_sans_echange(self):
        self.assertEqual(json.loads(self.poster("/reponse", {"id": "zz", "texte": "oui"})[1]), {"ok": False})
        self.assertEqual(json.loads(self.poster("/interrompre")[1]), {"ok": True})

    def test_t040_interrompre_libere_une_attente(self):
        def attend(ech, demande):
            ech.envoyer(dire=repr(ech.demander_appli(ecouter="?")))
            return False

        with mock.patch.object(self.pont, "traiter", attend):
            vus = []
            f = threading.Thread(target=lambda: vus.append(self.poster("/demande", {"texte": "a"})))
            f.start()
            for _ in range(50):
                if self.pont.echange and self.pont.echange.attentes:
                    break
                time.sleep(0.05)
            self.poster("/interrompre")
            f.join(5)
        self.assertFalse(f.is_alive())

    def test_t041_erreur_interne_dit_une_excuse(self):
        with mock.patch.object(self.pont, "traiter", side_effect=RuntimeError("boum")):
            self.assertEqual(self.dits(self.demander("a")), [pont.EXCUSE])


class Conversation(Base):
    def test_t050_reponse_nettoyee_et_session(self):
        vus = self.demander("bonjour")
        self.assertEqual(" ".join(self.dits(vus)), "Salut toi, voir un lien")
        self.assertEqual(vus[-1], {"fin": True, "terminer": False})
        self.assertEqual(session.lire(15), "session-1")

    def test_t051_oui_autorise(self):
        vus = self.demander("sms", ["oui"])
        question = next(e["ecouter"] for e in vus if "ecouter" in e)
        self.assertIn("SMS à Paul : « salut »", question)
        self.assertEqual(self.dits(vus), ["allow"])

    def test_t052_non_flou_ou_silence_refusent(self):
        for reponses in (["non"], ["euh", "hein"], ["", ""], ["oui mais plutôt à Zoé"]):
            self.assertEqual(self.dits(self.demander("sms", reponses)), ["deny"], reponses)

    def test_t053_outil_non_sensible_demande_quand_meme_refuse(self):
        for d in ("outil", "outil-write"):
            vus = self.demander(d)
            self.assertEqual((self.dits(vus), [e for e in vus if "ecouter" in e]), (["deny"], []))

    def test_t054_claude_meurt(self):
        self.assertEqual(self.dits(self.demander("meurt")), [pont.EXCUSE])
        self.assertEqual(len((TMP / "HOME/lancements").read_text().splitlines()), 2)  # un seul nouvel essai
        self.assertIn("toi", " ".join(self.dits(self.demander("bonjour"))))

    def test_t055_adieu_et_recommencer(self):
        self.assertTrue(self.demander("merci c'est tout")[-1]["terminer"])
        self.assertEqual(self.demander("stop")[0], {"fin": True, "terminer": True})
        session.ecrire("vieille")
        vus = self.demander("nouvelle conversation")
        self.assertEqual((self.dits(vus), session.lire(15)), (["D'accord, on repart de zéro."], None))

    def test_t056_etat_prechauffe_et_commande(self):
        self.assertEqual(self.poster("/etat")[0], 200)
        for _ in range(100):
            if (TMP / "HOME/lancements").exists():
                break
            time.sleep(0.05)
        args = json.loads((TMP / "HOME/lancements").read_text().splitlines()[0])
        self.assertIn("Bash(tel *)", args)
        self.assertEqual(json.loads(args[args.index("--settings") + 1])["permissions"], {"ask": ["Bash(tel appeler *)", "Bash(tel sms *)"]})


class Repos(unittest.TestCase):
    def tour(self, echange, age):
        with mock.patch("threading.Thread"):
            p = pont.Pont({})
        p.cerveau, p.echange, p.dernier = c, _, _ = mock.Mock(), echange, time.monotonic() - age
        with mock.patch.object(pont.time, "sleep", side_effect=[None, StopIteration]), self.assertRaises(StopIteration):
            p.surveiller()
        return c.fermer.called

    def test_t060_arret_apres_inactivite(self):
        self.assertTrue(self.tour(None, pont.REPOS + 1))
        self.assertFalse(self.tour(None, pont.REPOS - 10))
        self.assertFalse(self.tour(object(), pont.REPOS + 1))


class Shizuku(unittest.TestCase):
    def setUp(self):
        with mock.patch("threading.Thread"):
            self.p = pont.Pont({})

    def rish(self, corps):
        f = Path(tempfile.mkdtemp(dir=TMP)) / "rish"
        f.write_text("#!/bin/sh\n" + corps)
        f.chmod(0o755)
        return mock.patch.object(pont, "RISH", f)

    def test_t065_rish(self):
        with self.rish('echo "$2" > "$0.vu"\n'):
            self.assertEqual(self.p.action(["wifi", "off"]), "C'est fait.")
            self.assertEqual(Path(f"{pont.RISH}.vu").read_text(), "svc wifi disable\n")
        with self.rish("exit 1\n"):
            self.assertIn("pas ouverte", self.p.action(["avion", "on"]))
        with self.rish("exit 0\n"):  # Shizuku jugé arrêté pendant 10 minutes
            self.assertIn("pas ouverte", self.p.action(["avion", "on"]))


class Tel(Base):
    def tel(self, *args, etat=None):
        if etat is None:
            etat = Path(tempfile.mkdtemp(dir=TMP))
            (etat / "eve").mkdir()
            (etat / "eve/port").write_text(f"{self.s.server_address[1]}\n")
            (etat / "eve/jeton").write_text("secret")
        return subprocess.run([sys.executable, "-I", str(TEL), *args], capture_output=True, text=True, timeout=20,
                              env={"XDG_STATE_HOME": str(etat), "HOME": str(etat)})

    def test_t070_transmet(self):
        with mock.patch.object(self.pont, "action", return_value="Fait à 20 %.") as a:
            r = self.tel("sms", "Zoé", "à \"demain\" ; $(id)")
        self.assertEqual((r.returncode, r.stdout), (0, "Fait à 20 %.\n"))
        a.assert_called_once_with(["sms", "Zoé", "à \"demain\" ; $(id)"])

    def test_t071_pont_injoignable_ou_mauvais_jeton(self):
        self.jeton.write_text("autre")
        r = self.tel("torche", "on")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ne répond pas", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_t072_pont_jamais_lance(self):
        r = self.tel("torche", "on", etat=Path(tempfile.mkdtemp(dir=TMP)))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)


class Demarrage(unittest.TestCase):
    """main() dans un autre processus, sur un port libre."""

    def lancer(self, *args, port=0, etat=None):
        etat = etat or Path(tempfile.mkdtemp(dir=TMP))
        code = ("import sys,functools; sys.path[:0]=sys.argv[1:3]; import pont; del sys.argv[1:3]\n"
                f"vrai=pont.serveur\n"
                f"def serveur(p,f):\n s=vrai(p,f,port={port}); print(s.server_address[1],flush=True); return s\n"
                "pont.serveur=serveur; pont.main()")
        p = subprocess.Popen([sys.executable, "-c", code, str(RACINE / "pont"), str(EVE), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env={**os.environ, "XDG_STATE_HOME": str(etat)})

        def fin():
            p.kill()
            p.communicate()

        self.addCleanup(fin)
        return p, etat / "eve"

    def statut(self, port, entetes):
        c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=5)
        c.request("POST", "/etat", b"{}", entetes)
        s = c.getresponse().status
        c.close()
        return s

    def test_t080_jeton_cree_garde_et_prive(self):
        p, etat = self.lancer()
        port = p.stdout.readline()
        p.stdout.readline()
        jeton = (etat / "jeton").read_text()
        self.assertGreaterEqual(len(jeton), 24)
        self.assertEqual((etat / "jeton").stat().st_mode & 0o077, 0)
        self.assertEqual((etat / "pid").read_text(), str(p.pid))
        self.assertEqual(self.statut(port, {"X-Eve": jeton}), 200)

    def test_t081_deja_lance_reprend_le_jeton(self):
        p, etat = self.lancer("premier")
        port = int(p.stdout.readline())
        p.stdout.readline()
        second, _ = self.lancer("second", port=port, etat=etat.parent)
        _, err = second.communicate(timeout=10)
        self.assertIn("pont déjà lancé", err)
        self.assertEqual(self.statut(port, {"X-Eve": "second"}), 200)
        self.assertEqual((etat / "pid").read_text(), str(p.pid))

    def test_t082_jeton_vide_en_argument(self):
        """Première installation : deployer.sh passe "$(cat …/jeton)", vide si le fichier n'existe pas."""
        p, _ = self.lancer("")
        port = p.stdout.readline()
        self.assertEqual(self.statut(port, {}), 403)


class Deploiement(unittest.TestCase):
    def test_t090_syntaxe_des_scripts(self):
        for s in [*RACINE.glob("outils/*.sh"), RACINE / "pont/deployer.sh"]:
            for shell in ("sh", "bash"):
                self.assertEqual(subprocess.run([shell, "-n", str(s)], timeout=10).returncode, 0, f"{shell} {s}")

    def test_t091_modules_deployes_suffisent(self):
        texte = (RACINE / "pont/assembler.sh").read_text()
        modules = texte.split("for m in ", 1)[1].split(";", 1)[0].split()
        d = Path(tempfile.mkdtemp(dir=TMP))
        (d / "eve").mkdir()
        for m in modules:
            shutil.copy(EVE / "eve" / f"{m}.py", d / "eve")
        shutil.copy(RACINE / "pont/pont.py", d)
        r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import pont", str(d)],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
