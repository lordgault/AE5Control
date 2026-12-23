# SPDX-License-Identifier: GPL-3.0-or-later
"""Perfiles: guardan y recuperan los controles de sonido de la tarjeta.

Cada perfil es un JSON en ~/.config/ae5-control/perfiles/ con el valor de
cada control. No guarda los controles de salida que mantiene el guardián.
"""

import json
import re

from . import alsa, config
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

# Controles que están en PROFILE_CONTROLS (para «Lo último que dejé») pero que
# un perfil no guarda ni cambia: siguen como los deje el usuario al cambiar de
# perfil. Los efectos de voz, por petición del usuario (21-12-2026, versión 0.8.10),
# y la ganancia del micrófono (21-12-2026, versión 0.8.15).
NOT_IN_PROFILES = {
    "Mic Boost Capture Switch",
    "Enable InFX Capture Switch", "FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch",
    "Wedge Angle Capture Volume", "FX: Mic SVM Capture Switch", "SVM Level Capture Volume",
    "VoiceFX Capture Switch",
}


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
    """Todos los controles, para «Lo último que dejé»."""
    return {n: card.get(n) for n in PROFILE_CONTROLS if card.has(n)}


def save(card, name):
    ctrls = {n: v for n, v in capture(card).items() if n not in NOT_IN_PROFILES}
    data = {"name": name, "version": 1, "controls": ctrls}
    _file(name).write_text(json.dumps(data, indent=2, ensure_ascii=False))


def load(name):
    return json.loads(_file(name).read_text())


def _fits(card, name, value):
    """Un sí/no guardado para un control que en la tarjeta es una lista no se
    aplica: pasaba con «Cambio de voz» en los perfiles de la tarjeta simulada
    hasta la 0.8.1 (True habría puesto la segunda voz de la lista)."""
    if isinstance(value, bool) and card.has(name):
        ci = card.info_of(name)
        return ci is None or ci.type != alsa.TYPE_ENUMERATED
    return True


def apply(card, name):
    data = load(name)
    # Los perfiles guardados antes de la 0.8.10 pueden llevar «Enable InFX»: se ignora.
    failed = [n for n, v in data.get("controls", {}).items()
              if v is not None and n not in NOT_IN_PROFILES and _fits(card, n, v) and not card.set(n, v)]
    card.refresh_mic_boost()   # al cambiar de perfil el micro perdía volumen (Entrada 86)
    return failed


def delete(name):
    """Borra el perfil y quita sus referencias de la configuración."""
    _file(name).unlink(missing_ok=True)
    cfg = config.load()
    if cfg.get("active_profile") == name:
        cfg["active_profile"] = ""
    if cfg.get("startup_load") == f"profile:{name}":
        cfg["startup_load"] = "last"
    config.save(cfg)


def exists(name):
    return _file(name).exists()


def export(name, dest):
    dest.write_text(_file(name).read_text())


def import_file(src):
    data = json.loads(src.read_text())
    if "controls" not in data:
        raise ValueError(_("El archivo no es un perfil de AE-5 Control."))
    base = name = data.get("name") or src.stem
    n = 2
    while exists(name):      # no pisar un perfil que ya está
        name = f"{base} {n}"
        n += 1
    data["name"] = name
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


# ----- perfiles de los efectos por software (otras tarjetas) -----
# Van aparte, en perfiles/software/<tarjeta>/<nombre>.json: cada uno es de una
# tarjeta concreta (la de PipeWire a la que se aplica).

SOFTFX_KEYS = ("bass", "voice", "clarity", "width", "leveler", "leveler_level", "eq_on", "eq")


def _safe(text):
    return re.sub(r"[^\w\- .]", "_", text).strip() or "x"


def soft_folder(card_name=None):
    d = folder() / "software"
    if card_name:
        d = d / _safe(card_name)
    d.mkdir(parents=True, exist_ok=True)
    return d


def soft_list(card_name=None):
    """Perfiles de efectos por software: lista de dicts {name, card, label, path},
    de una tarjeta o de todas, ordenados por tarjeta y nombre."""
    out = []
    for p in sorted(soft_folder().glob("*/*.json")):
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if card_name and d.get("card") != card_name:
            continue
        out.append({"name": d.get("name", p.stem), "card": d.get("card", ""),
                    "label": d.get("card_label") or d.get("card", ""), "path": p})
    return out


def soft_flat(card_name, card_label):
    """El perfil «Plano» de una tarjeta: todos los efectos a cero. No es un
    archivo; existe siempre para cada tarjeta."""
    return {"name": _("Plano"), "card": card_name, "label": card_label, "path": None, "flat": True}


def soft_groups(extra=None):
    """Perfiles por tarjeta, cada grupo con «Plano» delante: lista de
    (card, label, [entradas]). `extra` = (card, label) de una tarjeta que debe
    salir aunque no tenga perfiles guardados (la salida actual)."""
    by_card = {}
    if extra:
        by_card[extra[0]] = (extra[1], [])
    for e in soft_list():
        by_card.setdefault(e["card"], (e["label"], []))[1].append(e)
    return [(card, label, [soft_flat(card, label)] + entries)
            for card, (label, entries) in by_card.items()]


def _key(entry):
    return "" if entry.get("flat") else entry["name"]


def soft_active(card_name):
    """Nombre del último perfil puesto en esa tarjeta ("" = Plano, None = ninguno)."""
    return (config.load().get("soft_active") or {}).get(card_name)


def soft_is_active(entry):
    return soft_active(entry["card"]) == _key(entry)


def _set_active(card_name, key):
    cfg = config.load()
    act = dict(cfg.get("soft_active") or {})
    if key is None:
        act.pop(card_name, None)
    else:
        act[card_name] = key
    cfg["soft_active"] = act
    config.save(cfg)


def soft_save(name, card_name, card_label, settings):
    data = {"name": name, "version": 1, "kind": "softfx", "card": card_name, "card_label": card_label,
            "softfx": {k: settings[k] for k in SOFTFX_KEYS}}
    p = soft_folder(card_name) / f"{_safe(name)}.json"
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    _set_active(card_name, name)
    return p


def soft_apply(entry, ae5_index):
    """Pone los efectos del perfil, los activa y manda el sonido a su tarjeta
    (si está conectada). Devuelve (ok, error)."""
    from . import pipewire, softfx
    if entry.get("flat"):
        values = {k: (list(v) if isinstance(v, list) else v)
                  for k, v in softfx.DEFAULTS.items() if k in SOFTFX_KEYS}
    else:
        values = (json.loads(entry["path"].read_text()).get("softfx") or {})
    s = softfx.settings()
    s.update({k: v for k, v in values.items() if k in SOFTFX_KEYS})
    s["enabled"] = True
    softfx.save_settings(s)
    _set_active(entry["card"], _key(entry))
    nodes, _d = pipewire.nodes("Audio/Sink")
    node = next((n for n in nodes if n.name == entry["card"]), None)
    if node is None:
        return False, "card"
    return softfx.route_to(node, ae5_index)


def soft_delete(entry):
    if soft_is_active(entry):
        _set_active(entry["card"], None)
    try:
        entry["path"].unlink()
    except OSError:
        pass
