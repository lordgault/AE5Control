# SPDX-License-Identifier: GPL-3.0-or-later
"""La tarjeta AE-5: abre sus controles y resume su estado."""

import contextlib
import time

from . import alsa, config, infx, system, pipewire
from .i18n import _

# Nombres de controles (los mismos que da `amixer -c N controls`).
OUTPUT_SELECT = "Output Select"
AUTO_DETECT = "HP/Speaker Auto Detect Playback Switch"
FRONT_SW = "Front Playback Switch"
HP_GAIN = "AE-5: Headphone Gain"
SOUND_FILTER = "AE-5: Sound Filter"
MIC_BOOST = "Mic Boost Capture Switch"
INPUT_SOURCE = "Input Source"
WHAT_U_HEAR = "What U Hear Capture Switch"
EQ_ON = "FX: Equalizer Playback Switch"
EQ_PRESET = "FX: Equalizer Preset Switch"
EQ_BANDS = tuple(f"EQ Band{i} Playback Volume" for i in range(10))
EQ_ZERO = 24     # valor del driver para 0 dB
# Curva en dB de cada preset (ca0132.c, ca0132_alt_eq_presets): el driver no la enseña.
EQ_PRESETS = {
    "Flat": (0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "Acoustic": (0, 1.1, 2, 0, 0, 0, 0, 2, 2, 2),
    "Classical": (0, 6, 6, 3.1, 0, 0, 0, 0, 3.1, 3.1),
    "Country": (-1.2, 0, 1.3, 1.3, 1.1, 0, 0, 2, 3.1, 4),
    "Dance": (-1.2, 2, 3.1, 4.2, -1.2, -1.2, 0, 0, 4, 4),
    "Jazz": (0, 0, 1.1, 4, 4, 4, 0, 1.1, 3.1, 3.1),
    "New Age": (0, 2, 2, 0, 0, 0, 1.1, 2, 2, 2),
    "Pop": (-1.6, 0, 2, 2, 0, -1.2, -1.2, 0, 3.1, 6),
    "Rock": (-1.2, -1.2, 1.1, 2, -1.2, -1.2, 0, 0, 4, 4),
    "Vocal": (-2, -1.2, -1.2, 0, 3.1, 4, 3.1, 0, 0, 1.1),
}
# Encender o apagar estos efectos corta el sonido unos 125 ms; cambiar su nivel, no,
# y a nivel 0 suenan igual que apagados (medido con auriculares, Registro, Entradas
# 134 y 135). Por eso se apagan dejándolos encendidos a nivel 0. X-Bass también corta
# (32 ms), pero a nivel 0 quita graves: ese se apaga de verdad.
SILENT_FX = {f"FX: {fx} Playback {what}": (fx, what) for fx in ("Surround", "Dialog Plus") for what in ("Switch", "Volume")}
PAUSE = 0.005    # s entre órdenes seguidas: sin ella, a veces el chip se atasca un segundo y corta el sonido

HP_JACK = "Headphone Jack"
JACKS = (HP_JACK, "Mic Jack", "Line Out Front Jack", "Line Out CLFE Jack")
AE5_CONTROLS = (HP_GAIN, SOUND_FILTER)
# Lo que el driver no repone en el chip al volver de una suspensión.
RESEND = AE5_CONTROLS + tuple(
    f"FX: {fx} Playback {what}" for fx in ("Surround", "Crystalizer", "Dialog Plus", "Smart Volume", "X-Bass")
    for what in ("Volume", "Switch")) + (
    "FX: Smart Volume Setting", "FX: X-Bass Crossover Playback Volume", EQ_ON, EQ_PRESET) + EQ_BANDS + (
    "FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch", "FX: Mic SVM Capture Switch",
    "SVM Level Capture Volume", "Wedge Angle Capture Volume", "VoiceFX Capture Switch")


def eq_curve(get):
    """La curva en dB. `get(control, valor si falta)` da el valor de un control."""
    preset = EQ_PRESETS.get(get(EQ_PRESET, "Flat"), EQ_PRESETS["Flat"])
    values = [get(name, EQ_ZERO) for name in EQ_BANDS]
    return [db if v == EQ_ZERO else v - EQ_ZERO for db, v in zip(preset, values)]


class Card:
    """Una tarjeta ALSA. Sin índice, busca la AE-5."""

    def __init__(self, index=None):
        if index is None:
            self.info = system.find_card()
        else:
            self.info = next((c for c in system.list_cards() if c["index"] == index), None)
        self.mixer = None
        self.error = ""
        self.burst = False       # True mientras se mandan muchos controles seguidos
        if not self.info:
            self.error = _("No se encuentra ninguna tarjeta Creative.") if index is None else _("No existe la tarjeta {n}.").format(n=index)
            return
        try:
            if system.simulated():
                self.mixer = alsa.FakeMixer(self.info["index"])
            else:
                self.mixer = alsa.Mixer(self.info["index"])
        except (alsa.AlsaError, OSError) as e:
            self.error = str(e)

    @property
    def index(self):
        return self.info["index"] if self.info else None

    @property
    def ok(self):
        return self.mixer is not None

    def has(self, name):
        return self.ok and self.mixer.has(name)

    def alive(self):
        """False si la tarjeta ya no responde (se ha quitado o el driver la ha
        vuelto a crear): hay que abrirla de nuevo."""
        if not self.ok:
            return False
        for name in (OUTPUT_SELECT, FRONT_SW):
            if self.has(name):
                try:
                    self.mixer.get(name)
                    return True
                except alsa.AlsaError:
                    return False
        return True

    def close(self):
        if self.mixer is not None:
            self.mixer.close()
            self.mixer = None

    def get(self, name, default=None):
        try:
            if name in SILENT_FX and self.has(name):
                on, level = self._silent(SILENT_FX[name][0])
                return on if SILENT_FX[name][1] == "Switch" else level
            return self.mixer.get(name) if self.has(name) else default
        except alsa.AlsaError:
            return default

    def _silent(self, fx):
        """(encendido, nivel) de un efecto de SILENT_FX tal como lo ve el usuario."""
        on, level = (self.mixer.get(f"FX: {fx} Playback {w}") for w in ("Switch", "Volume"))
        if on and level == 0:
            kept = config.load()["fx_off"].get(fx)
            if isinstance(kept, int):
                return False, kept
        return on, level

    def _set_silent(self, name, value, force):
        fx, what = SILENT_FX[name]
        switch, volume = f"FX: {fx} Playback Switch", f"FX: {fx} Playback Volume"
        on, level = self._silent(fx)
        on, level = (bool(value), level) if what == "Switch" else (on, value)
        cfg = config.load()
        kept = {k: v for k, v in cfg["fx_off"].items() if k != fx}
        if not on:
            kept[fx] = level
        if kept != cfg["fx_off"]:
            cfg["fx_off"] = kept
            config.save(cfg)
        self._write(volume, level if on else 0, force)
        if force or not self.mixer.get(switch):
            self._write(switch, True)

    def _write(self, name, value, force=False):
        """Escribe un control. Con `force`, el valor llega al chip aunque el
        driver crea que ya lo tiene: en los niveles (ca0132.c,
        ca0132_alt_effect_slider_put y los parecidos) no manda nada si recuerda el
        mismo. Las bandas no: van siempre detrás del preset, que ya las deja a
        0, y escribir una con un preset puesto le quitaría su curva."""
        if force and name not in EQ_BANDS:
            ci = self.mixer.info(name)
            if ci.type == alsa.TYPE_INTEGER and self.mixer.get(name) == value and ci.min < ci.max:
                self.mixer.set(name, value - 1 if value > ci.min else value + 1)
        self.mixer.set(name, value)
        if self.burst and not system.simulated():
            time.sleep(PAUSE)

    @contextlib.contextmanager
    def many(self):
        """Para mandar muchos controles seguidos: deja una pausa entre ellos."""
        old, self.burst = self.burst, True
        try:
            yield
        finally:
            self.burst = old

    def set(self, name, value, force=False):
        if not self.has(name):
            return False
        try:
            if name == INPUT_SOURCE and self.mixer.get(name) == value:
                # El driver reconfigura el micro aunque el valor no cambie, y
                # la voz baja de volumen (Registro, Entrada 86).
                return True
            if name == infx.NAME:
                return infx.set_safely(self, value)
            if name == EQ_PRESET:
                # Un preset cambia las bandas en el chip sin que el driver lo
                # apunte, y el driver no escribe una banda si recuerda el mismo
                # valor (ca0132.c, equalizer_ctl_put). Se dejan antes a 0 dB:
                # así, lo que se escriba después en una banda llega al chip.
                for band in EQ_BANDS:
                    if self.has(band) and self.mixer.get(band) != EQ_ZERO:
                        self._write(band, EQ_ZERO)
                return self._set_preset(value)
            if name in SILENT_FX:
                self._set_silent(name, value, force)
                return True
            self._write(name, value, force)
            if name == INPUT_SOURCE:
                self.refresh_mic_boost()
            return True
        except (alsa.AlsaError, ValueError):     # ValueError: una opción que la lista del driver no tiene
            return False

    def send(self, name, value):
        """Como set(), pero asegura que el valor llega al chip (ver _write)."""
        return self.set(name, value, force=True)

    def resend(self):
        """Vuelve a mandar al chip los ajustes de sonido que tiene apuntados el driver.

        Al volver de una suspensión el driver carga otra vez el DSP con los
        valores de fábrica y solo repone qué efectos están encendidos
        (ca0132.c, ca0132_init: «the controls will not be reloaded»). Los dos
        interruptores generales no se tocan: el de reproducción lo repone el
        driver y el del micro es delicado (infx.py). Devuelve lo que ha fallado."""
        failed = []
        with self.many():
            try:         # lo que tiene la tarjeta de verdad: en SILENT_FX no es lo que ve el usuario
                now = {n: self.mixer.get(n) for n in RESEND if self.has(n)}
            except alsa.AlsaError:
                return list(RESEND)
            if now.get("VoiceFX Capture Switch") == "Neutral":
                del now["VoiceFX Capture Switch"]
            # El preset deja las bandas a 0: van después, con los valores de antes.
            for n, v in now.items():
                try:
                    if n == EQ_PRESET:
                        if not self.set(n, v):
                            failed.append(n)
                    else:
                        self._write(n, v, True)
                except (alsa.AlsaError, ValueError):
                    failed.append(n)
        self.refresh_mic_boost()
        return failed

    PRESET_TRIES = 4

    def _set_preset(self, value):
        """Pone un preset del ecualizador y comprueba que ha entrado.

        Son once órdenes seguidas al chip. Si tiene la cola llena, el driver
        se para a medias, no apunta el preset y aun así responde que todo ha
        ido bien (ca0132.c, ca0132_alt_eq_preset_put y dspio_write): solo se
        sabe leyéndolo después (Registro, Entrada 110)."""
        for i in range(self.PRESET_TRIES):
            if i:
                time.sleep(0.05 * i)
            self.mixer.set(EQ_PRESET, value)
            if self.mixer.get(EQ_PRESET) == value:
                return True
        return False

    def refresh_mic_boost(self):
        """Vuelve a mandar al chip la ganancia del micrófono.

        El driver no escribe en el chip si recuerda el mismo valor (ca0132.c,
        ca0132_alt_mic_boost_set), así que se pone otro un momento y se repone
        el que había. Es lo que el usuario hacía a mano, 30 -> 20 -> 30 dB
        (Registro, Entrada 86). Se pasa siempre por una ganancia menor, salvo
        desde la más baja."""
        try:
            if not self.has(MIC_BOOST):
                return False
            items = self.mixer.info(MIC_BOOST).items
            cur = self.mixer.get(MIC_BOOST)
            if cur not in items or len(items) < 2:
                return False
            i = items.index(cur)
            try:
                self.mixer.set(MIC_BOOST, items[i - 1 if i else 1])
            finally:
                self.mixer.set(MIC_BOOST, cur)
            return True
        except alsa.AlsaError:
            return False

    def info_of(self, name):
        return self.mixer.info(name) if self.has(name) else None

    def eq_curve(self):
        """Los dB que suenan en cada banda. Con un preset, el driver deja las
        bandas a 0 aunque suene la curva del preset."""
        return eq_curve(self.get)

    def set_eq_band(self, i, db):
        """Cambia una banda. Si había un preset, la curva pasa a ser del
        usuario: se quita el preset y las demás bandas se quedan con sus
        valores, redondeados a 1 dB (el paso del driver)."""
        if self.get(EQ_PRESET, "Flat") == "Flat":
            return self.set(EQ_BANDS[i], EQ_ZERO + db)
        curve = [round(v) for v in self.eq_curve()]
        curve[i] = db
        ok = self.set(EQ_PRESET, "Flat")
        for name, v in zip(EQ_BANDS, curve):
            if v:
                ok = self.set(name, EQ_ZERO + v) and ok
        return ok

    def jacks(self):
        """Tomas en las que la tarjeta detecta si hay algo: [(control, enchufado)].
        Las demás (traseros, línea y óptica) no lo detectan."""
        return [(n, bool(self.get(n, False))) for n in JACKS if self.has(n)]

    def mixer_controls(self):
        """Controles que se pueden cambiar (interfaz MIXER y escribibles), en orden."""
        if not self.ok:
            return []
        out = []
        for n in self.mixer.names():
            try:
                ci = self.mixer.info(n)
            except alsa.AlsaError:
                continue
            if ci.iface == alsa.IFACE_MIXER and ci.writable and ci.type in (
                    alsa.TYPE_BOOLEAN, alsa.TYPE_INTEGER, alsa.TYPE_ENUMERATED):
                out.append(ci)
        return out

    def is_ae5_model(self):
        """True si el driver la trata como AE-5 (existen sus controles propios)."""
        return all(self.has(n) for n in AE5_CONTROLS)


def expected_output(card, cfg):
    """Valor de «Output Select» que debería tener la tarjeta según la
    configuración, o None si no se puede saber.

    Con «Cambiar solo al enchufar» encendido, el driver elige la salida según
    lo que esté enchufado; por eso solo se da por mala si contradice a la vez
    la configuración y la toma de auriculares (p. ej. «Altavoces» con los
    auriculares enchufados y la configuración en «Auriculares»), que es lo que
    pasa al reiniciar WirePlumber (Registro, Entrada 63)."""
    if not card.has(OUTPUT_SELECT):
        return None
    mode = cfg.get("output_mode") or "Headphone"
    if cfg.get("auto_detect", True) and card.has(HP_JACK):
        jack = bool(card.get(HP_JACK, False))
        if jack != (mode == "Headphone"):
            return None
    return mode


def outputs_ok(card, cfg):
    """True si «Output Select» y la detección de auriculares están como dice la configuración."""
    if cfg.get("auto_detect", True) and card.has(AUTO_DETECT) and not card.get(AUTO_DETECT, False):
        return False
    want = expected_output(card, cfg)
    return want is None or card.get(OUTPUT_SELECT) == want


class Status:
    """Fotografía del estado para Inicio y Diagnóstico."""

    def __init__(self, card):
        self.card = card
        self.kernel = system.kernel()
        self.subsystem = system.pci_subsystem()
        self.model_forced = system.model_forced()
        self.forced_for_all = system.model_forced_for_all()
        self.firmware = system.firmware_loaded()
        self.ae5_model = card.ok and card.is_ae5_model()
        self.front_on = bool(card.get(FRONT_SW, False))
        self.output_select = card.get(OUTPUT_SELECT, "")
        self.auto_detect = bool(card.get(AUTO_DETECT, False))
        self.pw = pipewire.state(card.index) if card.ok else pipewire.PwState()
        # Al silenciar la salida, PipeWire apaga «Front»: no es una avería (Registro, Entrada 102).
        self.muted = self.pw.sink_muted
        self.outputs_ok = outputs_ok(card, config.load()) if card.ok else False
        self.ubuntu_restore = system.ubuntu_restores_alsa()
        self.power_save = system.power_save()
        self.power_fixed = system.power_save_fixed()

    def problems(self):
        """Lista de (gravedad, texto). gravedad: 'error' o 'aviso'."""
        out = []
        if not self.card.ok:
            out.append(("error", self.card.error or _("No se puede abrir la tarjeta.")))
            return out
        if not self.ae5_model:
            sub = _(" (subsistema {s})").format(s=self.subsystem) if self.subsystem else ""
            out.append(("error", _("El driver no trata la tarjeta como AE-5{sub}: faltan la ganancia de auriculares "
                                   "y el filtro. Fuerza el modelo AE-5 en el asistente y reinicia.").format(sub=sub)))
        if not self.firmware:
            out.append(("aviso", _("No se encuentra el firmware ctefx (paquete linux-firmware).")))
        if self.muted:
            out.append(("aviso", _("La salida está silenciada en el volumen (Mezclador, teclado o ajustes de Ubuntu).")))
        elif not self.front_on:
            out.append(("error", _("La salida principal («Front» en el driver, que es la toma trasera) está silenciada: la tarjeta no suena.")))
        if not self.outputs_ok and not (self.pw.ok and self.pw.digital):
            out.append(("aviso", _("La salida activa o la detección de auriculares no están como las elegiste en Salidas "
                                   "(suele pasar al reiniciar el sonido). El guardián las repone en unos segundos; "
                                   "si no está en marcha, elígelas en Salidas.")))
        if self.ubuntu_restore:
            out.append(("aviso", _("Ubuntu repone al arrancar los ajustes guardados de las tarjetas y puede pisar los de "
                                   "la AE-5; con el ahorro de energía encendido, la tarjeta puede silbar hasta reiniciar. "
                                   "Abre el asistente y aplica «Que Ubuntu no reponga los ajustes al arrancar».")))
        if self.power_save:
            out.append(("aviso", _("El ahorro de energía del audio está encendido: la AE-5 puede sonar metálica. "
                                   "Abre el asistente y aplica «Apagar el ahorro de energía del audio».")))
        if self.pw.ok and self.pw.digital:
            out.append(("aviso", _("La salida óptica está activa (Salidas → Salida óptica): las tomas analógicas, "
                                   "como la de auriculares, no suenan.")))
        if self.pw.ok and self.pw.headphones_route and not self.pw.digital:
            out.append(("error", _("En Configuración → Sonido está elegida una salida «Auriculares / …», que silencia la salida principal («Front»). "
                                   "El guardián la corrige en unos segundos; si no, elige «Línea de salida / Altavoz» en Primer arranque.")))
        if self.pw.ok and not self.pw.default_sink:
            out.append(("aviso", _("La AE-5 no es la salida de sonido predeterminada.")))
        if not self.pw.ok:
            out.append(("aviso", _("No se puede consultar PipeWire: {e}").format(e=self.pw.error or _("sin datos"))))
        if not self.model_forced:
            out.append(("aviso", _("El modelo AE-5 no está forzado: en algunos arranques la tarjeta se identifica como Sound Blaster Z.")))
        return out

    def report(self):
        c = self.card
        lines = [
            _("AE-5 Control · informe"),
            f"Kernel: {self.kernel}",
            _("Empaquetado: {p}").format(p=system.packaging()),
            _("Tarjeta: {c}").format(c=f"Sound BlasterX {system.card_model()} · {c.info}"),
            _("Subsistema PCI: {s}").format(s=self.subsystem or "?"),
            _("Modelo AE-5 activo: {a} · forzado: {f}").format(a=self.ae5_model, f=self.model_forced),
            _("Firmware: {f}").format(f=self.firmware or _("no encontrado")),
            f"Front: {self.front_on} · Output Select: {self.output_select} · Auto Detect: {self.auto_detect} · OK: {self.outputs_ok}",
            _("Ubuntu repone los ajustes de ALSA al arrancar: {r}").format(r=self.ubuntu_restore),
            _("Ahorro de energía del audio: {s} s · apagado en cada arranque: {f}").format(
                s="?" if self.power_save is None else self.power_save, f=self.power_fixed),
            _("PipeWire: dispositivo {d} · salida {s} · perfil {p} · rutas {r} · predeterminada {x}").format(
                d=self.pw.device_id, s=self.pw.sink_name, p=self.pw.profile, r=self.pw.routes, x=self.pw.default_sink),
            _("Problemas:"),
        ]
        lines += [f"  [{g}] {t}" for g, t in self.problems()] or ["  " + _("ninguno")]
        return "\n".join(lines)
