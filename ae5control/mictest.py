# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba del micrófono: graba unos segundos de la entrada de la AE-5 y los
reproduce por su salida, para oír cómo queda la voz con cada efecto.

Usa pw-record y pw-play (vienen con PipeWire). La grabación es un archivo
temporal que se borra al terminar.
"""

import os
import subprocess
import tempfile
import time

from . import infx, pipewire, system

SECONDS = 5


def available():
    """True si están pw-record y pw-play."""
    if system.simulated():
        return True
    code, _out, _err = system.run(["sh", "-c", "command -v pw-record && command -v pw-play"], timeout=5)
    return code == 0


def _tmpdir():
    """En Flatpak, pw-record corre fuera del sandbox: el archivo tiene que estar
    en una carpeta que vean los dos ($XDG_RUNTIME_DIR/app/<id>)."""
    if system.packaging() == "flatpak":
        d = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "app",
                         os.environ.get("FLATPAK_ID", "io.github.lordgault.AE5Control"))
        if os.path.isdir(d):
            return d
    return None


def run(card_index, on_phase, seconds=SECONDS):
    """Graba `seconds` segundos y los reproduce. Bloquea: llamar desde un hilo.
    `on_phase(fase)` recibe 'record', 'play' y al final 'done' o 'error:<texto>'."""
    if system.simulated():
        on_phase("record")
        time.sleep(0.2)
        on_phase("play")
        time.sleep(0.2)
        on_phase("done")
        return
    st = pipewire.state(card_index)
    if not st.ok or not st.source_name or not st.sink_name:
        on_phase("error:" + (st.error or "no source/sink"))
        return
    with infx.output_awake(card_index):    # solo hace algo con el ahorro de energía encendido
        _record_and_play(st, on_phase, seconds)


def _record_and_play(st, on_phase, seconds):
    fd, path = tempfile.mkstemp(prefix="ae5-mictest-", suffix=".wav", dir=_tmpdir())
    os.close(fd)
    try:
        on_phase("record")
        rec = system.host_cmd(["pw-record", *pipewire.INTERNAL_ARGS, "--target", st.source_name, "--rate", "48000",
                               "--channels", "2", path])
        try:
            p = subprocess.Popen(rec, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except OSError as e:
            on_phase("error:" + str(e))
            return
        time.sleep(seconds)
        p.terminate()
        try:
            _o, err = p.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            _o, err = p.communicate()
        if not os.path.exists(path) or os.path.getsize(path) <= 44:
            on_phase("error:" + (err.decode(errors="replace").strip() or "empty recording"))
            return
        on_phase("play")
        code, _out, err = system.run(["pw-play", *pipewire.INTERNAL_ARGS, "--target", st.sink_name, path], timeout=seconds + 10)
        on_phase("done" if code == 0 else "error:" + err.strip())
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
