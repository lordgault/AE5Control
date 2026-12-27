# SPDX-License-Identifier: GPL-3.0-or-later
"""Volúmenes de PipeWire que se mantienen al día solos.

También cambian desde fuera (la bandeja del sistema, las teclas, otros
programas): se releen cada segundo mientras se ve la página. Se leen en un hilo,
porque wpctl y pw-dump son programas aparte y frenarían la ventana."""

import threading
import time

from gi.repository import GLib, Gtk

from .. import pipewire
from ..i18n import _


class Volume:
    """Barra de 0 a 100 %, su valor y, si se piden iconos, un botón de silenciar."""
    HOLD = 1.5     # segundos sin releer tras tocarla

    def __init__(self, mute_icons=None, width=300, on_mute=None):
        self.node = None
        self.player = None       # programa al que pedirle el volumen (pipewire.PLAYERS)
        self.icons = mute_icons
        self.on_mute = on_mute
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_size_request(width, -1)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.value = Gtk.Label(css_classes=["value-label"], width_chars=6, xalign=1)
        self.mute = None
        if mute_icons:
            self.mute = Gtk.ToggleButton(icon_name=mute_icons[0], valign=Gtk.Align.CENTER, css_classes=["mute"],
                                         tooltip_text=_("Silenciar"))
            self.mute.connect("toggled", self._mute_changed)
        self._updating = False
        self._touched = 0.0      # cuándo la movió el usuario por última vez
        self._pending = None
        self._timer = 0
        self.scale.connect("value-changed", self._changed)

    def add_to(self, row):
        for w in (self.scale, self.value, self.mute):
            if w:
                row.add_suffix(w)

    def busy(self):
        return (time.monotonic() - self._touched < self.HOLD
                or bool(self.scale.get_state_flags() & Gtk.StateFlags.ACTIVE))

    def _changed(self, *_a):
        v = int(round(self.scale.get_value()))
        self.value.set_label(f"{v} %")
        if self._updating:
            return
        self._touched = time.monotonic()
        # wpctl es un programa aparte: como mucho uno cada 60 ms mientras se arrastra.
        self._pending = (self.node, v, self.player)
        if not self._timer:
            self._timer = GLib.timeout_add(60, self._flush)

    def _flush(self):
        self._timer = 0
        node, v, player = self._pending
        pipewire.set_volume(node, v / 100, player)
        return False

    def _mute_changed(self, *_a):
        on = self.mute.get_active()
        self.mute.set_icon_name(self.icons[1 if on else 0])
        self.mute.set_tooltip_text(_("Quitar el silencio") if on else _("Silenciar"))
        if self._updating:
            return
        self._touched = time.monotonic()
        pipewire.set_mute(self.node, on)
        if self.on_mute:
            self.on_mute()

    def show(self, node, volume, muted, started=None):
        """Enseña lo leído. Si se ha tocado después de empezar a leer (`started`), ya no vale."""
        if node == self.node and started is not None and (self._touched >= started or self.busy()):
            return
        self.node = node
        self._updating = True
        for w in (self.scale, self.mute):
            if w:
                w.set_sensitive(volume is not None)
        if volume is not None:
            self.scale.set_value(round(volume * 100))
            # Un programa puede pasar del 100 %: la barra se queda al final y el número lo dice.
            self.value.set_label(f"{round(volume * 100)} %")
        if self.mute:
            self.mute.set_active(bool(muted))
        self._updating = False


class Live:
    """Para mezclar con Page: live_read() corre en un hilo y live_show(datos,
    momento) enseña lo leído en la ventana."""

    def start_live(self):
        self._reading = False
        GLib.timeout_add_seconds(1, self._tick)

    def live_busy(self):
        return False

    def _tick(self):
        win = self.app.win
        if (self.widget.get_mapped() and not self.live_busy()
                and not (hasattr(win, "is_suspended") and win.is_suspended())):
            self.live_now()
        return True

    def live_now(self):
        if self._reading:
            return
        self._reading = True
        started = time.monotonic()

        def work():
            data = None
            try:
                data = self.live_read()
            finally:
                GLib.idle_add(done, data)

        def done(data):
            self._reading = False
            if data is not None:
                self.live_show(data, started)
            return False

        threading.Thread(target=work, daemon=True).start()
