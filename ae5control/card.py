# SPDX-License-Identifier: GPL-3.0-or-later
"""La tarjeta AE-5: abre sus controles y resume su estado."""

from . import alsa, infx, system, pipewire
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
HP_JACK = "Headphone Jack"
AE5_CONTROLS = (HP_GAIN, SOUND_FILTER)


class Card:
    """Una tarjeta ALSA. Sin índice, busca la AE-5."""

    def __init__(self, index=None):
        if index is None:
            self.info = system.find_card()
        else:
            self.info = next((c for c in system.list_cards() if c["index"] == index), None)
        self.mixer = None
        self.error = ""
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

    def get(self, name, default=None):
        try:
            return self.mixer.get(name) if self.has(name) else default
        except alsa.AlsaError:
            return default

    def set(self, name, value):
        if not self.has(name):
            return False
        try:
            if name == INPUT_SOURCE and self.mixer.get(name) == value:
                # El driver reconfigura el micro aunque el valor no cambie, y
                # la voz baja de volumen (Registro, Entrada 86).
                return True
            if infx.needs_care(self, name):
                # Con la salida parada estropea la tarjeta (Registro, Entrada 65);
                # con el micro parado, la voz queda metálica (Entrada 69).
                return infx.set_safely(self, value, lambda v: self.mixer.set(name, v), name)
            self.mixer.set(name, value)
            if name == INPUT_SOURCE:
                self.refresh_mic_boost()
            self._schedule_infx_reset()
            return True
        except alsa.AlsaError:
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

    # Con «Enable InFX» encendido, cualquier cambio en el procesador de la
    # tarjeta (efectos de salida, ecualizador, perfiles…) deja la voz metálica;
    # reiniciar el interruptor lo arregla (probado el 21-12-2026, Entrada 69).
    # Se hace una vez, poco después del último cambio, para no frenar los
    # deslizadores.
    INFX_RESET_DELAY_MS = 600
    _reset_source = None

    def _schedule_infx_reset(self):
        if system.simulated() or not self.has(infx.NAME) or not bool(self.get(infx.NAME, False)) \
                or not infx.card_sleeps():
            return
        try:
            from gi.repository import GLib
        except ImportError:
            return
        if self._reset_source:
            GLib.source_remove(self._reset_source)
        self._reset_source = GLib.timeout_add(self.INFX_RESET_DELAY_MS, self._infx_reset_now)

    def _infx_reset_now(self):
        self._reset_source = None
        try:
            infx.reset(self)
        except alsa.AlsaError:
            pass
        return False

    def cancel_infx_reset(self):
        if self._reset_source:
            from gi.repository import GLib
            GLib.source_remove(self._reset_source)
            self._reset_source = None

    def info_of(self, name):
        return self.mixer.info(name) if self.has(name) else None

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
        self.firmware = system.firmware_loaded()
        self.ae5_model = card.ok and card.is_ae5_model()
        self.front_on = bool(card.get(FRONT_SW, False))
        self.output_select = card.get(OUTPUT_SELECT, "")
        self.auto_detect = bool(card.get(AUTO_DETECT, False))
        self.pw = pipewire.state(card.index) if card.ok else pipewire.PwState()
        from . import config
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
        if not self.front_on:
            out.append(("error", _("La salida principal («Front» en el driver, que es la toma trasera) está silenciada: la tarjeta no suena.")))
        if not self.outputs_ok and not (self.pw.ok and self.pw.digital):
            out.append(("aviso", _("La salida activa o la detección de auriculares no están como las elegiste en Salidas "
                                   "(suele pasar al reiniciar el sonido). El guardián las repone en unos segundos; "
                                   "si no está en marcha, elígelas en Salidas.")))
        if self.ubuntu_restore:
            out.append(("aviso", _("Ubuntu repone al arrancar los ajustes guardados de las tarjetas. Si al hacerlo cambia "
                                   "los efectos del micrófono de la AE-5, la tarjeta silba hasta reiniciar. "
                                   "Abre el asistente y aplica «Que Ubuntu no reponga los ajustes al arrancar».")))
        if self.power_save:
            out.append(("aviso", _("El ahorro de energía del audio está encendido: la AE-5 puede sonar metálica. "
                                   "Abre el asistente y aplica «Apagar el ahorro de energía del audio».")))
        if self.pw.ok and self.pw.digital:
            out.append(("aviso", _("La salida óptica está activa (Salidas → Salida óptica): las tomas analógicas, "
                                   "como la de auriculares, no suenan.")))
        if self.pw.ok and self.pw.headphones_route and not self.pw.digital:
            out.append(("error", _("En Configuración → Sonido está elegida una salida «Auriculares / …», que silencia la salida principal («Front»). "
                                   "Elige «Línea de salida / Altavoz – CA0132».")))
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
            _("Tarjeta: {c}").format(c=c.info),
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
