# SPDX-License-Identifier: GPL-3.0-or-later
"""Página Mezclador: volumen de cada programa, salida y entrada de PipeWire."""

from gi.repository import Adw, GLib, Gtk, Pango

from .. import pipewire, softfx
from ..i18n import _
from .live import Live, Volume
from .pages import MIC_ICONS, SPEAKER_ICONS, Page, group
from .widgets import plain_row


class Row:
    """Una línea: icono, nombre, barra, silenciar y, en las tarjetas, «Por defecto»."""

    def __init__(self, page, node, icon, mute_icons, media_class=None):
        self.icon_box = Gtk.Box(css_classes=["mix-icon"], valign=Gtk.Align.CENTER)
        self.icon_box.append(Gtk.Image.new_from_icon_name(icon))
        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label", "caption"])
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        names.set_size_request(180, -1)
        names.append(self.title)
        names.append(self.detail)
        page.name_width.add_widget(names)     # todas las barras empiezan a la misma altura
        for label in (self.title, self.detail):
            label.set_max_width_chars(30)
        self.vol = Volume(mute_icons, width=80, on_mute=page.muted)
        self.vol.scale.set_hexpand(True)
        self.widget = Gtk.Box(spacing=12, css_classes=["mix-row"])
        for w in (self.icon_box, names, self.vol.scale, self.vol.value, self.vol.mute):
            self.widget.append(w)
        self.default = None
        if media_class:
            self.default = Gtk.Button(valign=Gtk.Align.CENTER)
            page.default_width.add_widget(self.default)
            self.default.connect("clicked", lambda *_a: page.app.choose_device(media_class, self.node))
            if node.name == softfx.NODE_NAME:
                # El filtro no se elige: se pone solo al elegir la tarjeta a la que va.
                self.default.set_opacity(0)
                self.default.set_can_target(False)
                self.default.set_can_focus(False)
            self.widget.append(self.default)

    def update(self, node, is_default, started):
        self.node = node
        name, detail = node.description, node.detail
        if detail and name != detail and name.endswith(detail):
            name = name[:-len(detail)].rstrip()     # «AE-5 Plus Estéreo analógico», en dos líneas
        self.title.set_label(name)
        self.title.set_tooltip_text(name)
        self.detail.set_label(detail)
        self.detail.set_visible(bool(detail))
        self.vol.player = node.player
        self.vol.show(node.id, node.volume, node.muted, started)
        dim = 0.5 if self.vol.mute.get_active() else 1
        for w in (self.icon_box, self.title, self.detail, self.vol.scale, self.vol.value):
            w.set_opacity(dim)
        if self.default:
            self.default.set_label("✓ " + _("Por defecto") if is_default else _("Por defecto"))
            self.default.set_sensitive(not is_default)


class Section:
    def __init__(self, page, title, icon, empty, mute_icons, media_class=None):
        self.page, self.icon, self.mute_icons, self.media_class = page, icon, mute_icons, media_class
        self.rows = {}
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "mix-card"])
        head = Gtk.Box(spacing=10)
        head.append(Gtk.Image(icon_name=icon, css_classes=["section-icon"]))
        head.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
        card.append(head)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.append(self.box)
        self.empty = Gtk.Label(label=empty, xalign=0, css_classes=["dim-label"], margin_top=8, margin_bottom=4)
        card.append(self.empty)
        g = page.add(Adw.PreferencesGroup())
        g.add(card)

    def busy(self):
        return any(r.vol.busy() for r in self.rows.values())

    def show(self, nodes, default, started):
        # El nombre también cuenta: PipeWire vuelve a usar los números de los que se van.
        keys = [(n.id, n.name) for n in nodes]
        if keys != list(self.rows):
            for r in self.rows.values():
                self.box.remove(r.widget)
            self.rows = {k: self.rows.get(k) or Row(self.page, n, self.icon, self.mute_icons, self.media_class)
                         for k, n in zip(keys, nodes)}
            for r in self.rows.values():
                self.box.append(r.widget)
        for n, r in zip(nodes, self.rows.values()):
            r.update(n, n.id == default, started)
        self.empty.set_visible(not nodes)


class IdleSection:
    """Tarjetas que Ubuntu tiene apagadas porque no detecta nada enchufado."""

    def __init__(self, page):
        self.page, self.shown, self.rows = page, None, []
        self.group = page.add(group(_("Tarjetas apagadas"), _(
            "Ubuntu las reconoce, pero no detecta nada enchufado y las deja sin salida ni entrada. "
            "Al enchufar algo se encienden solas. Si las enciendes a mano, dura hasta que cierres la sesión.")))
        self.group.set_visible(False)

    def show(self, idle):
        keys = [(d.id, d.name, d.profile) for d in idle]
        if keys == self.shown:
            return
        self.shown = keys
        for r in self.rows:
            self.group.remove(r)
        self.rows = []
        for d in idle:
            row = plain_row(d.name)
            if d.profile is not None:
                b = Gtk.Button(label=_("Encender"), valign=Gtk.Align.CENTER)
                b.connect("clicked", lambda _b, d=d: self.page.app.wake_device(d))
                row.add_suffix(b)
            self.group.add(row)
            self.rows.append(row)
        self.group.set_visible(bool(idle))


class Mezclador(Live, Page):
    icon = "ae5-mixer-symbolic"
    title = _("Mezclador")
    subtitle = _("Volumen de cada programa, salida y entrada de sonido.")

    def build(self):
        self.name_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.default_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.apps = Section(self, _("Aplicaciones"), "ae5-window-symbolic",
                            _("Ningún programa está usando el sonido ahora."), SPEAKER_ICONS)
        self.outs = Section(self, _("Salidas"), "audio-speakers-symbolic", _("PipeWire no muestra ninguna"),
                            SPEAKER_ICONS, "Audio/Sink")
        self.ins = Section(self, _("Entradas"), "audio-input-microphone-symbolic", _("PipeWire no muestra ninguna"),
                           MIC_ICONS, "Audio/Source")
        self.idle = IdleSection(self)
        self.add(Adw.PreferencesGroup(description=_(
            "Los programas que usan la tarjeta directamente por ALSA no salen aquí: se ven en Diagnóstico, "
            "en «Otros programas».")))
        self.start_live()

    def live_busy(self):
        return any(s.busy() for s in (self.apps, self.outs, self.ins))

    def live_read(self):
        return pipewire.mixer()

    def live_show(self, data, started):
        apps, outs, ins, d_out, d_in, idle = data
        self.apps.show(apps, None, started)
        self.outs.show(outs, d_out, started)
        self.ins.show(ins, d_in, started)
        self.idle.show(idle)

    def muted(self):
        """Tras silenciar: el botón de estado y la línea cambian de aspecto."""
        GLib.timeout_add(300, lambda: (self.app.refresh_all(), False)[1])

    def refresh(self):
        self.live_now()
