# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba del micrófono: graba unos segundos de la entrada de la AE-5 y los
reproduce por su salida, para oír cómo queda la voz con cada efecto.

Usa pw-record y pw-play (vienen con PipeWire). La grabación es un archivo
temporal que se borra al terminar. Mientras se reproduce, la salida de la
tarjeta está en marcha, así que cambiar los efectos de voz no la estropea
(ver infx.py).
"""

import os
import subprocess
import tempfile
import time

from . import pipewire, system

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
    # La salida en marcha durante toda la prueba, como en infx.py: si arranca
    # de golpe con los efectos activos, el procesador puede pitar un momento
    # (Registro, Entrada 62).
    from . import infx
    silence = None if infx.playback_running(card_index) else infx._start_silence(card_index)
    if silence is not None:
        t0 = time.monotonic()
        while not infx.playback_running(card_index) and time.monotonic() - t0 < infx.WAIT_RUNNING:
            time.sleep(0.05)
        time.sleep(infx.SETTLE)
    fd, path = tempfile.mkstemp(prefix="ae5-mictest-", suffix=".wav", dir=_tmpdir())
    os.close(fd)
    try:
        on_phase("record")
        rec = system.host_cmd(["pw-record", "--target", st.source_name, "--rate", "48000",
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
        code, _out, err = system.run(["pw-play", "--target", st.sink_name, path], timeout=seconds + 10)
        on_phase("done" if code == 0 else "error:" + err.strip())
    finally:
        if silence is not None:
            infx._stop(silence)
        try:
            os.unlink(path)
        except OSError:
            pass
