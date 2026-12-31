# SPDX-License-Identifier: GPL-3.0-or-later
"""Efectos por software para las tarjetas que no son la AE-5.

Los efectos de la AE-5 los hace el DSP de la propia tarjeta. Las demás
tarjetas no tienen DSP, así que aquí se hacen con el «filter-chain» de
PipeWire: una salida virtual («AE-5 Control · efectos») que procesa el
sonido y lo manda a la tarjeta elegida. Solo se usan filtros propios de
PipeWire («builtin»), que vienen con Ubuntu 26.04 (PipeWire 1.6.2):
biquads, mezclador, inversor, multiplicación, raíz cuadrada, recíproco,
lineal y recorte (Registro, Entrada 46).

El filtro corre como un proceso aparte (`pipewire -c <archivo>`), que no
depende de que la ventana esté abierta. Los ajustes se cambian en marcha con
`pw-cli set-param … Props` sobre el nodo del filtro (no se tocan rutas ni
perfiles de las tarjetas: Registro, Entrada 15).

Efectos (todos aproximados: no son los algoritmos de Creative):
- Graves: filtro «low shelf» a 100 Hz (parecido a X-Bass).
- Voces: realce en 2,5 kHz (parecido a Dialog Plus).
- Claridad: filtro «high shelf» a 8 kHz (no es el Crystalizer).
- Amplitud estéreo: estéreo ensanchado con medio/lado.
- Volumen igualado: control automático de ganancia con la media del nivel
  (parecido a Smart Volume).
- Ecualizador de 10 bandas.
"""

import json
import math
import os
import re
import signal
import subprocess
import time

from . import config, system

NODE_NAME = "ae5control_fx"
EQ_FREQS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQ_RANGE = 12.0        # ±12 dB por banda

DEFAULTS = {
    "enabled": False,
    "active": False,        # True si el sonido iba por el filtro (para recuperarlo al iniciar sesión)
    "target": "",           # node.name de la tarjeta a la que sale el sonido
    "bass": 0.0,            # dB, 0..12
    "voice": 0.0,           # dB, 0..9
    "clarity": 0.0,         # dB, 0..9
    "width": 0.0,           # 0..1
    "leveler": False,
    "leveler_level": 50,    # 0..100
    "eq_on": True,
    "eq": [0.0] * 10,       # dB por banda
}

CH = ("L", "R")


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def clean(values):
    """Quita de unos ajustes leídos de un archivo los que no son del tipo que toca."""
    out = {}
    for k, v in values.items():
        d = DEFAULTS.get(k)
        if isinstance(d, (bool, str)):
            good = isinstance(v, type(d))
        elif isinstance(d, list):
            good = isinstance(v, list) and all(_number(x) for x in v)
        else:
            good = d is not None and _number(v)
        if good:
            out[k] = v
    return out


def settings():
    s = dict(DEFAULTS)
    saved = config.load().get("softfx")
    s.update(clean(saved) if isinstance(saved, dict) else {})
    s["eq"] = (list(s.get("eq") or []) + [0.0] * 10)[:10]
    return s


def save_settings(s):
    cfg = config.load()
    cfg["softfx"] = s
    config.save(cfg)


# ----- valores de los controles -----

def controls(s):
    """Diccionario {"nodo:Control": valor} con los ajustes actuales."""
    out = {}
    if not s.get("enabled"):
        # Desactivados con el filtro en marcha: todo neutro, sin quitar la salida
        # virtual, para que la música no se corte.
        s = dict(s, bass=0.0, voice=0.0, clarity=0.0, width=0.0, leveler=False, eq_on=False)
    eq = s["eq"] if s.get("eq_on", True) else [0.0] * 10
    boosts = [s["bass"], s["voice"], s["clarity"]] + [max(0.0, g) for g in eq]
    # Bajar la entrada lo que más sube un filtro, para no saturar.
    pre = 10 ** (-max([0.0] + boosts) / 20)
    w = max(0.0, min(1.0, float(s["width"])))
    for c in CH:
        out[f"pre{c}:Mult"] = pre
        out[f"bass{c}:Gain"] = float(s["bass"])
        out[f"voice{c}:Gain"] = float(s["voice"])
        out[f"clar{c}:Gain"] = float(s["clarity"])
        for i, g in enumerate(eq):
            out[f"eq{c}{i}:Gain"] = float(g)
        out[f"wide{c}:Gain 1"] = 1.0 + w
        out[f"wide{c}:Gain 2"] = w
    if s["leveler"]:
        # Nivel objetivo de la media cuadrática: de -30 dBFS (0) a -12 dBFS (100).
        target = 10 ** ((-30 + 18 * s["leveler_level"] / 100) / 20)
        out["lvtarget:Mult"] = target
        out["lvclamp:Min"], out["lvclamp:Max"] = 0.25, 4.0      # de -12 a +12 dB
    else:
        out["lvtarget:Mult"] = 1.0
        out["lvclamp:Min"], out["lvclamp:Max"] = 1.0, 1.0       # ganancia fija 1
    return out


