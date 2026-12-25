# SPDX-License-Identifier: GPL-3.0-or-later
"""Filas de libadwaita unidas a un control ALSA de la tarjeta."""

from gi.repository import Adw, Gtk, GLib, Pango

from .. import alsa
from ..i18n import _

MISSING = _("No disponible en esta tarjeta")


def combo_row(**props):
    """Adw.ComboRow que enseña enteros los textos largos.

    libadwaita corta a unos 20 caracteres tanto el valor elegido como los de la
    lista («Solo el icono en la ba…»; adw-combo-row.c, versión 1.9), y para
    evitarlo hay que darle las dos fábricas de etiquetas."""
    row = Adw.ComboRow(**props)

    def label_setup(_f, item):
        item.set_child(Gtk.Label(xalign=1, ellipsize=Pango.EllipsizeMode.END, max_width_chars=40))

    def label_bind(_f, item):
        item.get_child().set_label(item.get_item().get_string())

    def list_setup(_f, item):
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Label(xalign=0, hexpand=True))
        box.append(Gtk.Image(icon_name="object-select-symbolic"))
        item.set_child(box)

    def mark(item):
        # opacidad y no «visible», para que el ancho no cambie al elegir
        item.get_child().get_last_child().set_opacity(1 if item.get_position() == row.get_selected() else 0)

    handlers = {}

    def list_bind(_f, item):
        item.get_child().get_first_child().set_label(item.get_item().get_string())
        mark(item)
        handlers[item] = row.connect("notify::selected", lambda *_a: mark(item))

    def list_unbind(_f, item):
        row.disconnect(handlers.pop(item))

    shown = Gtk.SignalListItemFactory()
    shown.connect("setup", label_setup)
    shown.connect("bind", label_bind)
    options = Gtk.SignalListItemFactory()
    options.connect("setup", list_setup)
    options.connect("bind", list_bind)
    options.connect("unbind", list_unbind)
    row.set_factory(shown)
    row.set_list_factory(options)
    return row


class Bound:
    """Base: guarda el control y evita bucles al refrescar."""

    def __init__(self, card, name):
        self.card = card
        self.name = name
        self._updating = False
        self.available = card.has(name)

    def refresh(self):
        pass


class SwitchRow(Bound):
    def __init__(self, card, name, title, subtitle="", on_change=None):
        super().__init__(card, name)
        self.on_change = on_change
        self.row = plain_row(title, subtitle if self.available else MISSING, Adw.SwitchRow)
        self.row.set_sensitive(self.available)
        self.row.connect("notify::active", self._changed)
        self.refresh()

    def _changed(self, *_a):
        if self._updating:
            return
        if not self.card.set(self.name, self.row.get_active()):
            GLib.idle_add(lambda: (self.refresh(), False)[1])
            return
        if self.on_change:
            self.on_change(self.row.get_active())

    def refresh(self):
        if not self.available:
            return
        self._updating = True
        self.row.set_active(bool(self.card.get(self.name, False)))
        self._updating = False


class ComboRow(Bound):
    """Control enumerado. `labels` traduce las opciones del driver."""

    def __init__(self, card, name, title, subtitle="", labels=None, on_change=None):
        super().__init__(card, name)
        self.labels = labels or {}
        self.on_change = on_change
        self.items = []
        if self.available:
            ci = card.info_of(name)
            if ci.type == alsa.TYPE_ENUMERATED:
                self.items = list(ci.items)
            else:
                self.available = False
        model = Gtk.StringList.new([self.labels.get(i, i) for i in self.items])
        self.row = plain_row(title, subtitle if self.available else MISSING, combo_row, model=model)
        self.row.set_sensitive(self.available)
        self.row.connect("notify::selected", self._changed)
        self.refresh()

    def _changed(self, *_a):
        if self._updating or not self.items:
            return
        k = self.row.get_selected()
        if 0 <= k < len(self.items):
            if not self.card.set(self.name, self.items[k]):
                GLib.idle_add(lambda: (self.refresh(), False)[1])
                return
            if self.on_change:
                self.on_change(self.items[k])

    def refresh(self):
        if not self.available:
            return
        v = self.card.get(self.name)
        if v in self.items:
            self._updating = True
            self.row.set_selected(self.items.index(v))
            self._updating = False


class ScaleRow(Bound):
    """Control entero con deslizador. `fmt` da el texto del valor."""

    def __init__(self, card, name, title, subtitle="", fmt=None, width=260):
        super().__init__(card, name)
        self.fmt = fmt or (lambda v, ci: str(v))
        self.row = plain_row(title, subtitle if self.available else MISSING)
        self.ci = card.info_of(name) if self.available else None
        if self.ci is None or self.ci.type != alsa.TYPE_INTEGER:
            self.available = False
            self.row.set_subtitle(MISSING)
        lo, hi = (self.ci.min, self.ci.max) if self.available else (0, 1)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, max(1, (self.ci.step if self.available else 1) or 1))
        self.scale.set_draw_value(False)
        self.scale.set_size_request(width, -1)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.value = Gtk.Label(css_classes=["value-label"], width_chars=6, xalign=1)
        self.row.add_suffix(self.scale)
        self.row.add_suffix(self.value)
        self.row.set_sensitive(self.available)
        self._pending = None
        self._timer = None
        self.scale.connect("value-changed", self._changed)
        self.refresh()

    def _changed(self, *_a):
        v = int(round(self.scale.get_value()))
        if self.available:
            self.value.set_label(self.fmt(v, self.ci))
        if self._updating:
            return
        # Escribir como mucho cada 60 ms mientras se arrastra.
        self._pending = v
        if self._timer is None:
            self._timer = GLib.timeout_add(60, self._flush)

    def _flush(self):
        self._timer = None
        if self._pending is not None:
            self.card.set(self.name, self._pending)
            self._pending = None
        return False

    def refresh(self):
        if not self.available:
            return
        v = self.card.get(self.name, self.ci.min)
        self._updating = True
        self.scale.set_value(v)
        self.value.set_label(self.fmt(v, self.ci))
        self._updating = False


def untested_tag():
    return Gtk.Label(label=_("sin probar"), css_classes=["tag-untested"], valign=Gtk.Align.CENTER)


def experimental_tag():
    return Gtk.Label(label=_("experimental"), css_classes=["tag-untested"], valign=Gtk.Align.CENTER)


def plain_row(title, subtitle="", make=Adw.ActionRow, **props):
    """Fila con textos de fuera (nombres de perfiles, tarjetas, programas), que
    pueden llevar «&» o «<» y no son marcado de Pango. Los textos se ponen
    después de crearla: si van a la vez, GTK los lee antes como marcado."""
    row = make(use_markup=False, **props)
    row.set_title(title)
    row.set_subtitle(subtitle)
    return row


def delete_button(callback):
    b = Gtk.Button(label=_("Borrar"), valign=Gtk.Align.CENTER, css_classes=["delete-button"])
    b.connect("clicked", lambda *_a: callback())
    return b


def group(title, description="", untested=False, experimental=False):
    g = Adw.PreferencesGroup(title=title, description=description)
    if untested:
        g.set_header_suffix(untested_tag())
    elif experimental:
        g.set_header_suffix(experimental_tag())
    return g
