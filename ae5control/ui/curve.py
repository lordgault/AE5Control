# SPDX-License-Identifier: GPL-3.0-or-later
"""Dibujo de la curva del ecualizador.

Se pinta con Gtk.Snapshot (GTK 4.14 o posterior) y no con cairo, que pediría
instalar aparte python3-gi-cairo."""

from gi.repository import Gdk, Graphene, Gsk, Gtk

GUTTER = 44       # sitio de los números de la izquierda, en píxeles
TOP, BOTTOM = 12, 24
HEIGHT = 200


def _rgba(text):
    c = Gdk.RGBA()
    c.parse(text)
    return c


GRID, ZERO, LINE, FILL, TEXT = (_rgba(c) for c in (
    "rgba(255,255,255,0.08)", "rgba(255,255,255,0.3)", "#ff5a64", "rgba(227,32,45,0.2)", "rgba(255,255,255,0.6)"))


def db_text(v):
    """«+1,1», «−2» o «0»."""
    if not round(v, 1):
        return "0"
    return f"{v:+.1f}".removesuffix(".0").replace("-", "−").replace(".", _DECIMAL)


def _decimal():
    from ..i18n import LANG
    return "," if LANG == "es" else "."


_DECIMAL = _decimal()


class Curve(Gtk.Widget):
    """La curva de las bandas. Cada punto queda encima de su deslizador si las
    columnas de debajo empiezan en GUTTER y miden todas lo mismo."""

    def __init__(self, labels):
        super().__init__(hexpand=True)
        self.set_size_request(-1, HEIGHT)
        self.labels = labels
        self.values = [0] * len(labels)
        self.limit = 12

    def show(self, values, limit):
        self.values, self.limit = list(values), limit
        self.queue_draw()

    def _text(self, snap, text, x, y, right=False):
        lay = self.create_pango_layout(text)
        w, h = lay.get_pixel_size()
        snap.save()
        snap.translate(Graphene.Point().init(x - w if right else x - w / 2, y - h / 2))
        snap.append_layout(lay, TEXT)
        snap.restore()

    def do_snapshot(self, snap):
        w, h = self.get_width() - GUTTER, self.get_height() - TOP - BOTTOM
        if w <= 0 or h <= 0:
            return
        n = len(self.values)
        xs = [GUTTER + (i + 0.5) * w / n for i in range(n)]

        def y_of(v):
            return TOP + h * (self.limit - max(-self.limit, min(self.limit, v))) / (2 * self.limit)

        def rect(color, x, y, rw, rh):
            snap.append_color(color, Graphene.Rect().init(x, y, rw, rh))

        for k in (1, 0.5, 0, -0.5, -1):
            y = round(y_of(k * self.limit))
            rect(GRID if k else ZERO, GUTTER, y, w, 1)
            self._text(snap, db_text(k * self.limit), GUTTER - 10, y, right=True)
        for x, label in zip(xs, self.labels):
            rect(GRID, round(x), TOP, 1, h)
            self._text(snap, label, x, TOP + h + BOTTOM / 2 + 2)

        ys = [y_of(v) for v in self.values]

        def trace(b):
            # Tangentes horizontales en cada punto: la línea no se pasa de los valores.
            b.move_to(GUTTER, ys[0])
            b.line_to(xs[0], ys[0])
            for i in range(1, n):
                mid = (xs[i - 1] + xs[i]) / 2
                b.cubic_to(mid, ys[i - 1], mid, ys[i], xs[i], ys[i])
            b.line_to(GUTTER + w, ys[-1])

        area = Gsk.PathBuilder.new()
        trace(area)
        area.line_to(GUTTER + w, y_of(0))
        area.line_to(GUTTER, y_of(0))
        area.close()
        snap.append_fill(area.to_path(), Gsk.FillRule.WINDING, FILL)
        line = Gsk.PathBuilder.new()
        trace(line)
        snap.append_stroke(line.to_path(), Gsk.Stroke.new(2), LINE)
        dots = Gsk.PathBuilder.new()
        for x, y in zip(xs, ys):
            dots.add_circle(Graphene.Point().init(x, y), 4)
        snap.append_fill(dots.to_path(), Gsk.FillRule.WINDING, LINE)