# ----- grafo -----

def _node(name, label, control=None):
    return {"type": "builtin", "name": name, "label": label, "control": control or {}}


def graph(s):
    ctl = controls(s)
    nodes, links = [], []

    def ctl_for(name):
        return {k.split(":", 1)[1]: v for k, v in ctl.items() if k.split(":", 1)[0] == name}

    def add(name, label, **fixed):
        c = ctl_for(name)
        c.update(fixed)
        nodes.append(_node(name, label, c))

    def link(a, b):
        links.append({"output": a, "input": b})

    for c in CH:
        add(f"in{c}", "copy")
        add(f"pre{c}", "linear", Add=0.0)
        link(f"in{c}:Out", f"pre{c}:In")
        add(f"bass{c}", "bq_lowshelf", Freq=100.0, Q=0.7)
        add(f"voice{c}", "bq_peaking", Freq=2500.0, Q=1.0)
        add(f"clar{c}", "bq_highshelf", Freq=8000.0, Q=0.7)
        chain = [f"pre{c}", f"bass{c}", f"voice{c}", f"clar{c}"]
        for i, f in enumerate(EQ_FREQS):
            add(f"eq{c}{i}", "bq_peaking", Freq=float(f), Q=1.41)
            chain.append(f"eq{c}{i}")
        for a, b in zip(chain, chain[1:]):
            link(f"{a}:Out", f"{b}:In")
        add(f"inv{c}", "invert")
        link(f"{chain[-1]}:Out", f"inv{c}:In")
    # Amplitud: L' = (1+w)·L + w·(−R) ; R' = (1+w)·R + w·(−L)
    for c, o in (("L", "R"), ("R", "L")):
        add(f"wide{c}", "mixer")
        link(f"eq{c}9:Out", f"wide{c}:In 1")
        link(f"inv{o}:Out", f"wide{c}:In 2")
    # Volumen igualado: ganancia = recorte(objetivo / raíz(media(L²+R²)/2))
    for c in CH:
        add(f"sq{c}", "mult")
        link(f"wide{c}:Out", f"sq{c}:In 1")
        link(f"wide{c}:Out", f"sq{c}:In 2")
    add("lvsum", "mixer", **{"Gain 1": 0.5, "Gain 2": 0.5})
    link("sqL:Out", "lvsum:In 1")
    link("sqR:Out", "lvsum:In 2")
    add("lvenv", "bq_lowpass", Freq=1.5, Q=0.5)
    link("lvsum:Out", "lvenv:In")
    add("lveps", "linear", Mult=1.0, Add=1e-6)   # evita la raíz de un número negativo
    link("lvenv:Out", "lveps:In")
    add("lvrms", "sqrt")
    link("lveps:Out", "lvrms:In")
    add("lvfloor", "linear", Mult=1.0, Add=1e-3)  # silencio: no dividir por cero
    link("lvrms:Out", "lvfloor:In")
    add("lvrecip", "recip")
    link("lvfloor:Out", "lvrecip:In")
    add("lvtarget", "linear", Add=0.0)
    link("lvrecip:Out", "lvtarget:In")
    add("lvclamp", "clamp")
    link("lvtarget:Out", "lvclamp:In")
    for c in CH:
        add(f"gain{c}", "mult")
        link(f"wide{c}:Out", f"gain{c}:In 1")
        link("lvclamp:Out", f"gain{c}:In 2")
        add(f"lim{c}", "clamp", Min=-1.0, Max=1.0)
        link(f"gain{c}:Out", f"lim{c}:In")
    return {"nodes": nodes, "links": links,
            "inputs": ["inL:In", "inR:In"], "outputs": ["limL:Out", "limR:Out"]}


# ----- archivo de configuración de PipeWire -----

def _spa(v, indent=0):
    """Escribe un valor en el formato de configuración de PipeWire (SPA-JSON)."""
    pad = "    " * indent
    if isinstance(v, dict):
        inner = "\n".join(f"{pad}    {json.dumps(k)} = {_spa(x, indent + 1)}" for k, x in v.items())
        return "{\n" + inner + f"\n{pad}}}"
    if isinstance(v, (list, tuple)):
        inner = "\n".join(f"{pad}    {_spa(x, indent + 1)}" for x in v)
        return "[\n" + inner + f"\n{pad}]"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return repr(round(v, 9))
    if isinstance(v, int):
        return str(v)
    return json.dumps(str(v))


