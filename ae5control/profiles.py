# SPDX-License-Identifier: GPL-3.0-or-later
"""Perfiles: guardan y recuperan los controles de sonido de la tarjeta.

Cada perfil es un JSON en ~/.config/ae5-control/perfiles/ con el valor de
cada control. No guarda los controles de salida que mantiene el guardián.
"""

import json
import re

from . import config
from .i18n import _

# Controles que entran en un perfil (si la tarjeta los tiene).
PROFILE_CONTROLS = [
    "AE-5: Headphone Gain", "AE-5: Sound Filter",
    "Enable OutFX Playback Switch",
    "FX: Surround Playback Switch", "FX: Surround Playback Volume",
    "FX: Crystalizer Playback Switch", "FX: Crystalizer Playback Volume",
    "FX: Dialog Plus Playback Switch", "FX: Dialog Plus Playback Volume",
    "FX: Smart Volume Playback Switch", "FX: Smart Volume Playback Volume", "FX: Smart Volume Setting",
    "FX: X-Bass Playback Switch", "FX: X-Bass Playback Volume", "FX: X-Bass Crossover Playback Volume",
    "FX: Equalizer Playback Switch", "FX: Equalizer Preset Switch",
] + [f"EQ Band{i} Playback Volume" for i in range(10)] + [
    "Enable InFX Capture Switch", "Input Source", "Mic Boost Capture Switch",
    "FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch",
    "FX: Mic SVM Capture Switch", "SVM Level Capture Volume", "Wedge Angle Capture Volume",
    "VoiceFX Capture Switch",
    "Surround Channel Config", "Full-Range Front Speakers", "Full-Range Rear Speakers",
    "Bass Redirection", "Bass Redirection Crossover",
]


def folder():
    d = config.config_dir() / "perfiles"
    d.mkdir(exist_ok=True)
    return d


def _file(name):
    safe = re.sub(r"[^\w\- ]", "_", name).strip() or "perfil"
    return folder() / f"{safe}.json"


def list_profiles():
    out = []
    for p in sorted(folder().glob("*.json")):
        try:
            out.append(json.loads(p.read_text()).get("name", p.stem))
        except (OSError, ValueError):
            pass
    return out


def capture(card):
    return {n: card.get(n) for n in PROFILE_CONTROLS if card.has(n)}


SOFTFX_KEYS = ("bass", "voice", "clarity", "width", "leveler", "leveler_level", "eq_on", "eq")


def save(card, name):
    from . import softfx
    s = softfx.settings()
    data = {"name": name, "version": 1, "controls": capture(card),
            "softfx": {k: s[k] for k in SOFTFX_KEYS}}
    _file(name).write_text(json.dumps(data, indent=2, ensure_ascii=False))


def load(name):
    return json.loads(_file(name).read_text())


def apply(card, name):
    data = load(name)
    failed = [n for n, v in data.get("controls", {}).items() if v is not None and not card.set(n, v)]
    if isinstance(data.get("softfx"), dict):   # perfiles de la v0.1 no lo tienen
        from . import softfx
        s = softfx.settings()
        s.update({k: v for k, v in data["softfx"].items() if k in SOFTFX_KEYS})
        softfx.save_settings(s)
        if softfx.running_pid():
            softfx.apply_live(s)
    return failed


def delete(name):
    f = _file(name)
    if f.exists():
        f.unlink()


def export(name, dest):
    dest.write_text(_file(name).read_text())


def import_file(src):
    data = json.loads(src.read_text())
    if "controls" not in data:
        raise ValueError(_("El archivo no es un perfil de AE-5 Control."))
    name = data.get("name") or src.stem
    _file(name).write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return name


def ensure_default(card):
    """Crea el perfil «Plano» (efectos apagados, ecualizador Flat) si no hay ninguno."""
    if list_profiles() or not card.ok:
        return
    ctrls = {}
    for n in PROFILE_CONTROLS:
        if not card.has(n):
            continue
        if n.startswith("FX: ") and n.endswith("Playback Switch"):
            ctrls[n] = False
        elif n == "FX: Equalizer Preset Switch":
            ctrls[n] = "Flat"
    (folder() / "Plano.json").write_text(json.dumps(
        {"name": "Plano", "version": 1, "controls": ctrls}, indent=2, ensure_ascii=False))
