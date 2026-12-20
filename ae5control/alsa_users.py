# SPDX-License-Identifier: GPL-3.0-or-later
"""Programas que usan la AE-5 directamente por ALSA, saltándose PipeWire.

Si un programa abre la tarjeta por ALSA mientras PipeWire también la usa, los
dos se pelean por ella: uno de los dos no puede grabar o reproducir, y algunos
programas se cuelgan al cerrarse (visto con OBS Studio y su fuente ALSA,
20-12-2026). Aquí solo se lee: /proc y las colecciones de escenas de OBS.
"""

import json
import os
import re
from pathlib import Path

# Los que tienen que tener la tarjeta abierta; no son un problema.
SOUND_SERVERS = {"pipewire", "wireplumber", "pipewire-pulse", "pulseaudio", "jackd", "jackdbus"}

OBS_DIRS = (".config/obs-studio", ".var/app/com.obsproject.Studio/config/obs-studio")


def direct_users(card_index, proc_root="/proc"):
    """Procesos que tienen abierta una PCM de la tarjeta (pcmC<n>D<m>c/p) y no son
    el servidor de sonido. Devuelve [(pid, nombre, 'c' grabación | 'p' reproducción)].
    Solo ve los procesos del propio usuario; dentro de Flatpak, ninguno."""
    if card_index is None:
        return []
    pat = re.compile(rf"^/dev/snd/pcmC{int(card_index)}D\d+([cp])$")
    out = []
    root = Path(proc_root)
    try:
        pids = [p for p in root.iterdir() if p.name.isdigit()]
    except OSError:
        return []
    me = str(os.getpid())
    for p in pids:
        if p.name == me:
            continue
        try:
            comm = (p / "comm").read_text().strip()
        except OSError:
            continue
        if comm in SOUND_SERVERS:
            continue
        kinds = set()
        try:
            for fd in (p / "fd").iterdir():
                try:
                    m = pat.match(os.readlink(fd))
                except OSError:
                    continue
                if m:
                    kinds.add(m.group(1))
        except OSError:
            continue
        for k in sorted(kinds):
            out.append((int(p.name), comm, k))
    return out


def _targets_card(device, card_id, card_index):
    """¿El nombre de dispositivo ALSA de OBS apunta a esta tarjeta?"""
    if not device:
        return False
    d = device.replace(" ", "")
    if card_id and re.search(rf"CARD={re.escape(card_id)}(,|$)", d):
        return True
    return card_index is not None and re.search(rf"(^|:)(plug)?hw:{int(card_index)}(,|$)", d) is not None


def obs_alsa_sources(card_id, card_index, home=None):
    """Fuentes ALSA de OBS Studio que apuntan a la tarjeta.
    Devuelve [(colección de escenas, nombre de la fuente)]."""
    home = Path(home or os.path.expanduser("~"))
    out = []
    for d in OBS_DIRS:
        scenes = home / d / "basic" / "scenes"
        try:
            files = sorted(scenes.glob("*.json"))
        except OSError:
            continue
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            coll = data.get("name") or f.stem
            for s in data.get("sources") or []:
                if not isinstance(s, dict) or s.get("id") != "alsa_input_capture":
                    continue
                st = s.get("settings") or {}
                dev = st.get("device_id", "")
                if dev == "__custom__":
                    dev = st.get("custom_pcm", "")
                if _targets_card(dev, card_id, card_index):
                    out.append((coll, s.get("name", "?")))
    return out
