"""Ajoute ou retire le raccourci GNOME : python -m outils.raccourci ajouter|retirer"""
import ast
import subprocess
import sys

from eve import config

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CHEMIN = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/eve/"


def gsettings(*arguments):
    return subprocess.run(["gsettings", *arguments], check=True, capture_output=True, text=True).stdout.strip()


def liste():
    return ast.literal_eval(gsettings("get", SCHEMA, "custom-keybindings").removeprefix("@as "))


def occupe(touche):
    """Réglages GNOME qui utilisent déjà cette touche."""
    raccourcis = gsettings("list-recursively").splitlines()
    for c in liste():
        if c != CHEMIN:
            raccourcis.append(f"{c} " + gsettings("get", f"{SCHEMA}.custom-keybinding:{c}", "binding"))
    return [r for r in raccourcis if f"'{touche.lower()}'" in r.lower()]


def main(action):
    autres = [c for c in liste() if c != CHEMIN]
    if action == "retirer":
        gsettings("set", SCHEMA, "custom-keybindings", str(autres))
        gsettings("reset-recursively", f"{SCHEMA}.custom-keybinding:{CHEMIN}")
        return
    touche = config.charger()["raccourci"]["touche"]
    if conflit := occupe(touche):
        sys.exit(f"{touche} est déjà pris :\n" + "\n".join(conflit) + "\nChange [raccourci] touche dans config.toml.")
    for cle, valeur in (("name", "EVE"), ("command", f"'{config.RACINE}/bin/eve'"), ("binding", touche)):
        gsettings("set", f"{SCHEMA}.custom-keybinding:{CHEMIN}", cle, valeur)
    gsettings("set", SCHEMA, "custom-keybindings", str([*autres, CHEMIN]))
    print(f"Raccourci {touche} prêt.")


if __name__ == "__main__":
    main(sys.argv[1])
