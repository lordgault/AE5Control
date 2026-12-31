# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración del programa en ~/.config/ae5-control/config.json."""

import copy
import fcntl
import json
import os
import tempfile
from pathlib import Path

from . import system


def config_dir():
    # En Flatpak XDG_CONFIG_HOME apunta a ~/.var/app/<id>/config; está bien:
    # la configuración del programa es suya. El arranque automático va aparte.
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    d = Path(base) / ("ae5-control-simulada" if system.simulated() else "ae5-control")
    d.mkdir(parents=True, exist_ok=True)
    return d


DEFAULTS = {
    "first_run_done": False,
    "output_mode": "Headphone",     # lo que el guardián mantiene en «Output Select»
    "auto_detect": True,            # «HP/Speaker Auto Detect»
    "keeper_mic_boost": None,       # p. ej. "30 dB" si el usuario eligió ese ajuste
    "applied_fixes": [],            # identificadores de arreglos aplicados
    "power_save_prev": None,        # ahorro de energía del audio que había antes del arreglo, para deshacerlo
    "active_profile": "",
    "factory_profiles": [],         # perfiles predeterminados ya añadidos: no se reponen si se borran
    "startup_load": "last",         # "none", "last" o "profile:<nombre>"
    "card_model": "",               # último modelo reconocido por su subsistema PCI (system.card_model)
    "tray": True,                   # icono en la bandeja (lo pone el guardián)
    "startup_window": False,        # al iniciar sesión, abrir también la ventana
    "language": "auto",             # "auto" (el del sistema), "es" o "en"
    "fx_off": {},                   # efectos apagados con el nivel a 0 y el nivel que tenían (card.SILENT_FX)
    "softfx": {},                   # ajustes de los efectos por software (softfx.py)
    "soft_active": {},              # perfil por software puesto en cada tarjeta
    "lights": {},                   # luces LED: "card" y "strip" (lights.py); vacío, no se tocan
    "spdif_mode": "off",            # salida óptica: "off", "pcm" o "ac3" (lo manda el perfil de PipeWire)
    "spdif_passthrough": False,     # paso directo de AC3 y DTS en «Estéreo digital»
    "spdif_prev_profile": "",       # perfil analógico al que volver al apagar la salida óptica
}


class Config(dict):
    """La configuración leída. Recuerda cómo estaba en el disco para que, al
    guardar, solo se escriba lo que ha cambiado (ver save)."""

    def __init__(self, data):
        super().__init__(data)
        self.base = copy.deepcopy(dict(data))


def write_text(path, text):
    """Escribe un archivo de una vez: quien lo lea a la vez, o un apagón a
    medias, encuentran el de antes o el nuevo, nunca uno cortado."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name[:40]}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _read():
    data = dict(copy.deepcopy(DEFAULTS))
    try:
        found = json.loads((config_dir() / "config.json").read_text())
    except (OSError, ValueError, RecursionError):
        found = None
    if isinstance(found, dict):
        for k, v in found.items():
            d = DEFAULTS.get(k)
            if d is None or isinstance(v, type(d)):     # un valor de otro tipo no sirve: se deja el normal
                data[k] = v
    return data


def load():
    return Config(_read())


def save(data):
    """Guarda la configuración. La escriben la ventana y el guardián, así que se
    hace por turnos y, si `data` viene de load(), solo se cambian las claves
    que ha cambiado quien guarda: lo que haya escrito el otro se conserva."""
    d = config_dir()
    with open(d / "config.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        out = dict(data)
        if isinstance(data, Config):
            out = _read()
            out.update({k: v for k, v in data.items() if k not in data.base or data.base[k] != v})
        write_text(d / "config.json", json.dumps(out, indent=2, ensure_ascii=False))
    if isinstance(data, Config):
        data.update(out)
        data.base = copy.deepcopy(out)
