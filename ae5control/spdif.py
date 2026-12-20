# SPDX-License-Identifier: GPL-3.0-or-later
"""Salida óptica (S/PDIF) de la AE-5: estéreo, Dolby Digital 5.1 y paso directo.

SIN PROBAR con un receptor: el autor no tiene nada conectado a la salida
óptica. Lo que hay aquí sale de la documentación de PipeWire y de ALSA.

- La tarjeta NO codifica en Linux: el driver ca0132 no tiene Dolby Digital
  Live ni DTS Connect. El Dolby Digital 5.1 (AC3) lo codifica el procesador
  con el complemento «a52» de ALSA (paquete libasound2-plugins), que PipeWire
  ofrece como perfil «output:iec958-ac3-surround-51».
- El paso directo deja que el reproductor (VLC, Kodi, mpv) mande tal cual el
  AC3 o el DTS de una película. PipeWire lo permite en la salida digital
  estéreo si se activan esos códecs en el nodo («iec958.codecs»).
- Mientras la salida óptica está activa, PipeWire solo usa la salida digital
  de la tarjeta: las tomas analógicas (auriculares, altavoces) no suenan.

Este es el único sitio del programa que cambia el perfil de PipeWire, y solo
cuando el usuario lo pide. Las rutas no se tocan (Registro, Entrada 15).
"""

import json

from . import config, system
from .i18n import _

MODES = ("off", "pcm", "ac3")
OUTPUT_KEY = {"pcm": "iec958-stereo", "ac3": "iec958-ac3-surround-51"}
SPDIF_SWITCH = "IEC958 Playback Switch"       # en el equipo de Patrick estaba apagado (diagnostico/ac3_dts_1.txt)
PASSTHROUGH_CODECS = ("PCM", "AC3", "DTS")   # por S/PDIF no caben E-AC3, TrueHD ni DTS-HD


def mode_labels():
    return {
        "off": _("Apagada (tomas analógicas)"),
        "pcm": _("Estéreo digital"),
        "ac3": _("Dolby Digital 5.1 (AC3)"),
    }


class Profile:
    def __init__(self, index, name, description, available=True):
        self.index = index
        self.name = name
        self.description = description
        self.available = available

    def outputs(self):
        return [p[len("output:"):] for p in self.name.split("+") if p.startswith("output:")]

    def inputs(self):
        return [p[len("input:"):] for p in self.name.split("+") if p.startswith("input:")]


# --- tarjeta simulada -------------------------------------------------------
_SIM_PROFILES = [
    Profile(0, "off", "Apagado"),
    Profile(1, "output:analog-stereo+input:analog-stereo", "Estéreo analógico dúplex"),
    Profile(2, "output:analog-surround-51+input:analog-stereo", "Envolvente analógico 5.1 Salida + Estéreo analógico Entrada"),
    Profile(3, "output:iec958-stereo+input:analog-stereo", "Estéreo digital (IEC958) Salida + Estéreo analógico Entrada"),
    Profile(4, "output:iec958-ac3-surround-51+input:analog-stereo", "Envolvente digital 5.1 (IEC958/AC3) Salida + Estéreo analógico Entrada"),
]
_sim = {"profile": 1, "codecs": ["PCM"]}


def _card_of(props):
    for key in ("api.alsa.card", "alsa.card", "api.alsa.pcm.card"):
        try:
            return int(props[key])
        except (KeyError, TypeError, ValueError):
            pass
    return None


def _dump():
    code, out, _e = system.run(["pw-dump"], timeout=10)
    if code != 0:
        return []
    try:
        return json.loads(out)
    except ValueError:
        return []


def device(card_index):
    """(id del dispositivo de PipeWire, lista de Profile, nombre del perfil actual)."""
    if system.simulated():
        return 48, list(_SIM_PROFILES), _SIM_PROFILES[_sim["profile"]].name
    for o in _dump():
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") != "PipeWire:Interface:Device" or props.get("device.api") != "alsa" \
                or _card_of(props) != card_index:
            continue
        params = info.get("params") or {}
        profs = []
        for p in params.get("EnumProfile") or []:
            if "index" in p and "name" in p:
                profs.append(Profile(p["index"], p["name"], p.get("description", p["name"]),
                                     p.get("available", "unknown") != "no"))
        current = ""
        for p in params.get("Profile") or []:
            current = p.get("name", "")
        return o.get("id"), profs, current
    return None, [], ""


def find_profile(profiles, output_key):
    """El perfil con esa salida; mejor si mantiene el micrófono analógico."""
    cands = [p for p in profiles if output_key in p.outputs()]
    cands.sort(key=lambda p: ("analog-stereo" not in p.inputs(), not p.available, len(p.outputs())))
    return cands[0] if cands else None


def mode_of(profile_name):
    outs = Profile(0, profile_name, "").outputs()
    for mode, key in OUTPUT_KEY.items():
        if key in outs:
            return mode
    return "off"


