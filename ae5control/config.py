# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración del programa en ~/.config/ae5-control/config.json."""

import json
import os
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
    "tray": True,                   # icono en la bandeja (lo pone el guardián)
    "startup_window": False,        # al iniciar sesión, abrir también la ventana
    "language": "auto",             # "auto" (el del sistema), "es" o "en"
    "lights": {},                   # luces LED: "card" y "strip" (lights.py); vacío, no se tocan
    "spdif_mode": "off",            # salida óptica: "off", "pcm" o "ac3" (lo manda el perfil de PipeWire)
    "spdif_passthrough": False,     # paso directo de AC3 y DTS en «Estéreo digital»
    "spdif_prev_profile": "",       # perfil analógico al que volver al apagar la salida óptica
}


def load():
    p = config_dir() / "config.json"
    data = dict(DEFAULTS)
    try:
        data.update(json.loads(p.read_text()))
    except (OSError, ValueError):
        pass
    return data


def save(data):
    p = config_dir() / "config.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(p)
