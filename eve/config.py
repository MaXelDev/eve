"""Lecture de config.toml : celui du dépôt, puis celui de l'utilisateur par-dessus."""
import os
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def charger():
    perso = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "eve/config.toml"
    config = tomllib.loads((RACINE / "config.toml").read_text())
    if perso.exists():
        for section, valeurs in tomllib.loads(perso.read_text()).items():
            config.setdefault(section, {}).update(valeurs)
    return config
