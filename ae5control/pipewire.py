# SPDX-License-Identifier: GPL-3.0-or-later
"""Consultas a PipeWire con pw-dump y wpctl (solo lectura, salvo el volumen).

El programa NO cambia rutas ni perfiles de PipeWire: un `pw-cli set-param ...
Route` a ciegas pasó la tarjeta a S/PDIF (Registro, Entrada 15). Si la ruta
no es la buena, se le dice al usuario cómo elegirla en GNOME.
"""

import json
import re

from . import system
from .i18n import _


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
        self.profile = ""
        self.default_sink = False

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
        elif mc == "Audio/Source" and st.source_id is None:
            st.source_id, st.source_name, st.source_label = o.get("id"), props.get("node.name", ""), _label(props)
    st.default_sink = bool(st.sink_name) and st.sink_name == default_sink_name
    st.ok = st.device_id is not None
    if not st.ok:
        st.error = _("PipeWire no muestra la tarjeta")
    return st


_sim_vol = {"sink": 0.83, "source": 1.0}


def get_volume(node_id):
    """Volumen (0.0-1.5) y silencio de un nodo, con wpctl."""
    if system.simulated():
        return _sim_vol["sink" if node_id == 61 else "source"], False
    if node_id is None:
        return None, False
    code, out, _ = system.run(["wpctl", "get-volume", str(node_id)])
    m = re.search(r"Volume:\s*([\d.]+)", out)
    if code != 0 or not m:
        return None, False
    return float(m.group(1)), "MUTED" in out


def set_volume(node_id, value):
    if system.simulated():
        _sim_vol["sink" if node_id == 61 else "source"] = value
        return True
    if node_id is None:
        return False
    code, _, _ = system.run(["wpctl", "set-volume", str(node_id), f"{max(0.0, min(1.0, value)):.2f}"])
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
    name = m.group(1).strip()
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


def nodes(media_class):
    """Salidas ("Audio/Sink") o entradas ("Audio/Source") de PipeWire.
    Devuelve (lista de Node, id del predeterminado o None)."""
    if system.simulated():
        return list(_SIM_NODES[media_class]), _sim_default[media_class]
    objs, _err = dump()
    key = "default.audio.sink" if media_class == "Audio/Sink" else "default.audio.source"
    default_name = ""
    dev_card = {}
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if o.get("type") == "PipeWire:Interface:Metadata":
            for m in o.get("metadata") or []:
                if m.get("key") == key and isinstance(m.get("value"), dict):
                    default_name = m["value"].get("name", "")
        if o.get("type") == "PipeWire:Interface:Device":
            dev_card[o.get("id")] = card_of(props)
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
        n = Node(o.get("id"), props.get("node.name", ""),
                 _label(props), card)
        result.append(n)
        if n.name == default_name:
            default_id = n.id
    return result, default_id


def set_default_node(media_class, node_id):
    if system.simulated():
        _sim_default[media_class] = node_id
        return True
    return set_default(node_id)


def idle_devices():
    """Tarjetas que PipeWire conoce pero que no tienen ninguna salida ni
    entrada (perfil «Apagado»; WirePlumber lo elige, por ejemplo, si no hay
    nada enchufado). GNOME las muestra igualmente en Configuración → Sonido.
    Devuelve una lista de nombres. Comprobado en el equipo del usuario el
    21-12-2026 con la tarjeta integrada de la placa (diagnostico/wpctl_integrada.txt)."""
    if system.simulated():
        return ["Starship/Matisse HD Audio Controller"]
    objs, _err = dump()
    used = set()
    devices = []
    for o in objs:
        props = (o.get("info") or {}).get("props") or {}
        if o.get("type") == "PipeWire:Interface:Node" and props.get("media.class") in ("Audio/Sink", "Audio/Source"):
            try:
                used.add(int(props.get("device.id")))
            except (TypeError, ValueError):
                pass
        elif o.get("type") == "PipeWire:Interface:Device" and props.get("media.class") == "Audio/Device":
            devices.append((o.get("id"), short_description(props.get("device.description")
                                                           or props.get("device.name", "?"))))
    return [name for did, name in devices if did not in used]
