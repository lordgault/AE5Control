# SPDX-License-Identifier: GPL-3.0-or-later
"""Consultas a PipeWire con pw-dump y wpctl .

Se cambian el volumen, el silencio, la tarjeta predeterminada y una sola ruta
(use_lineout). Nunca con `pw-cli set-param ... Route` a ciegas, que pasó la
tarjeta a S/PDIF (Registro, Entrada 15).
"""

import json
import re

from . import system
from .i18n import _


# La ruta que hace sonar la toma trasera. Las «Auriculares / …» silencian «Front».
LINEOUT = "analog-output-lineout;output-speaker"


class PwState:
    def __init__(self):
        self.ok = False
        self.error = ""
        self.device_id = None
        self.sink_id = None
        self.sink_name = ""
        self.sink_label = ""      # nombre para enseñar
        self.source_id = None
        self.source_name = ""
        self.source_label = ""
        self.routes = []          # nombres de rutas activas de salida
        self.lineout_index = None  # número de la ruta «Línea de salida / Altavoz»
        self.profile = ""
        self.default_sink = False
        self.sink_muted = False

    @property
    def lineout_route(self):
        return any("lineout" in r.split(";")[0] for r in self.routes)

    @property
    def digital(self):
        """La salida óptica está activa (perfil iec958 elegido en el programa)."""
        return "output:iec958" in self.profile

    @property
    def headphones_route(self):
        return any("headphones" in r.split(";")[0] for r in self.routes)


def card_of(props):
    for key in ("api.alsa.card", "alsa.card", "api.alsa.pcm.card"):
        if key in props:
            try:
                return int(props[key])
            except (TypeError, ValueError):
                pass
    return None


def dump():
    """Objetos de PipeWire (pw-dump). Devuelve (lista, error)."""
    code, out, err = system.run(["pw-dump"], timeout=10)
    if code != 0:
        return [], err.strip() or _("pw-dump no está disponible")
    try:
        return json.loads(out), ""
    except ValueError:
        return [], _("pw-dump devolvió datos no válidos")


def state(card_index):
    st = PwState()
    if system.simulated():
        st.ok, st.device_id, st.sink_id, st.source_id = True, 48, 61, 62
        st.sink_name = "alsa_output.pci-0000_03_00.0.analog-stereo"
        st.source_name = "alsa_input.pci-0000_03_00.0.analog-stereo"
        st.sink_label = st.source_label = "Sound BlasterX AE-5 Plus Estéreo analógico"
        from . import spdif
        st.routes, st.default_sink = ["analog-output-lineout;output-speaker"], True
        st.profile = spdif.device(card_index)[2]
        st.sink_muted = 61 in _sim_muted
        return st
    objs, st.error = dump()
    if st.error:
        return st
    default_sink_name = ""
    for o in objs:
        if o.get("type") == "PipeWire:Interface:Metadata":
            for m in o.get("metadata") or []:
                if m.get("key") == "default.audio.sink":
                    v = m.get("value")
                    if isinstance(v, dict):
                        default_sink_name = v.get("name", "")
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") == "PipeWire:Interface:Device" and props.get("device.api") == "alsa" \
                and card_of(props) == card_index:
            st.device_id = o.get("id")
            params = info.get("params") or {}
            for r in params.get("Route") or []:
                if r.get("direction") == "Output":
                    st.routes.append(r.get("name", ""))
            st.lineout_index = next((r.get("index") for r in params.get("EnumRoute") or []
                                     if r.get("direction") == "Output" and r.get("name") == LINEOUT), None)
            for p in params.get("Profile") or []:
                st.profile = p.get("name", "")
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        same = (st.device_id is not None and props.get("device.id") == st.device_id) or \
               card_of(props) == card_index
        if not same:
            continue
        mc = props.get("media.class", "")
        if mc == "Audio/Sink" and st.sink_id is None:
            st.sink_id, st.sink_name, st.sink_label = o.get("id"), props.get("node.name", ""), _label(props)
            st.sink_muted = _node_volume(info)[1]
        elif mc == "Audio/Source" and st.source_id is None:
            st.source_id, st.source_name, st.source_label = o.get("id"), props.get("node.name", ""), _label(props)
    st.default_sink = bool(st.sink_name) and st.sink_name == default_sink_name
    st.ok = st.device_id is not None
    if not st.ok:
        st.error = _("PipeWire no muestra la tarjeta")
    return st


_sim_vol = {61: 0.83}       # las que no estén, al 100 %
_sim_muted = set()


