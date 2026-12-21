# SPDX-License-Identifier: GPL-3.0-or-later
"""«Enable InFX» (CrystalVoice, los efectos del micrófono) sin estropear la tarjeta.

Probado en el equipo del usuario el 21-12-2026 (Registro, Entrada 65): si este
control se cambia mientras la salida de la AE-5 está parada, el procesador de
la tarjeta se queda mal y toda la salida silba (o se queda muda) hasta reiniciar.
Con sonido saliendo se puede cambiar sin problema. Al cambiarlo, el driver
detiene dos flujos internos del procesador, cambia la velocidad del micro
(96 kHz ↔ 16 kHz) y los vuelve a arrancar (ca0132.c, ca0132_alt_set_vipsource).

Por eso, si la salida está parada, el programa reproduce silencio en la AE-5
mientras lo cambia. Si no consigue poner la salida en marcha, no lo cambia.
"""

import glob
import os
import subprocess
import time

from . import system

NAME = "Enable InFX Capture Switch"
WAIT_RUNNING = 3.0     # segundos como máximo para que la salida arranque
SETTLE = 0.3           # margen antes y después del cambio


def playback_running(card_index):
    """True si alguna reproducción de la tarjeta está en marcha (no parada ni suspendida)."""
    if system.simulated():
        return os.environ.get("AE5_SIMULAR_SALIDA", "1") == "1"
    for f in glob.glob(f"/proc/asound/card{card_index}/pcm*p/sub*/status"):
        try:
            with open(f) as fh:
                if "state: RUNNING" in fh.read():
                    return True
        except OSError:
            continue
    return False


def _sink_name(card_index):
    from . import pipewire
    st = pipewire.state(card_index)
    return st.sink_name if st.ok else ""


def _start_silence(card_index):
    """Reproduce silencio en la AE-5 con pw-cat (lee ceros de /dev/zero hasta
    que se le para). Devuelve el proceso o None."""
    sink = _sink_name(card_index)
    if not sink:
        return None
    args = system.host_cmd(["pw-cat", "--playback", "--target", sink, "--rate", "48000",
                            "--channels", "2", "--format", "s16", "--raw", "-"])
    try:
        with open("/dev/zero", "rb") as zero:
            return subprocess.Popen(args, stdin=zero, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
    except OSError:
        return None


def _stop(p):
    try:
        p.terminate()
        p.wait(timeout=2)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=2)
    except OSError:
        pass


def set_safely(card, value, write):
    """Cambia «Enable InFX» con la salida en marcha. `write(value)` hace la
    escritura en el control. Devuelve True si se cambió (o ya tenía ese valor)."""
    if bool(card.get(NAME, False)) == bool(value):
        return True
    if system.simulated() or playback_running(card.index):
        write(value)
        return True
    p = _start_silence(card.index)
    if p is None:
        return False
    try:
        t0 = time.monotonic()
        while not playback_running(card.index):
            if p.poll() is not None or time.monotonic() - t0 > WAIT_RUNNING:
                return False
            time.sleep(0.05)
        time.sleep(SETTLE)
        write(value)
        time.sleep(SETTLE)
        return True
    finally:
        _stop(p)