def conf_text(s, description):
    args = {
        "node.description": description,
        "media.name": description,
        "filter.graph": graph(s),
        "audio.channels": 2,
        "audio.position": ["FL", "FR"],
        "capture.props": {
            "node.name": NODE_NAME,
            "media.class": "Audio/Sink",
        },
        "playback.props": {
            "node.name": NODE_NAME + "_out",
            "node.passive": True,
            "target.object": s["target"],
            "node.dont-reconnect": True,
            "stream.dont-remix": True,
        },
    }
    conf = {
        "context.properties": {"log.level": 0},
        "context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert",
                             "support.*": "support/libspa-support"},
        "context.modules": [
            {"name": "libpipewire-module-rt", "args": {}, "flags": ["ifexists", "nofail"]},
            {"name": "libpipewire-module-protocol-native"},
            {"name": "libpipewire-module-client-node"},
            {"name": "libpipewire-module-adapter"},
            {"name": "libpipewire-module-filter-chain", "args": args},
        ],
    }
    return "\n".join(f"{json.dumps(k)} = {_spa(v)}" for k, v in conf.items()) + "\n"


def conf_path():
    return config.config_dir() / "efectos-pipewire.conf"


def pid_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "ae5-control-efectos.pid")


# ----- proceso del filtro -----

def _host_pattern():
    """Para pgrep y pkill -x -f: la orden exacta del filtro, y nada más."""
    return "pipewire -c " + re.escape(str(conf_path()))


def running_pid():
    """PID del filtro si está en marcha, o None. En Flatpak el filtro corre en el
    sistema, y la ventana y el guardián, cada uno en su espacio aislado: el PID
    guardado no les sirve y se le pregunta al sistema."""
    if system.packaging() == "flatpak":
        if system.simulated():
            return None
        _code, out, _e = system.run(["pgrep", "-x", "-f", _host_pattern()], timeout=10)
        return int(out.split()[0]) if out.split() else None
    try:
        pid = int(open(pid_path()).read().strip())
        os.kill(pid, 0)
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            if b"efectos-pipewire.conf" not in f.read():
                return None
        return pid
    except (OSError, ValueError):
        return None


def stop():
    pid = running_pid()
    if pid:
        try:
            if system.packaging() == "flatpak":
                system.run(["pkill", "-x", "-f", _host_pattern()], timeout=10)
            else:
                os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        for _ in range(20):
            if running_pid() is None:
                break
            time.sleep(0.05)
    try:
        os.unlink(pid_path())
    except OSError:
        pass


def start(s, description):
    """(Re)arranca el filtro con los ajustes `s`. Devuelve (ok, error)."""
    stop()
    if system.simulated():
        return True, ""
    if not s.get("target"):
        return False, "no target"
    p = conf_path()
    config.write_text(p, conf_text(s, description))
    try:
        proc = subprocess.Popen(system.host_cmd(["pipewire", "-c", str(p)]), stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, start_new_session=True)
    except OSError as e:
        return False, str(e)
    time.sleep(0.6)
    if proc.poll() is not None:
        err = (proc.stderr.read() or b"").decode(errors="replace").strip().splitlines()
        return False, err[-1] if err else f"pipewire {proc.returncode}"
    with open(pid_path(), "w") as f:
        f.write(str(proc.pid))
    return True, ""


def node_id():
    """Id del nodo del filtro en PipeWire (la salida virtual), o None."""
    from . import pipewire
    for o in pipewire.dump()[0]:
        props = (o.get("info") or {}).get("props") or {}
        if o.get("type") == "PipeWire:Interface:Node" and props.get("node.name") == NODE_NAME:
            return o.get("id")
    return None


def _streams_in(nid):
    """Cuántos enlaces llegan ahora a la salida virtual (los reproductores que suenan por ella)."""
    from . import pipewire
    return sum(1 for o in pipewire.dump()[0] if o.get("type") == "PipeWire:Interface:Link"
               and (o.get("info") or {}).get("input-node-id") == nid)


def release(to_node_id):
    """Quita el filtro sin cortar a los reproductores: primero pone `to_node_id`
    como salida predeterminada, espera a que WirePlumber mueva allí los
    reproductores que sonaban por la salida virtual y solo entonces la quita.
    (Si se quitaba antes, VLC se detenía.)"""
    from . import pipewire
    pipewire.set_default_node("Audio/Sink", to_node_id)
    nid = None if system.simulated() else node_id()
    if nid is not None:
        for _i in range(30):        # hasta 3 s
            if _streams_in(nid) == 0:
                break
            time.sleep(0.1)
        time.sleep(0.2)
    stop()


