# SPDX-License-Identifier: GPL-3.0-or-later
"""«Enable InFX» (el interruptor general de los efectos del micrófono) con el
ahorro de energía del audio encendido.

La causa del sonido metálico y del silbido es el ahorro de energía del driver
(Registro, Entrada 90) y el arreglo está en el asistente (fixes.NoPowerSave).
Con el ahorro apagado, este módulo escribe el control sin más.

Si el ahorro sigue encendido, cambiar «Enable InFX» con la salida parada puede
dejar toda la tarjeta silbando o muda hasta reiniciar (Entrada 65). Solo para
ese caso se reproduce silencio mientras se cambia, y si la salida no arranca,
no se cambia. Las demás precauciones de las versiones 0.8.10 a 0.8.20 (abrir
el micro y reiniciar el interruptor tras cada cambio) se quitaron en la 0.8.25:
no eran fiables (Entrada 70) y sobran con el ahorro apagado (Entrada 89).
"""

import contextlib
import glob
import subprocess
import time

from . import pipewire, system

NAME = "Enable InFX Capture Switch"
WAIT_RUNNING = 3.0     # segundos como máximo para que la salida arranque
SETTLE = 0.3           # margen antes y después del cambio


def card_sleeps():
    """True si el driver puede dormir la tarjeta (ahorro de energía encendido
    o sin poder leerlo)."""
    return system.power_save() != 0


def playback_running(card_index):
    """True si alguna reproducción de la tarjeta está en marcha (no parada ni suspendida)."""
    for f in glob.glob(f"/proc/asound/card{card_index}/pcm*p/sub*/status"):
        try:
            with open(f) as fh:
                if "state: RUNNING" in fh.read():
                    return True
        except OSError:
            continue
    return False


def _start_silence(card_index):
    """Reproduce silencio en la AE-5 con pw-cat (lee ceros de /dev/zero hasta
    que se le para). Devuelve el proceso o None."""
    st = pipewire.state(card_index)
    if not st.ok or not st.sink_name:
        return None
    args = system.host_cmd(["pw-cat", *pipewire.INTERNAL_ARGS, "--playback", "--target", st.sink_name, "--rate", "48000",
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


@contextlib.contextmanager
def output_awake(card_index):
    """Mantiene la salida en marcha, con silencio si no suena nada. Da False si
    no se consigue. Si la tarjeta no se duerme, no hace nada."""
    if system.simulated() or not card_sleeps() or playback_running(card_index):
        yield True
        return
    p = _start_silence(card_index)
    if p is None:
        yield False
        return
    try:
        t0 = time.monotonic()
        while not playback_running(card_index):
            if p.poll() is not None or time.monotonic() - t0 > WAIT_RUNNING:
                yield False
                return
            time.sleep(0.05)
        time.sleep(SETTLE)
        yield True
        time.sleep(SETTLE)
    finally:
        _stop(p)


def set_safely(card, value):
    """Cambia «Enable InFX». Devuelve True si se cambió (o ya tenía ese valor)."""
    if bool(card.mixer.get(NAME)) == bool(value):
        return True
    with output_awake(card.index) as awake:
        if awake:
            card.mixer.set(NAME, value)
        return awake
