# SPDX-License-Identifier: GPL-3.0-or-later
"""Aplicación y ventana principal."""

from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Gdk, Gio, GLib, Pango  # noqa: E402

from .. import __version__, card as C, config, profiles, system  # noqa: E402
from .pages import (Inicio, Salidas, Efectos, Ecualizador, EfectosSoftware, Microfono, Perfiles,  # noqa: E402
                    Diagnostico, Controles, Ajustes, page_width)
from .mixer import Mezclador  # noqa: E402
from .leds import Luces  # noqa: E402
from .wizard import Asistente  # noqa: E402
from ..i18n import _  # noqa: E402

NAV = [
    (_("AUDIO"), None),
    ("inicio", Inicio), ("mezclador", Mezclador), ("salidas", Salidas), ("efectos", Efectos), ("eq", Ecualizador), ("softfx", EfectosSoftware),
    ("mic", Microfono), ("perfiles", Perfiles), ("controles", Controles), ("luces", Luces),
    (_("SISTEMA"), None),
    ("diag", Diagnostico), ("asistente", Asistente), ("ajustes", Ajustes),
]


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=system.APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self._state = None                            # controles que cambian el estado, para notar cambios de fuera
        self._next_profile, self._profile_timer = None, 0
        self.soft = None                              # soft_card() de la última lectura
        self.marks = ((None, False), (None, False))   # perfil puesto y si se ha modificado: AE-5, software

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).with_name("style.css")))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if Adw.get_minor_version() >= 6:  # variables CSS de libadwaita 1.6+
            css2 = Gtk.CssProvider()
            css2.load_from_path(str(Path(__file__).with_name("style-vars.css")))
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css2,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(
            str(Path(__file__).with_name("icons")))
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self._about)
        self.add_action(about)

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        self.card = C.Card()
        self.status = C.Status(self.card)
        profiles.ensure_default(self.card)
        profiles.ensure_factory(self.card)
        self._build()
        self.refresh_all()
        from .. import keeper, fixes
        if system.KEEPER_AUTOSTART.exists():
            fixes.refresh_autostart()
            running = keeper.running()
            # El de antes de actualizar sigue con el código antiguo hasta que se reinicia.
            if running is None or (running[1] != __version__ and keeper.stop()):
                fixes.start_keeper_now()  # p. ej. si se salió desde la bandeja
        from .. import softfx
        softfx.ensure_running(self.card.index if self.card.ok else None)
        if not config.load().get("first_run_done"):
            self.show_page("asistente")
        self.win.present()

    # ----- ventana -----
    MIN_SIZE = (900, 400)
    WIN_FILE = "ventana.json"   # aparte de config.json para no pisarse con el guardián

    def _restore_size(self):
        import json
        w, h, maxed = 1180, 800, False
        try:
            d = json.loads((config.config_dir() / self.WIN_FILE).read_text())
            w, h = max(self.MIN_SIZE[0], int(d["width"])), max(self.MIN_SIZE[1], int(d["height"]))
            maxed = bool(d.get("maximized"))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.win.set_default_size(w, h)
        if maxed:
            self.win.maximize()
        self._size_timer = 0
        for prop in ("default-width", "default-height", "maximized"):
            self.win.connect(f"notify::{prop}", self._size_changed)
        self.win.connect("close-request", lambda *_a: (self._save_size(), False)[1])

    def _size_changed(self, *_a):
        # se guarda medio segundo después de soltar, no en cada píxel del arrastre
        if self._size_timer:
            GLib.source_remove(self._size_timer)
        self._size_timer = GLib.timeout_add(500, self._save_size)

    def _save_size(self):
        import json
        self._size_timer = 0
        maxed = self.win.is_maximized()
        p = config.config_dir() / self.WIN_FILE
        try:
            old = json.loads(p.read_text())
        except (OSError, ValueError):
            old = {}
        d = {"width": old.get("width", 1180), "height": old.get("height", 800), "maximized": maxed}
        if not maxed:   # maximizada: se recuerda el tamaño de antes para cuando se restaure
            w, h = self.win.get_default_size()
            if w > 0 and h > 0:
                d["width"], d["height"] = w, h
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(d))
        except OSError:
            pass
        return False

    def _build(self):
        self.win = Adw.ApplicationWindow(application=self, title="AE-5 Control")
        self.win.set_size_request(*self.MIN_SIZE)
        self._restore_size()
        self.toasts = Adw.ToastOverlay()

        # Dos columnas, como en las aplicaciones de GNOME: la barra lateral va de arriba
        # abajo y a su derecha el contenido, con el selector de tarjeta, el título y la
        # barra de estado.
        hb = Adw.HeaderBar(show_start_title_buttons=False)
        title = Adw.WindowTitle(title="AE-5 Control", subtitle=_("Centro de control de la Sound BlasterX AE-5 Plus"))
        hb.set_title_widget(title)
        self.pill_out = Gtk.Label(ellipsize=Pango.EllipsizeMode.END)
        self.dev_pop = Gtk.Popover()
        self.dev_pop.connect("show", self._fill_devices)
        self.dev_btn = Gtk.MenuButton(can_shrink=True, child=self.pill_out, popover=self.dev_pop, css_classes=["pill-menu"],
                                      tooltip_text=_("Elegir la tarjeta de salida y de entrada"))
        hb.pack_start(self.dev_btn)
        menu = Gio.Menu()
        menu.append(_("Acerca de AE-5 Control"), "app.about")
        hb.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu))
        self.pill_state = Gtk.Label(css_classes=["pill"])
        self.pill_prof = Gtk.Label(css_classes=["pill", "pill-accent"], ellipsize=Pango.EllipsizeMode.END,
                                   max_width_chars=24)
        hb.pack_end(self.pill_state)
        hb.pack_end(self.pill_prof)
        # En una ventana estrecha el título no cabe entre los botones y salía cortado («AE-…»).
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 1120px"))
        narrow.add_setter(title, "visible", False)
        narrow.add_setter(self.pill_out, "max-width-chars", 30)
        self.win.add_breakpoint(narrow)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack = Gtk.Stack(hexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.pages = {}
        self.nav_rows = {}
        lb = None
        for key, cls in NAV:
            if cls is None:
                side.append(Gtk.Label(label=key, xalign=0, css_classes=["sidebar-group"]))
                lb = Gtk.ListBox(css_classes=["navigation-sidebar"])
                lb.connect("row-activated", self._nav)
                side.append(lb)
                continue
            if not cls.wanted(self):
                continue
            page = cls(self)
            self.pages[key] = page
            self.stack.add_named(page.widget, key)
            row = Gtk.ListBoxRow()
            row.key = key
            b = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=6)
            b.append(Gtk.Image.new_from_icon_name(cls.icon))
            b.append(Gtk.Label(label=cls.title, xalign=0))
            row.set_child(b)
            lb.append(row)
            self.nav_rows[key] = (lb, row)

        # Sin barra de título propia: «AUDIO» queda a la altura del selector de tarjeta.
        # WindowHandle deja arrastrar la ventana desde la barra lateral, como desde una barra de título.
        side.add_css_class("sidebar-top")
        side_tv = Gtk.WindowHandle(css_classes=["sidebar-box"], child=Gtk.ScrolledWindow(
            child=side, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        side_tv.set_size_request(210, -1)

        tv = Adw.ToolbarView(hexpand=True)
        tv.add_top_bar(hb)
        tv.set_content(self.stack)
        self.statusbar = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["statusbar"])
        tv.add_bottom_bar(self.statusbar)

        body = Gtk.Box()
        body.append(side_tv)
        body.append(tv)
        self.toasts.set_child(body)
        self.win.set_content(self.toasts)
        self._fit_id = 0
        self.win.connect("realize", lambda w: w.get_surface().connect("layout", self._layout))
        self.show_page("inicio")
        GLib.timeout_add_seconds(1, self._marks_tick)

    def _layout(self, *_a):
        # la medida nueva se sabe al terminar de recolocar la ventana, no durante el aviso
        if not self._fit_id:
            self._fit_id = GLib.idle_add(self._fit_width)

    def _fit_width(self):
        self._fit_id = 0
        available = self.stack.get_width()
        if available > 0:
            for page in self.pages.values():
                page.set_width(page_width(available))
        return False

    def _nav(self, lb, row):
        self.show_page(row.key)

    def show_page(self, key):
        target_lb, target_row = self.nav_rows[key]
        for lb in {lb for lb, _ in self.nav_rows.values()}:
            if lb is not target_lb:
                lb.unselect_all()
        target_lb.select_row(target_row)
        self.stack.set_visible_child_name(key)
        self._read_marks()
        self.pages[key].refresh()

    def _fill_devices(self, *_a):
        from .. import pipewire
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=8, margin_bottom=8,
                      margin_start=8, margin_end=8)
        for mc, title in (("Audio/Sink", _("Salida de sonido")), ("Audio/Source", _("Entrada (micrófono)"))):
            box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
            nodes, default = pipewire.nodes(mc)
            first = None
            for n in nodes:
                b = Gtk.CheckButton(label=n.description, active=(n.id == default))
                if first is None:
                    first = b
                else:
                    b.set_group(first)
                b.connect("toggled", self._device_chosen, mc, n)
                box.append(b)
            if not nodes:
                box.append(Gtk.Label(label=_("PipeWire no muestra ninguna"), xalign=0, css_classes=["dim-label"]))
            box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        idle = pipewire.idle_devices()
        if idle:
            box.append(Gtk.Label(label=_("Apagadas, sin nada enchufado"), xalign=0, css_classes=["heading"]))
            for d in idle:
                line = Gtk.Box(spacing=12)
                line.append(Gtk.Label(label=d.name, xalign=0, hexpand=True, css_classes=["dim-label"]))
                if d.profile is not None:
                    b = Gtk.Button(label=_("Encender"))
                    b.connect("clicked", lambda _b, d=d: self.wake_device(d))
                    line.append(b)
                box.append(line)
            box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        box.append(Gtk.Label(label=_("La tarjeta elegida pasa a ser la de Ubuntu. Las opciones propias de la AE-5\n"
                                   "siguen en sus páginas; con las demás tarjetas, los efectos están en «Efectos por software»."),
                             xalign=0, css_classes=["dim-label", "caption"]))
        self.dev_pop.set_child(box)

    def _device_chosen(self, btn, mc, node):
        if btn.get_active():
            self.choose_device(mc, node)

    def choose_device(self, mc, node):
        """Hace de una tarjeta la salida o la entrada de Ubuntu."""
        from .. import pipewire
        if mc == "Audio/Sink":
            from .. import softfx
            ok, _err = softfx.route_to(node, self.card.index if self.card.ok else None)
        else:
            ok = pipewire.set_default_node(mc, node.id)
        if ok:
            self.toast((_("Salida: {name}") if mc == "Audio/Sink" else _("Entrada: {name}")).format(name=node.description))
        else:
            self.toast(_("No se pudo cambiar la tarjeta."))
        self.refresh_all()

    def wake_device(self, idle):
        """Enciende una tarjeta que Ubuntu tenía apagada, para poder elegirla."""
        from .. import pipewire
        self.dev_pop.popdown()
        if not pipewire.wake_device(idle):
            self.toast(_("No se pudo encender la tarjeta."))
            return

        def check():     # PipeWire tarda un momento en crear la salida
            still = any(d.id == idle.id for d in pipewire.idle_devices())
            self.toast(_("No se pudo encender la tarjeta.") if still else _("{name}: encendida.").format(name=idle.name))
            self.refresh_all()
            return False
        GLib.timeout_add(1000, check)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    # ----- estado -----
    def refresh_status(self):
        self.status = C.Status(self.card)
        st = self.status
        mode = {"Headphone": _("Auriculares"), "Speakers": _("Altavoces")}.get(st.output_select, st.output_select or "?")
        from .. import pipewire
        nodes, default = pipewire.nodes("Audio/Sink")
        cur = next((n for n in nodes if n.id == default), None)
        if cur is not None and self.card.ok and cur.card == self.card.index:
            self.pill_out.set_label(f"{system.card_model()} · " + _("{mode} (trasera)").format(mode=mode) + "  ▾")
        elif cur is not None:
            self.pill_out.set_label(_("Salida: {name}").format(name=cur.description[:40]) + "  ▾")
        else:
            self.pill_out.set_label(_("Elegir tarjeta") + "  ▾")
        errors = [t for g, t in st.problems() if g == "error"]
        self.pill_state.set_label(_("✓ Tarjeta correcta") if not errors else "✗ " + _("{n} problema(s)").format(n=len(errors)))
        for c in ("pill-ok", "pill-bad"):
            self.pill_state.remove_css_class(c)
        self.pill_state.add_css_class("pill-ok" if not errors else "pill-bad")
        self.soft = self.soft_card()
        self._read_marks()
        idx = self.card.index if self.card.ok else "-"
        sim = _(" · SIMULADA") if system.simulated() else ""
        self.statusbar.set_label(
            _("AE-5 Control {v} · tarjeta {idx} · modelo {model} · {pkg} · kernel {kernel}").format(
                v=__version__, idx=idx, model=system.card_model() if st.ae5_model else '?', pkg=system.packaging(),
                kernel=st.kernel) + sim)

    # ----- perfil puesto -----
    # Los controles también cambian sin pasar por un perfil (una barra, la
    # bandeja, otro programa): se comparan cada segundo con los del perfil.
    def _read_marks(self):
        """Mira qué perfil está puesto. True si ha cambiado."""
        old = self.marks
        self.marks = (profiles.current(self.card),
                      profiles.soft_current(self.soft[0]) if self.soft else (None, False))
        name, modified = self.marks[1 if self.soft else 0]
        if name == "":
            name = _("Plano")
        elif name is None:
            name = _("sin perfil")
        self.pill_prof.set_label((_("Perfil: {name} (modificado)") if modified else _("Perfil: {name}")).format(name=name))
        return self.marks != old

    def _marks_tick(self):
        if not self.win.get_mapped():
            return True
        # Enchufar, silenciar o el guardián cambian el estado: se nota en estos controles.
        state = [self.card.get(n) for n in (C.FRONT_SW, C.OUTPUT_SELECT, C.AUTO_DETECT)] + self.card.jacks()
        if state != self._state:
            first, self._state = self._state is None, state
            if not first:
                GLib.timeout_add(500, lambda: (self.refresh_all(), False)[1])
        if self._read_marks():
            page = self.pages[self.stack.get_visible_child_name()]
            if hasattr(page, "refresh_profiles"):
                page.refresh_profiles()
        return True

    @staticmethod
    def _mark(key, state):
        name, modified = state
        return "" if key != name else "modified" if modified else "on"

    def profile_mark(self, name):
        """"on" si el perfil de la AE-5 está puesto, "modified" si después se ha cambiado algo, o ""."""
        return self._mark(name, self.marks[0])

    def soft_mark(self, entry):
        """Lo mismo para un perfil por software. Los de otra tarjeta: el último que se puso en ella."""
        if self.soft and entry["card"] == self.soft[0]:
            return self._mark("" if entry.get("flat") else entry["name"], self.marks[1])
        return "on" if profiles.soft_is_active(entry) else ""

    def refresh_all(self):
        """Estado y página a la vista; las demás se ponen al día al abrirlas (show_page)."""
        self.refresh_status()
        self.pages[self.stack.get_visible_child_name()].refresh()

    # ----- acciones -----
    PROFILE_REST = 1000     # ms entre dos perfiles

    def apply_profile(self, name):
        """Pone un perfil. Al pulsar varios muy seguidos se ponen el primero y el
        último: los de en medio solo añadirían cortes (Registro, Entrada 112)."""
        self._next_profile = name
        if self._profile_timer:
            return
        self._put_profile()
        self._profile_timer = GLib.timeout_add(self.PROFILE_REST, self._profile_rested)

    def _profile_rested(self):
        self._profile_timer = 0
        if self._next_profile is not None:
            self.apply_profile(self._next_profile)
        return False

    def _put_profile(self):
        name, self._next_profile = self._next_profile, None
        try:
            failed = profiles.apply(self.card, name)
        except (OSError, ValueError):
            self.refresh_all()
            self.toast(_("No se pudo leer el perfil «{name}».").format(name=name))
            return
        cfg = config.load()
        cfg["active_profile"] = name
        config.save(cfg)
        self.refresh_all()
        if failed:
            self.toast(_("Perfil «{name}» aplicado; {n} control(es) no se pudieron poner.").format(name=name, n=len(failed)))
        else:
            self.toast(_("Perfil «{name}» aplicado.").format(name=name))

    def soft_card(self):
        """(node.name, nombre visible) de la salida actual si no es la AE-5, o None."""
        from .. import softfx
        cur = softfx.current_output()
        if cur is not None and not (self.card.ok and cur.card == self.card.index):
            return cur.name, cur.description
        return None

    def apply_soft_profile(self, entry):
        ok, err = profiles.soft_apply(entry, self.card.index if self.card.ok else None)
        self.refresh_all()
        if ok:
            self.toast(_("Perfil «{name}» aplicado en {card}.").format(name=entry["name"], card=entry["label"]))
        elif err == "card":
            self.toast(_("{card} no está conectada. Los efectos del perfil quedan puestos para cuando la elijas.").format(
                card=entry["label"]))
        else:
            self.toast(_("No se pudieron poner los efectos: {e}").format(e=err))

    def confirm(self, heading, body, action, callback):
        """Pregunta antes de algo que no se puede deshacer."""
        dlg = Adw.AlertDialog(heading=heading, body=body, default_response="cancel", close_response="cancel")
        dlg.add_response("cancel", _("Cancelar"))
        dlg.add_response("ok", action)
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.connect("response", lambda _d, r: callback() if r == "ok" else None)
        dlg.present(self.win)

    def delete_soft_profile(self, entry):
        self.confirm(_("¿Borrar el perfil «{name}»?").format(name=entry["name"]), _("No se puede deshacer."),
                     _("Borrar"), lambda: (profiles.soft_delete(entry), self.refresh_all()))

    def undo_fix(self, fx):
        from .. import fixes

        def finish(ok, msg):
            if ok:
                fixes.record(fx.id, False)
            self.toast(msg)
            self.refresh_all()
            return False
        if not fx.needs_root:
            finish(*fx.undo())
            return
        import threading     # la ventana no se para mientras se escribe la contraseña
        threading.Thread(target=lambda: GLib.idle_add(finish, *fx.undo()), daemon=True).start()

    def _about(self, *_a):
        about = Adw.AboutWindow(
            transient_for=self.win, application_name="AE-5 Control", application_icon=system.APP_ID,
            version=__version__, developer_name="Patrick",
            comments=_("Centro de control para la Creative Sound BlasterX AE-5 Plus en Linux.\n"
                     "Interfaz inspirada en el aspecto de Project Atlas; código propio."),
            license_type=Gtk.License.GPL_3_0, website="https://github.com/lordgault/AE5Control")
        about.present()


def main(argv):
    return App().run(argv)
