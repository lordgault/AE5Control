# SPDX-License-Identifier: GPL-3.0-or-later
"""Asistente de primer arranque: revisa el sistema y propone los arreglos."""

from gi.repository import Adw, Gtk

from .. import config, fixes, system
from .pages import Page
from .widgets import group
from ..i18n import _


class Asistente(Page):
    icon = "emblem-default-symbolic"
    title = _("Preparar la tarjeta")
    subtitle = (_("El programa revisa tu sistema y propone los arreglos que hacen falta para que la "
                "AE-5 Plus funcione en Ubuntu. Vienen marcados los necesarios; los ajustes "
                "recomendados, desmarcados. Todo se puede deshacer desde Diagnóstico."))

    def build(self):
        self.banner_group = self.add(Adw.PreferencesGroup())
        self.banner = Gtk.Label(xalign=0, wrap=True, css_classes=["card", "warn-box"])
        self.banner_group.add(self.banner)
        self.need_group = self.add(group(_("Arreglos necesarios")))
        self.opt_group = self.add(group(_("Ajustes recomendados"), _("Dependen de tu equipo.")))
        self.cmd_group = self.add(group(_("Orden para la terminal"),
                                        _("Si el programa no puede hacerlo él, copia esta orden en la terminal, pulsa Intro, escribe tu contraseña y reinicia.")))
        self.cmd_label = Gtk.Label(xalign=0, selectable=True, wrap=True, css_classes=["card", "monospace", "cmd-box"])
        copy = Gtk.Button(label=_("Copiar orden"), halign=Gtk.Align.START)
        copy.connect("clicked", lambda *_a: (self.app.win.get_clipboard().set(self.cmd_label.get_label()),
                                            self.app.toast(_("Orden copiada."))))
        self.cmd_group.add(self.cmd_label)
        self.cmd_group.add(copy)
        g = self.add(Adw.PreferencesGroup())
        box = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        skip = Gtk.Button(label=_("Ahora no"))
        skip.connect("clicked", self._skip)
        self.apply_btn = Gtk.Button(label=_("Aplicar los marcados"), css_classes=["suggested-action"])
        self.apply_btn.connect("clicked", self._apply)
        box.append(skip)
        box.append(self.apply_btn)
        g.add(box)
        self.result = Gtk.Label(xalign=0, wrap=True, selectable=True)
        g.add(self.result)
        self.rows = []

    def refresh(self):
        st = self.app.status
        for grp, row in self.rows:
            grp.remove(row)
        self.rows = []
        self.items = []
        probs = [t for g, t in st.problems() if g == "error"]
        self.banner_group.set_visible(bool(probs))
        self.banner.set_label("⚠ " + "\n⚠ ".join(probs) if probs else "")
        cmd = ""
        for fx in fixes.build(self.card, st):
            needed = fx.needed()
            grp = self.opt_group if fx.optional else self.need_group
            row = Adw.ActionRow(title=fx.title, subtitle=fx.why)
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            check.set_active(needed and not fx.optional and not fx.manual)
            check.set_sensitive(needed and not fx.manual)
            row.add_prefix(check)
            tags = []
            if not needed:
                tags.append(_("ya está"))
            if needed and fx.needs_root:
                tags.append(_("pide contraseña"))
            if needed and fx.needs_reboot:
                tags.append(_("reiniciar"))
            if not needed and getattr(fx, "can_turn_off", False):
                b = Gtk.Button(label=_("Desactivar"), valign=Gtk.Align.CENTER)
                b.connect("clicked", self._turn_off, fx)
                row.add_suffix(b)
            if fx.manual and needed:
                tags.append(_("a mano"))
                b = Gtk.Button(label=_("Abrir Sonido"), valign=Gtk.Align.CENTER)
                b.connect("clicked", lambda _b, f=fx: self.app.toast(f.apply()[1]))
                row.add_suffix(b)
            for t in tags:
                row.add_suffix(Gtk.Label(label=t, css_classes=["tag-done" if t == _("ya está") else "tag"], valign=Gtk.Align.CENTER))
            grp.add(row)
            self.rows.append((grp, row))
            self.items.append((fx, check))
            if needed and fx.command():
                cmd = fx.command()
        self.cmd_group.set_visible(bool(cmd))
        self.cmd_label.set_label(cmd)
        self.result.set_label("")

    def _turn_off(self, _b, fx):
        ok, msg = fx.undo()
        fixes.record(fx.id, False)
        self.app.toast(msg)
        self.app.refresh_all()

    def _finish(self):
        cfg = config.load()
        cfg["first_run_done"] = True
        config.save(cfg)

    def _skip(self, *_a):
        self._finish()
        self.app.show_page("inicio")

    def _apply(self, *_a):
        lines = []
        reboot = False
        for fx, check in self.items:
            if not (check.get_active() and check.get_sensitive()):
                continue
            ok, msg = fx.apply()
            if ok:
                fixes.record(fx.id, True)
                reboot |= fx.needs_reboot
            lines.append(("✓ " if ok else "✗ ") + f"{fx.title}: {msg}")
        if not lines:
            lines.append(_("No había nada marcado."))
        if reboot:
            lines.append(_("\nReinicia el ordenador para terminar."))
        self._finish()
        self.app.refresh_all()
        self.result.set_label("\n".join(lines))
