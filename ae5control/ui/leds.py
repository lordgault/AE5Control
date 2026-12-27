# SPDX-License-Identifier: GPL-3.0-or-later
"""Página Iluminación: luces de la tarjeta y tira LED externa."""

from gi.repository import Adw, Gdk, GLib, Graphene, Gsk, Gtk

from .. import config, lights
from ..i18n import _
from .pages import Page, group

SWATCHES = (("#e3202d", _("Rojo")), ("#ff7a00", _("Naranja")), ("#ffd000", _("Amarillo")), ("#22c04a", _("Verde")),
            ("#00c8d7", _("Turquesa")), ("#2060ff", _("Azul")), ("#9030ff", _("Morado")), ("#ff30a0", _("Rosa")),
            ("#ffffff", _("Blanco")))


def _rgba(color):
    c = Gdk.RGBA()
    c.parse(color)
    return c


def _hex(rgba):
    return "#%02x%02x%02x" % tuple(round(v * 255) for v in (rgba.red, rgba.green, rgba.blue))


class Dot(Gtk.Widget):
    """Un círculo de un color. Apagado, solo el borde."""

    def __init__(self, color, size):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.set_size_request(size, size)
        self.color, self.level = color, 1

    def paint(self, color, level=1):
        self.color, self.level = color, level
        self.queue_draw()

    def do_snapshot(self, snap):
        r = min(self.get_width(), self.get_height()) / 2
        centre = Graphene.Point().init(self.get_width() / 2, self.get_height() / 2)
        builder = Gsk.PathBuilder.new()
        builder.add_circle(centre, r)
        circle = builder.to_path()     # to_path() vacía el constructor
        snap.append_fill(circle, Gsk.FillRule.WINDING, _rgba("#2b2d33"))
        if self.level:
            c = _rgba(self.color)
            c.alpha = 0.25 + 0.75 * self.level     # con poco brillo se tiene que seguir viendo el color
            snap.append_fill(circle, Gsk.FillRule.WINDING, c)


class Zone:
    """Un grupo de luces: encender, color, brillo y, en la tira, cuántas son."""

    def __init__(self, page, zone, g, delay):
        self.page, self.zone, self.delay = page, zone, delay
        self.values = lights.settings(config.load(), zone)
        self._timer = 0
        self._updating = False

        self.on = Adw.SwitchRow(title=_("Encendidas"))
        self.on.connect("notify::active", lambda *_a: self._change("on", self.on.get_active()))
        g.add(self.on)

        self.leds = []
        if zone == "card":
            row = Adw.ActionRow(title=_("Qué luces cambiar"),
                                subtitle=_("Sin marcar ninguna, el color se pone en las cinco."))
            box = Gtk.Box(spacing=4, margin_top=6, margin_bottom=6)
            for i in range(lights.CARD_LEDS):
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                dot = Dot(lights.RED, 26)
                col.append(dot)
                col.append(Gtk.Label(label=str(i + 1), css_classes=["caption", "dim-label"]))
                b = Gtk.ToggleButton(child=col, css_classes=["flat", "led"], tooltip_text=_("Luz {n}").format(n=i + 1))
                b.connect("toggled", lambda *_a: self.refresh())
                box.append(b)
                self.leds.append((b, dot))
            row.add_suffix(box)
            g.add(row)
        else:
            self.count = Adw.SpinRow.new_with_range(1, lights.MAX_STRIP, 1)
            self.count.set_title(_("Número de luces de la tira"))
            self.count.set_subtitle(_("El driver admite hasta 100."))
            self.count.connect("notify::value", lambda *_a: self._change("count", int(self.count.get_value())))
            g.add(self.count)

        row = Adw.ActionRow(title=_("Color"))
        box = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
        self.swatches = []
        for color, name in SWATCHES:
            b = Gtk.Button(child=Dot(color, 22), css_classes=["flat", "swatch"], tooltip_text=name)
            b.connect("clicked", lambda _b, c=color: self._color(c))
            box.append(b)
            self.swatches.append((b, color))
        self.custom = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False, title=_("Elegir un color")),
                                            valign=Gtk.Align.CENTER, margin_start=8, tooltip_text=_("Otro color"))
        self.custom.connect("notify::rgba", lambda *_a: self._color(_hex(self.custom.get_rgba())))
        box.append(self.custom)
        row.add_suffix(box)
        g.add(row)

        row = Adw.ActionRow(title=_("Brillo"))
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_size_request(260, -1)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.scale.connect("value-changed", lambda *_a: self._change("brightness", int(round(self.scale.get_value()))))
        self.percent = Gtk.Label(css_classes=["value-label"], width_chars=6, xalign=1)
        row.add_suffix(self.scale)
        row.add_suffix(self.percent)
        g.add(row)
        self.refresh()

    def _chosen(self):
        """Las luces a las que va el color."""
        marked = [i for i, (b, _d) in enumerate(self.leds) if b.get_active()]
        return marked or list(range(len(self.values["colors"])))

    def _color(self, color):
        if self._updating:
            return
        colors = list(self.values["colors"])
        for i in self._chosen():
            colors[i] = color
        self.values["on"] = True     # elegir un color con las luces apagadas las enciende
        self._change("colors", colors)

    def _change(self, key, value):
        if self._updating:
            return
        self.values[key] = value
        self.refresh()
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(self.delay, self._send)

    def _send(self):
        self._timer = 0
        lights.store(self.zone, self.values)
        if not lights.apply(self.page.card, self.zone, self.values):
            self.page.app.toast(_("El driver no ha aceptado el cambio de las luces."))
        return False

    def refresh(self):
        v = self.values
        self._updating = True
        self.on.set_active(v["on"])
        self.scale.set_value(v["brightness"])
        self.percent.set_label(f"{v['brightness']} %")
        if self.zone == "strip":
            self.count.set_value(v["count"])
        for (_b, dot), color in zip(self.leds, v["colors"]):
            dot.paint(color, v["brightness"] / 100 if v["on"] else 0)
        shown = {v["colors"][i] for i in self._chosen()}
        for b, color in self.swatches:
            (b.add_css_class if shown == {color} else b.remove_css_class)("chosen")
        self.custom.set_rgba(_rgba(v["colors"][self._chosen()[0]]))
        self._updating = False


class Luces(Page):
    icon = "ae5-light-symbolic"
    title = _("Iluminación")
    subtitle = _("Luces LED de la tarjeta y de la tira externa.")

    @classmethod
    def wanted(cls, app):
        return lights.available(app.card)

    def build(self):
        self.zones = []
        if lights.has_card(self.card):
            g = self.add(group(_("Luces de la tarjeta"), untested=True))
            self.zones.append(Zone(self, "card", g, 80))
        if lights.has_strip(self.card):
            g = self.add(group(_("Tira LED externa"), _("La que se enchufa en el conector de luces de la tarjeta."),
                               untested=True))
            # Cada envío a la tira usa por un momento una vía de sonido de la tarjeta: se
            # espera a que el usuario pare de tocar.
            self.zones.append(Zone(self, "strip", g, 350))
        self.add(Adw.PreferencesGroup(description=_(
            "Las luces se quedan como las dejes: se vuelven a poner al iniciar sesión, si AE-5 Control arranca con el "
            "sistema. No forman parte de los perfiles. El driver solo admite colores fijos, sin efectos.")))

    def refresh(self):
        for z in self.zones:
            z.refresh()
