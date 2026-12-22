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

Probado también el 21-12-2026 (Registro, Entrada 69): si se cambia con el
micro parado, el micro queda con la voz metálica (con o sin efectos de voz)
hasta que se vuelve a cambiar con sonido. Con el micro abierto sale bien. Por
eso también se abre el micro (sin guardar nada) mientras se cambia.

Todo eso solo hace falta si el ahorro de energía del driver puede dormir la
tarjeta. Con el ahorro apagado, el usuario hizo los mismos cambios sin que
sonara nada y con AE-5 Control cerrado, y la voz y la salida quedaron bien
(22-12-2026, Registro, Entrada 89). En ese caso se escribe sin más y no se
reinicia nada.
"""

import glob
import os
import subprocess
import time

from . import system

NAME = "Enable InFX Capture Switch"
# Efectos de voz: con «Enable InFX» encendido, cambiarlos deja a veces la voz
# metálica, aunque el micro esté abierto (probado el 21-12-2026, Registro,
# Entrada 69). Se cambian con todo en marcha y luego se reinicia «Enable InFX».
VOICE_FX = ("FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch",
            "FX: Mic SVM Capture Switch", "VoiceFX Capture Switch")


_sleeps_cache = (0.0, True)


def card_sleeps():
    """True si el driver puede dormir la tarjeta (ahorro de energía encendido
    o sin poder leerlo). Se guarda 5 s: se consulta en cada paso de un
    deslizador y en Flatpak leerlo lanza una orden."""
    global _sleeps_cache
    now = time.monotonic()
    if not _sleeps_cache[0] or now - _sleeps_cache[0] > 5:
        _sleeps_cache = (now, system.power_save() != 0)
    return _sleeps_cache[1]


def needs_care(card, name):
    """¿Hay que cambiar este control con la salida y el micro en marcha?"""
    return (name == NAME or (name in VOICE_FX and bool(card.get(NAME, False)))) and card_sleeps()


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


def capture_running(card_index):
    """True si alguna grabación de la tarjeta está en marcha."""
    if system.simulated():
        return os.environ.get("AE5_SIMULAR_MICRO", "1") == "1"
    for f in glob.glob(f"/proc/asound/card{card_index}/pcm*c/sub*/status"):
        try:
            with open(f) as fh:
                if "state: RUNNING" in fh.read():
                    return True
        except OSError:
            continue
    return False


def _start_capture(card_index):
    """Abre el micro de la AE-5 con pw-cat y tira lo que llega. Devuelve el
    proceso o None."""
    from . import pipewire
    st = pipewire.state(card_index)
    if not st.ok or not st.source_name:
        return None
    args = system.host_cmd(["pw-cat", "--record", "--target", st.source_name, "--rate", "48000",
                            "--channels", "2", "--format", "s16", "--raw", "-"])
    try:
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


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


def _wait(running, card_index, p):
    """Espera a que `running(card_index)` sea True. False si el proceso acaba
    o pasa WAIT_RUNNING."""
    t0 = time.monotonic()
    while not running(card_index):
        if p.poll() is not None or time.monotonic() - t0 > WAIT_RUNNING:
            return False
        time.sleep(0.05)
    return True


def reset(card):
    """Si «Enable InFX» está encendido, lo apaga y lo vuelve a encender con la
    salida y el micro en marcha. Se hace al arrancar el guardián, tras cargar
    un perfil y poco después de cambiar cualquier control de la tarjeta: en
    todos esos casos el usuario oyó la voz metálica (21-12-2026, Registro,
    Entrada 69), y apagarlo y encenderlo lo arregla. Si la tarjeta no se
    duerme no hace falta y no se toca."""
    if hasattr(card, "cancel_infx_reset"):
        card.cancel_infx_reset()
    if not bool(card.get(NAME, False)) or not card_sleeps():
        return True
    return set_safely(card, True, lambda v: None, name="reset", force=True)


def set_safely(card, value, write, name=NAME, force=False):
    """Cambia «Enable InFX» (o un efecto de voz) con la salida y el micro en
    marcha. `write(value)` hace la escritura en el control. Devuelve True si se
    cambió (o ya tenía ese valor)."""
    cur = card.get(name)
    if not force and (cur == value or (isinstance(value, bool) and cur is not None and bool(cur) == value)):
        return True
    if system.simulated():
        write(value)
        return True
    procs = []
    try:
        for running, start in ((playback_running, _start_silence), (capture_running, _start_capture)):
            if running(card.index):
                continue
            p = start(card.index)
            if p is None:
                return False
            procs.append(p)
            if not _wait(running, card.index, p):
                return False
        if procs:
            time.sleep(SETTLE)
        write(value)
        if name != NAME:
            # Con solo el micro abierto no basta: el efecto puede dejar la voz
            # metálica. Apagar y encender «Enable InFX» con todo en marcha lo
            # arregla (probado por el usuario el 21-12-2026, Entrada 69).
            time.sleep(SETTLE)
            card.mixer.set(NAME, False)
            time.sleep(SETTLE)
            card.mixer.set(NAME, True)
        if procs:
            time.sleep(SETTLE)
        return True
    finally:
        for p in procs:
            _stop(p)
