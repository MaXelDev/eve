"""Lecture de config.toml : celui du dépôt, puis celui de l'utilisateur par-dessus."""
import os
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def dossier(variable, defaut):
    """Dossier « eve » d'un emplacement XDG, par exemple ~/.local/share/eve."""
    return Path(os.environ.get(variable) or Path.home() / defaut) / "eve"


def charger():
    perso = dossier("XDG_CONFIG_HOME", ".config") / "config.toml"
    config = tomllib.loads((RACINE / "config.toml").read_text())
    if perso.exists():
        for section, valeurs in tomllib.loads(perso.read_text()).items():
            config.setdefault(section, {}).update(valeurs)
    return config