def apply_live(s, nid=None):
    """Cambia los controles del filtro en marcha. Devuelve True si se pudo."""
    if system.simulated():
        return True
    nid = nid if nid is not None else node_id()
    if nid is None:
        return False
    parts = [f"{json.dumps(k)} {float(v):.6f}" for k, v in controls(s).items() if math.isfinite(v)]
    # pw-cli no admite más de unos 20 valores por orden (con más, envía el objeto vacío).
    ok = True
    for i in range(0, len(parts), 16):
        code, out, _e = system.run(["pw-cli", "set-param", str(nid), "Props",
                                    "{ params = [ " + " ".join(parts[i:i + 16]) + " ] }"])
        ok &= code == 0 and "size 8," not in out
    return ok


# ----- elegir la salida -----

def description():
    from .i18n import _
    return _("AE-5 Control · efectos")


def wait_node(timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        nid = node_id()
        if nid is not None:
            return nid
        time.sleep(0.2)
    return None


def _is_ae5(node, ae5_index):
    return ae5_index is not None and node.card == ae5_index


def route_to(node, ae5_index):
    """Pone `node` como salida de sonido. Si es otra tarjeta y los efectos por
    software están activados, el sonido pasa antes por el filtro.
    Devuelve (ok, texto de error)."""
    from . import pipewire
    s = settings()
    if not _is_ae5(node, ae5_index) and node.name == s["target"] and running_pid() and not system.simulated():
        nid = node_id()    # ya pasa por el filtro: no se reinicia (no se corta el sonido)
        if nid is not None:
            apply_live(s, nid)
            return pipewire.set_default(nid), ""
    if _is_ae5(node, ae5_index) or not s["enabled"]:
        if running_pid():
            release(node.id)
        s["active"] = False
        save_settings(s)
        return pipewire.set_default_node("Audio/Sink", node.id), ""
    if running_pid():
        release(node.id)    # cambio de una tarjeta a otra: igual, sin cortar
    s["target"] = node.name
    s["active"] = True    # el guardián lo vuelve a poner al iniciar sesión
    save_settings(s)
    ok, err = start(s, description())
    if not ok:
        s["active"] = False
        save_settings(s)
        pipewire.set_default_node("Audio/Sink", node.id)
        return False, err
    if system.simulated():
        pipewire.set_default_node("Audio/Sink", node.id)
        return True, ""
    nid = wait_node()
    if nid is None:
        stop()
        s["active"] = False
        save_settings(s)
        pipewire.set_default_node("Audio/Sink", node.id)
        return False, "no node"
    return pipewire.set_default(nid), ""


def current_output():
    """La tarjeta que suena ahora (la de destino si el filtro es la salida)."""
    from . import pipewire
    nodes, default = pipewire.nodes("Audio/Sink")
    return next((n for n in nodes if n.id == default), None)


def set_enabled(on, ae5_index):
    """Activa o desactiva los efectos por software sobre la salida actual."""
    s = settings()
    s["enabled"] = bool(on)
    save_settings(s)
    cur = current_output()
    if cur is None:
        return False, ""
    if running_pid() and cur.name == s["target"]:
        # El filtro ya está en medio: solo se cambian los valores, sin cortar el sonido.
        return apply_live(s), ""
    if not on:
        return True, ""
    return route_to(cur, ae5_index)


def connected(target):
    """True si el filtro está en PipeWire y su salida llega a la tarjeta `target`."""
    from . import pipewire
    names, links = {}, []
    objects = pipewire.dump()[0]
    if not objects:      # PipeWire no contesta: no se sabe, y no es motivo para reiniciar el filtro
        return True
    for o in objects:
        info = o.get("info") or {}
        if o.get("type") == "PipeWire:Interface:Node":
            names[(info.get("props") or {}).get("node.name")] = o.get("id")
        elif o.get("type") == "PipeWire:Interface:Link":
            links.append((info.get("output-node-id"), info.get("input-node-id")))
    return NODE_NAME in names and (names.get(NODE_NAME + "_out"), names.get(target, -1)) in links


_cut = 0     # comprobaciones seguidas con el filtro en marcha pero sin tarjeta


def ensure_running(ae5_index):
    """Para el guardián: si los efectos están activados y el filtro no corre,
    lo arranca hacia la tarjeta guardada. Devuelve True si lo ha arrancado."""
    global _cut
    from . import pipewire
    s = settings()
    if not (s["active"] and s["target"]) or system.simulated():
        return False
    running = running_pid()
    if running and connected(s["target"]):
        _cut = 0
        return False
    if running:
        # Tras desenchufar y enchufar la tarjeta el filtro no vuelve solo a ella
        # (node.dont-reconnect). Se espera a la segunda vez, por si está arrancando.
        _cut += 1
        if _cut < 2:
            return False
    nodes, _d = pipewire.nodes("Audio/Sink")
    node = next((n for n in nodes if n.name == s["target"]), None)
    if node is None or _is_ae5(node, ae5_index):
        return False
    if running:
        stop()
        _cut = 0
    ok, _e = route_to(node, ae5_index)
    return ok