def _node_volume(info):
    """(volumen, silencio) de un nodo de pw-dump. wpctl enseña la raíz cúbica
    del valor que guarda PipeWire: 0,125 es un 50 %."""
    for p in (info.get("params") or {}).get("Props") or []:
        if "mute" in p or "channelVolumes" in p:
            raw = max(p.get("channelVolumes") or [p.get("volume", 1.0)])
            return round(raw ** (1 / 3), 2), bool(p.get("mute"))
    return None, False


def get_volume(node_id):
    """Volumen (0.0-1.5) y silencio de un nodo, con wpctl."""
    if system.simulated():
        return _sim_vol.get(node_id, 1.0), node_id in _sim_muted
    if node_id is None:
        return None, False
    code, out, _ = system.run(["wpctl", "get-volume", str(node_id)])
    m = re.search(r"Volume:\s*([\d.]+)", out)
    if code != 0 or not m:
        return None, False
    return float(m.group(1)), "MUTED" in out


# Programas cuya barra de volumen no sigue a PipeWire, pero sí al volumen que se les
# pide por MPRIS (el control de reproductores de Linux). Al pedírselo, Spotify cambia
# también el de PipeWire (medido con la 1.2.95: diagnostico/tarjetas_spotify_2.txt).
PLAYERS = {"Spotify": "org.mpris.MediaPlayer2.spotify"}


def _set_player_volume(player, value):
    code, _o, _e = system.run(["busctl", "--user", "set-property", player, "/org/mpris/MediaPlayer2",
                               "org.mpris.MediaPlayer2.Player", "Volume", "d", f"{value:.2f}"], timeout=3)
    return code == 0


def set_volume(node_id, value, player=None):
    """`player` es el nombre MPRIS del programa, si está en PLAYERS. Se cambia también
    PipeWire: si el programa no responde, o ya creía tener ese valor, no lo haría él."""
    if system.simulated():
        _sim_vol[node_id] = value
        return True
    if node_id is None:
        return False
    value = max(0.0, min(1.0, value))
    if player:
        _set_player_volume(player, value)
    code, _, _ = system.run(["wpctl", "set-volume", str(node_id), f"{value:.2f}"])
    return code == 0


def set_mute(node_id, muted):
    if system.simulated():
        (_sim_muted.add if muted else _sim_muted.discard)(node_id)
        return True
    if node_id is None:
        return False
    code, _, _ = system.run(["wpctl", "set-mute", str(node_id), "1" if muted else "0"])
    return code == 0


def use_lineout(st):
    """Elige la ruta «Línea de salida / Altavoz». wpctl busca él mismo a qué
    parte de la tarjeta corresponde; al darlo a mano con pw-cli se equivocó
    (pasó a la salida óptica; Registro, Entrada 15)."""
    if system.simulated():
        return True
    if st.sink_id is None or st.lineout_index is None or st.digital:
        return False
    code, _, _ = system.run(["wpctl", "set-route", str(st.sink_id), str(st.lineout_index)])
    return code == 0


def set_default(node_id):
    if system.simulated() or node_id is None:
        return True
    code, _, _ = system.run(["wpctl", "set-default", str(node_id)])
    return code == 0


def short_description(desc):
    """Acorta el nombre que da PipeWire a una tarjeta.

    Las tarjetas PCI salen con el nombre del chip, la lista de modelos que lo
    usan entre corchetes y, a veces, el códec entre paréntesis con el modelo
    exacto entre corchetes, p. ej. «CA0132 Sound Core3D [Sound Blaster Recon3D
    / Z-Series / Sound BlasterX AE-5 Plus] (CA0132 Sound Core3D - CA0113
    [ Sound BlasterX AE-5 Plus]) Estéreo analógico». Queda el modelo exacto
    (o, si no lo hay, la lista de los corchetes) y lo que va al final:
    «Sound BlasterX AE-5 Plus Estéreo analógico». Los nombres sin corchetes
    (USB, HDMI) no se tocan.
    """
    m = re.match(r"^[^\[]*\[([^\]]+)\]\s*(.*)$", desc)
    if not m:
        return desc
    # En algunos arranques la AE-5 se identifica como otra (Audigy Fx) y solo
    # aparece en la lista de modelos.
    name = next((p for p in m.group(1).split(" / ") if "AE-5" in p), m.group(1)).strip()
    rest = m.group(2).strip()
    if rest.startswith("("):     # paréntesis con el códec, que puede llevar corchetes dentro
        depth, end = 0, len(rest)
        for i, ch in enumerate(rest):
            depth += ch == "("
            depth -= ch == ")"
            if depth == 0:
                end = i + 1
                break
        exact = re.search(r"\[\s*([^\]]+?)\s*\]", rest[:end])
        if exact:
            name = exact.group(1)
        rest = rest[end:].strip()
    return f"{name} {rest}".strip() if name else desc