def current_mode(card_index):
    _d, _p, cur = device(card_index)
    return mode_of(cur)


def available_modes(card_index):
    """Modos que PipeWire ofrece en esta tarjeta (siempre incluye «off»)."""
    return snapshot(card_index)[0]


def snapshot(card_index):
    """(modos disponibles, modo actual) con una sola consulta a PipeWire."""
    _d, profs, cur = device(card_index)
    return ["off"] + [m for m in ("pcm", "ac3") if find_profile(profs, OUTPUT_KEY[m])], mode_of(cur)


def _set_profile(dev_id, prof):
    if system.simulated():
        _sim["profile"] = prof.index
        return True
    code, _o, _e = system.run(["wpctl", "set-profile", str(dev_id), str(prof.index)])
    return code == 0


def set_mode(card_index, mode, card=None):
    """Cambia el perfil de PipeWire de la tarjeta y, si se pasa `card`,
    enciende el interruptor IEC958 del driver. Devuelve (ok, texto)."""
    if mode not in MODES:
        return False, _("Modo desconocido: {m}").format(m=mode)
    dev_id, profs, cur = device(card_index)
    if dev_id is None:
        return False, _("PipeWire no muestra la tarjeta")
    cfg = config.load()
    if mode == "off":
        prev = cfg.get("spdif_prev_profile") or ""
        target = next((p for p in profs if p.name == prev and mode_of(p.name) == "off"), None) \
            or find_profile(profs, "analog-stereo")
    else:
        if mode_of(cur) == "off" and cur and cur != "off":
            cfg["spdif_prev_profile"] = cur      # para volver a lo que había
        target = find_profile(profs, OUTPUT_KEY[mode])
    if target is None:
        if mode == "ac3":
            return False, _("PipeWire no ofrece Dolby Digital en esta tarjeta. Hace falta el complemento a52 de ALSA "
                            "(en Ubuntu, el paquete libasound2-plugins).")
        return False, _("PipeWire no ofrece ese perfil en esta tarjeta.")
    if target.name != cur and not _set_profile(dev_id, target):
        return False, _("wpctl no pudo cambiar el perfil.")
    if card is not None and mode != "off" and card.has(SPDIF_SWITCH):
        card.set(SPDIF_SWITCH, True)
    cfg["spdif_mode"] = mode
    config.save(cfg)
    if mode == "pcm" and cfg.get("spdif_passthrough"):
        set_passthrough(card_index, True, wait=True)
    return True, target.description


# --- paso directo -----------------------------------------------------------
def spdif_sink(card_index):
    """Id del nodo de salida digital estéreo de la tarjeta, o None."""
    if system.simulated():
        return 63 if _SIM_PROFILES[_sim["profile"]].name.startswith("output:iec958-stereo") else None
    for o in _dump():
        props = (o.get("info") or {}).get("props") or {}
        if o.get("type") == "PipeWire:Interface:Node" and props.get("media.class") == "Audio/Sink" \
                and _card_of(props) == card_index and "iec958-stereo" in props.get("node.name", ""):
            return o.get("id")
    return None


def codecs_param(on):
    codecs = PASSTHROUGH_CODECS if on else ("PCM",)
    return '{ params = [ "iec958.codecs" "[ %s ]" ] }' % " ".join(codecs)


def set_passthrough(card_index, on, wait=False):
    """Activa o quita el paso directo de AC3 y DTS. Devuelve (ok, texto).
    PipeWire no lo guarda: el guardián lo vuelve a poner (ensure)."""
    cfg = config.load()
    cfg["spdif_passthrough"] = bool(on)
    config.save(cfg)
    nid = spdif_sink(card_index)
    if nid is None and wait and not system.simulated():
        import time
        for _i in range(6):          # el nodo tarda un poco en aparecer tras cambiar el perfil
            time.sleep(0.5)
            nid = spdif_sink(card_index)
            if nid is not None:
                break
    if nid is None:
        return False, _("La salida óptica no está en «Estéreo digital».")
    if system.simulated():
        _sim["codecs"] = list(PASSTHROUGH_CODECS if on else ("PCM",))
        return True, ""
    code, _o, err = system.run(["pw-cli", "set-param", str(nid), "Props", codecs_param(on)])
    return code == 0, err.strip()


def ensure(card_index, last_node=None):
    """Para el guardián: si el paso directo está pedido y el nodo digital es
    nuevo (PipeWire o WirePlumber se reiniciaron), lo vuelve a poner.
    Devuelve el id del nodo al que se aplicó (o el mismo last_node)."""
    cfg = config.load()
    if not cfg.get("spdif_passthrough"):
        return None
    nid = spdif_sink(card_index)
    if nid is None or nid == last_node:
        return nid if nid == last_node else None
    set_passthrough(card_index, True)
    return nid
