# SPDX-License-Identifier: GPL-3.0-or-later
"""Luces LED de la AE-5, con los controles que da el driver ca0132.

- Tira LED externa: «AE-5 LED Strip» y «AE-5 LED Strip Count», desde el kernel 7.4.
- Luces de la tarjeta: «AE-5 On-Card LEDs», en el código del kernel 7.5.

Los colores van en bytes, rojo, verde y azul de cada luz. El driver solo pone un
color fijo: no tiene brillo ni efectos, y no recuerda nada al apagar. El brillo se
hace aquí bajando el color, y el guardián repone lo elegido al iniciar sesión.
Leído en ca0132.c el 27-12-2026; sin probar en una tarjeta."""

import re

from . import alsa, config

CARD = "AE-5 On-Card LEDs"
STRIP = "AE-5 LED Strip"
STRIP_COUNT = "AE-5 LED Strip Count"
CARD_LEDS = 5
MAX_STRIP = 100
RED = "#e3202d"

DEFAULTS = {
    "card": {"on": True, "brightness": 100, "colors": [RED] * CARD_LEDS},
    "strip": {"on": True, "brightness": 100, "colors": [RED], "count": 10},
}


def has_card(card):
    return card.has(CARD)


def has_strip(card):
    return card.has(STRIP) and card.has(STRIP_COUNT)


def available(card):
    return has_card(card) or has_strip(card)


def saved(cfg, zone):
    """True si el usuario ha elegido algo. Si no, el programa no toca esas luces."""
    return isinstance((cfg.get("lights") or {}).get(zone), dict)


def _int(value, lo, hi, default):
    return max(lo, min(hi, value)) if isinstance(value, int) and not isinstance(value, bool) else default


def settings(cfg, zone):
    """Lo elegido para "card" o "strip", completado y con valores válidos."""
    base = DEFAULTS[zone]
    d = (cfg.get("lights") or {}).get(zone) if saved(cfg, zone) else {}
    out = {"on": d.get("on", True) is not False,
           "brightness": _int(d.get("brightness"), 1, 100, base["brightness"])}
    colors = d.get("colors")
    colors = colors if isinstance(colors, list) else []
    out["colors"] = [c if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) else RED
                     for c in (colors + base["colors"])[:len(base["colors"])]]
    if zone == "strip":
        out["count"] = _int(d.get("count"), 1, MAX_STRIP, base["count"])
    return out


def store(zone, values):
    cfg = config.load()
    lights = dict(cfg.get("lights") or {})
    lights[zone] = values
    cfg["lights"] = lights
    config.save(cfg)


def rgb(color, brightness=100):
    return [round(int(color[i:i + 2], 16) * brightness / 100) for i in (1, 3, 5)]


def frame(zone, values):
    """Los bytes que se mandan al control."""
    n = CARD_LEDS if zone == "card" else MAX_STRIP
    if not values["on"]:
        return [0] * (n * 3)
    colors = values["colors"] if zone == "card" else values["colors"][:1] * n
    return [b for c in colors for b in rgb(c, values["brightness"])]


def _write(card, name, data, force):
    if force and card.mixer.get_all(name) == data:
        # Tras arrancar, el driver recuerda «todo apagado» sin haberlo mandado, y no
        # escribe si el valor es el que recuerda: se pone antes otro distinto.
        card.mixer.set_bytes(name, [data[0] ^ 1] + data[1:])
    card.mixer.set_bytes(name, data)


def apply(card, zone, values, force=False):
    """Pone las luces. False si el driver no tiene el control o lo rechaza."""
    try:
        if zone == "card":
            if not has_card(card):
                return False
            _write(card, CARD, frame(zone, values), force)
        else:
            if not has_strip(card):
                return False
            if not values["on"]:
                # Se apagan todas, también las que queden más allá del número elegido.
                card.mixer.set(STRIP_COUNT, MAX_STRIP)
                _write(card, STRIP, frame(zone, values), force)
            else:
                card.mixer.set(STRIP_COUNT, values["count"])
                _write(card, STRIP, frame(zone, values), force)
        return True
    except alsa.AlsaError:
        return False


def restore(card, cfg):
    """Al iniciar sesión: repone lo que eligió el usuario. Devuelve las zonas puestas."""
    return [z for z in ("card", "strip") if saved(cfg, z) and apply(card, z, settings(cfg, z), force=True)]