def _label(props):
    """Nombre de un nodo para enseñarlo."""
    return short_description(props.get("node.description") or props.get("node.nick") or props.get("node.name", "?"))


class Node:
    volume, muted = None, False
    player = None     # nombre MPRIS, en los programas de PLAYERS
    detail = ""       # qué suena, en un programa; el perfil, en una tarjeta (solo en mixer)

    def __init__(self, nid, name, description, card=None):
        self.id = nid
        self.name = name
        self.description = description
        self.card = card       # índice ALSA, o None (Bluetooth, etc.)


_SIM_NODES = {
    "Audio/Sink": [
        Node(61, "alsa_output.pci-0000_03_00.0.analog-stereo", short_description(
            "CA0132 Sound Core3D [Sound Blaster Recon3D / Z-Series / Sound BlasterX AE-5 Plus] "
            "(CA0132 Sound Core3D - CA0113 [ Sound BlasterX AE-5 Plus]) Estéreo analógico"), 0),
        Node(47, "alsa_output.usb-Razer_Barracuda_X_2.4.analog-stereo", "Razer Barracuda X 2.4 Estéreo analógico", 4),
        Node(45, "alsa_output.pci-0000_08_00.1.hdmi-stereo", "AD104 High Definition Audio Controller Estéreo digital (HDMI)", 1),
    ],
    "Audio/Source": [
        Node(62, "alsa_input.pci-0000_03_00.0.analog-stereo", "Sound BlasterX AE-5 Plus Estéreo analógico", 0),
        Node(46, "alsa_input.usb-Razer_Barracuda_X_2.4.mono-fallback", "Razer Barracuda X 2.4 Mono", 4),
        Node(34, "alsa_input.usb-Elgato_Game_Capture_HD60_X.analog-stereo", "Game Capture HD60 X Estéreo analógico", 3),
    ],
}
_sim_default = {"Audio/Sink": 61, "Audio/Source": 62}


def nodes(media_class, objs=None):
    """Salidas ("Audio/Sink") o entradas ("Audio/Source") de PipeWire. `objs`
    es lo que dio dump(), si ya se tiene.
    Devuelve (lista de Node, id del predeterminado o None)."""
    if system.simulated():
        return list(_SIM_NODES[media_class]), _sim_default[media_class]
    if objs is None:
        objs, _err = dump()
    key = "default.audio.sink" if media_class == "Audio/Sink" else "default.audio.source"
    default_name = ""
    dev_card, board = {}, {}
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") == "PipeWire:Interface:Metadata":
            for m in o.get("metadata") or []:
                if m.get("key") == key and isinstance(m.get("value"), dict):
                    default_name = m["value"].get("name", "")
        if o.get("type") == "PipeWire:Interface:Device":
            dev_card[o.get("id")] = card_of(props)
            if _on_board(props):
                board[o.get("id")] = _device_name(props)
    from . import softfx
    result, default_id = [], None
    if default_name == softfx.NODE_NAME:   # el filtro de efectos es la salida: cuenta como la tarjeta a la que manda el sonido
        default_name = softfx.settings().get("target", "")
    for o in objs:
        props = (o.get("info") or {}).get("props") or {}
        if o.get("type") != "PipeWire:Interface:Node" or props.get("media.class") != media_class:
            continue
        if props.get("node.name") == softfx.NODE_NAME:
            continue
        card = card_of(props)
        if card is None:
            card = dev_card.get(props.get("device.id"))
        label = _label(props)
        if props.get("device.id") in board:
            label = f"{board[props['device.id']]} {props.get('device.profile.description', '')}".strip()
        n = Node(o.get("id"), props.get("node.name", ""), label, card)
        result.append(n)
        if n.name == default_name:
            default_id = n.id
    return result, default_id


# Los sonidos del propio programa (silencio de infx.py, prueba del micro) llevan
# esta marca para que el Mezclador no los enseñe como si fueran un programa.
INTERNAL = "ae5control.internal"
INTERNAL_ARGS = ["-P", "{ %s = true }" % INTERNAL]

_SIM_STREAMS = [("Firefox", "YouTube"), ("VLC media player", "Película.mkv"), ("Steam", "Juego")]


def _app_node(o, info, props):
    n = Node(o.get("id"), props.get("node.name", ""),
             props.get("application.name") or props.get("node.description") or props.get("node.name", "?"))
    n.player = PLAYERS.get(n.description)
    n.detail = props.get("media.name", "")
    if n.detail == n.description:
        n.detail = ""
    n.volume, n.muted = _node_volume(info)
    return n


def mixer():
    """Todo lo del Mezclador con una sola lectura: (programas, salidas,
    entradas, id de la salida predeterminada, id de la entrada predeterminada,
    tarjetas apagadas)."""
    from . import softfx
    if system.simulated():
        apps = []
        for i, (name, detail) in enumerate(_SIM_STREAMS):
            n = Node(100 + i, name, name)
            n.detail = detail
            apps.append(n)
        outs, ins = list(_SIM_NODES["Audio/Sink"]), list(_SIM_NODES["Audio/Source"])
        for n in outs + ins:
            n.detail = next((d for d in ("Estéreo analógico", "Mono") if n.description.endswith(d)), "")
        for n in apps + outs + ins:
            n.volume, n.muted = _sim_vol.get(n.id, 1.0), n.id in _sim_muted
        return apps, outs, ins, _sim_default["Audio/Sink"], _sim_default["Audio/Source"], idle_devices()
    objs, _err = dump()
    outs, d_out = nodes("Audio/Sink", objs)
    ins, d_in = nodes("Audio/Source", objs)
    by_id = {n.id: n for n in outs + ins}
    apps = []
    for o in objs:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("id") in by_id:
            n = by_id[o.get("id")]
            n.volume, n.muted = _node_volume(info)
            n.detail = props.get("device.profile.description", "")
        elif props.get("node.name") == softfx.NODE_NAME:
            # Con los efectos por software, las teclas de volumen mueven esta salida.
            n = Node(o.get("id"), softfx.NODE_NAME, _("Efectos por software"))
            n.volume, n.muted = _node_volume(info)
            outs.append(n)
        elif props.get("media.class") == "Stream/Output/Audio" and not props.get(INTERNAL) \
                and props.get("node.name") != softfx.NODE_NAME + "_out":
            apps.append(_app_node(o, info, props))
    apps.sort(key=lambda n: (n.description.casefold(), n.id))
    return apps, outs, ins, d_out, d_in, idle_devices(objs)


def set_default_node(media_class, node_id):
    if system.simulated():
        _sim_default[media_class] = node_id
        return True
    return set_default(node_id)


class Idle:
    """Una tarjeta apagada: PipeWire la conoce, pero no le ha puesto salida ni entrada."""

    def __init__(self, did, name, profile):
        self.id = did
        self.name = name
        self.profile = profile     # número del perfil que la enciende, o None


_sim_idle = [Idle(53, _("Placa madre") + " (Realtek ALC887-VD)", 1)]


def _on_board(props):
    """La tarjeta de la placa madre: PCI con un códec de Realtek."""
    return props.get("device.bus") == "pci" and props.get("alsa.mixer_name", "").startswith("Realtek")


def _device_name(props):
    """Nombre de una tarjeta. La de la placa madre sale en PipeWire con el nombre
    del chipset («Starship/Matisse HD Audio Controller»), que no dice nada."""
    if _on_board(props):
        return _("Placa madre") + f" ({props['alsa.mixer_name']})"
    return short_description(props.get("device.description") or props.get("device.name", "?"))


def _best_profile(params):
    """El perfil con más prioridad que da sonido analógico. WirePlumber no lo pone
    solo si no detecta nada enchufado, pero se puede elegir."""
    found = [p for p in params.get("EnumProfile") or [] if "analog" in p.get("name", "")]
    return max(found, key=lambda p: p.get("priority", 0)).get("index") if found else None


def idle_devices(objs=None):
    """Tarjetas que PipeWire conoce pero que no tienen ninguna salida ni
    entrada (perfil «Apagado»; WirePlumber lo elige, por ejemplo, si no hay
    nada enchufado). Visto en el equipo del usuario con la tarjeta de la placa
    madre (diagnostico/tarjetas_spotify_1.txt). Devuelve una lista de Idle."""
    if system.simulated():
        return list(_sim_idle)
    if objs is None:
        objs, _err = dump()
    used = set()
    devices = []
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") == "PipeWire:Interface:Node" and props.get("media.class") in ("Audio/Sink", "Audio/Source"):
            try:
                used.add(int(props.get("device.id")))
            except (TypeError, ValueError):
                pass
        elif o.get("type") == "PipeWire:Interface:Device" and props.get("media.class") == "Audio/Device":
            devices.append(Idle(o.get("id"), _device_name(props), _best_profile(info.get("params") or {})))
    return [d for d in devices if d.id not in used]


def wake_device(idle):
    """Enciende una tarjeta apagada. `save: false`: WirePlumber no lo recuerda, y la
    tarjeta vuelve a depender de lo que haya enchufado en el próximo inicio."""
    if idle.profile is None:
        return False
    if system.simulated():
        _sim_idle.clear()
        return True
    code, _o, _e = system.run(["pw-cli", "set-param", str(idle.id), "Profile",
                               '{ "index": %d, "save": false }' % idle.profile])
    return code == 0
