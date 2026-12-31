# SPDX-License-Identifier: GPL-3.0-or-later
"""Las páginas del programa."""

import threading

from gi.repository import Adw, Gtk, GLib, Pango

from .. import card as C, config, pipewire, profiles, fixes, system, i18n, spdif
from ..i18n import _
from .curve import GUTTER, Curve, db_text
from .live import Live, Volume
from .widgets import SwitchRow, ComboRow, ScaleRow, group, combo_row, delete_button, plain_row

GAIN_LABELS = {"Low (16-31 Ohms)": _("Baja (16-31 Ω)"), "Medium (32-149 Ohms)": _("Media (32-149 Ω)"),
               "High (150-600 Ohms)": _("Alta (150-600 Ω)")}
FILTER_LABELS = {"Slow Roll Off": _("Caída lenta (Slow Roll Off)"), "Minimum Phase": _("Fase mínima (Minimum Phase)"),
                 "Fast Roll Off": _("Caída rápida (Fast Roll Off)")}
OUTPUT_LABELS = {"Speakers": _("Altavoces"), "Headphone": _("Auriculares")}
INPUT_LABELS = {"Microphone": _("Micrófono (trasero)"), "Line In": _("Entrada de línea"),
                "Front Microphone": _("Micrófono frontal (no funciona con el driver actual)")}
VOICEFX_LABELS = {"Neutral": _("Ninguno (tu voz)"), "Female2Male": _("De mujer a hombre"),
                  "Male2Female": _("De hombre a mujer"), "ScrappyKid": _("Niño travieso"),
                  "Elderly": _("Anciano"), "Orc": _("Orco"), "Elf": _("Elfo"), "Dwarf": _("Enano"),
                  "AlienBrute": _("Alienígena bruto"), "Robot": _("Robot"), "Marine": _("Marine"),
                  "Emo": _("Emo"), "DeepVoice": _("Voz grave"), "Munchkin": _("Duendecillo")}
SVM_LABELS = {"Normal": "Normal", "Loud": _("Alto (Loud)"), "Night": _("Noche (Night)")}


def pct(v, ci):
    span = (ci.max - ci.min) or 1
    return f"{round(100 * (v - ci.min) / span)} %"


def raw(v, ci):
    return str(v)


def as_list(texts):
    """Un texto tal cual; varios, uno por línea con un punto delante."""
    return texts[0] if len(texts) == 1 else "\n".join("• " + t for t in texts)


def clear(box):
    """Vacía un Gtk.Box."""
    while (child := box.get_first_child()) is not None:
        box.remove(child)


def pill_flow():
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, column_spacing=8, row_spacing=8)


PAGE_WIDTH = 1000     # ancho mínimo que se intenta dar al contenido, en píxeles
SIDE_MARGIN = 200     # hueco a cada lado cuando la ventana es ancha


def page_width(available):
    """Ancho del contenido para el hueco que hay a la derecha de la barra lateral.
    En una ventana ancha deja SIDE_MARGIN a cada lado. Si así quedara más estrecho que
    PAGE_WIDTH, usa PAGE_WIDTH, y Adw.Clamp lo encoge si no cabe."""
    return max(PAGE_WIDTH, available - 2 * SIDE_MARGIN)


def find_clamp(page):
    """El Adw.Clamp que lleva dentro un Adw.PreferencesPage. libadwaita limita con él su
    contenido a 600 px y no da una propiedad para cambiarlo. None si una versión futura
    no lo tuviera: entonces se queda el ancho de fábrica."""
    todo = [page]
    while todo:
        w = todo.pop()
        if isinstance(w, Adw.Clamp):
            return w
        child = w.get_first_child()
        while child:
            todo.append(child)
            child = child.get_next_sibling()
    return None


class Page:
    icon = ""
    title = ""
    subtitle = ""

    def __init__(self, app):
        self.app = app
        self.card = app.card
        self.bound = []
        self.widget = Adw.PreferencesPage()
        self.clamp = find_clamp(self.widget)
        self.set_width(PAGE_WIDTH)
        head = Adw.PreferencesGroup()
        box = Gtk.Box(spacing=14)
        ic = Gtk.Image.new_from_icon_name(self.icon)
        ic.set_pixel_size(22)
        ic_bin = Gtk.Box(css_classes=["page-icon"], valign=Gtk.Align.CENTER)
        ic_bin.append(ic)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        texts.append(Gtk.Label(label=self.title, xalign=0, css_classes=["title-1"]))
        texts.append(Gtk.Label(label=self.subtitle, xalign=0, wrap=True, css_classes=["dim-label"]))
        box.append(ic_bin)
        box.append(texts)
        head.add(box)
        self.widget.add(head)
        self.build()

    @classmethod
    def wanted(cls, app):
        """False si la página no tiene sentido con esta tarjeta: no se enseña."""
        return True

    def set_width(self, width):
        if self.clamp:
            self.clamp.set_maximum_size(width)
            self.clamp.set_tightening_threshold(width)

    def add(self, g):
        self.widget.add(g)
        return g

    def bind(self, b, g):
        self.bound.append(b)
        g.add(b.row)
        return b

    def build(self):
        pass

    def refresh(self):
        for b in self.bound:
            b.refresh()


class Inicio(Live, Page):
    icon = "go-home-symbolic"
    title = _("Inicio")
    subtitle = _("Estado de la tarjeta, volumen y perfiles rápidos.")

    def build(self):
        self.hero_group = self.add(Adw.PreferencesGroup())
        self.hero = Gtk.Box(spacing=16, css_classes=["card", "hero"])
        self.hero_icon = Gtk.Image(pixel_size=30, css_classes=["hero-icon"], valign=Gtk.Align.CENTER)
        hb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.hero_title = Gtk.Label(xalign=0, css_classes=["title-3"])
        self.hero_text = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        hb.append(self.hero_title)
        hb.append(self.hero_text)
        btn = Gtk.Button(label=_("Comprobar ahora"), valign=Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_a: self.app.refresh_all())
        self.hero.append(self.hero_icon)
        self.hero.append(hb)
        self.hero.append(btn)
        self.hero_group.add(self.hero)

        tiles = self.add(Adw.PreferencesGroup())
        self.grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
        self.tiles = {}
        for i, key in enumerate((_("Modelo del driver"), _("Firmware / DSP"), _("Salida principal"), _("Ajustes de salida"))):
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "tile"])
            t.append(Gtk.Label(label=key, xalign=0, css_classes=["dim-label", "caption"]))
            v = Gtk.Label(xalign=0, css_classes=["tile-value"])
            d = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
            t.append(v)
            t.append(d)
            self.grid.attach(t, i, 0, 1, 1)
            self.tiles[key] = (t, v, d)
        tiles.add(self.grid)

        vol = self.add(group(_("Volumen"), _("Volumen de PipeWire de la AE-5.")))
        self.out_row = Adw.ActionRow(use_markup=False, title=_("Salida"))
        self.in_row = Adw.ActionRow(use_markup=False, title=_("Entrada"))
        self.out_vol, self.in_vol = Volume(), Volume()
        self.out_vol.add_to(self.out_row)
        self.in_vol.add_to(self.in_row)
        vol.add(self.out_row)
        vol.add(self.in_row)
        self.start_live()

        self.prof_group = self.add(group(_("Perfiles rápidos para AE-5"), _("Cada perfil guarda efectos, ecualizador, entrada del micrófono y ajustes de auriculares. Los efectos de voz y la ganancia del micrófono no cambian.")))
        self.soft_groups = []
        self.prof_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.prof_group.add(self.prof_box)

    def live_busy(self):
        return self.out_vol.busy() or self.in_vol.busy()

    def live_read(self):
        pw = self.app.status.pw
        return pw, [pipewire.get_volume(n) for n in (pw.sink_id, pw.source_id)]

    def live_show(self, data, started):
        pw, ((out, out_muted), (inp, in_muted)) = data
        if pw is not self.app.status.pw:     # ha cambiado la tarjeta mientras se leía
            return
        if out is not None and out_muted != pw.sink_muted:
            self.app.refresh_all()           # la han silenciado desde fuera: cambia el aviso de arriba
            return
        if out is not None:
            self.out_vol.show(pw.sink_id, out, out_muted, started)
        if inp is not None:
            self.in_vol.show(pw.source_id, inp, in_muted, started)

    def refresh(self):
        st = self.app.status
        probs = st.problems()
        errors = [t for g, t in probs if g == "error"]
        warns = [t for g, t in probs if g == "aviso"]
        for cls in ("hero-ok", "hero-warn", "hero-error"):
            self.hero.remove_css_class(cls)
        if errors:
            self.hero.add_css_class("hero-error")
            self.hero_icon.set_from_icon_name("dialog-error-symbolic")
            self.hero_title.set_label(_("Hay algo que impide que suene bien"))
            self.hero_text.set_label(as_list(errors))
        elif st.muted:
            self.hero.add_css_class("hero-warn")
            self.hero_icon.set_from_icon_name("audio-volume-muted-symbolic")
            self.hero_title.set_label(_("Silenciada"))
            self.hero_text.set_label(as_list(warns))
        elif warns:
            self.hero.add_css_class("hero-warn")
            self.hero_icon.set_from_icon_name("dialog-warning-symbolic")
            self.hero_title.set_label(_("Suena, con avisos"))
            self.hero_text.set_label(as_list(warns))
        else:
            self.hero.add_css_class("hero-ok")
            self.hero_icon.set_from_icon_name("audio-volume-high-symbolic")
            self.hero_title.set_label(_("Todo en orden"))
            self.hero_text.set_label(_("La tarjeta está reconocida como AE-5, la ruta de PipeWire es la correcta y la salida principal («Front») está activada."))

        def tile(key, good, value, detail):
            t, v, d = self.tiles[key]
            v.set_label(value)
            d.set_label(detail)
            for c in ("good", "bad"):
                v.remove_css_class(c)
            if good is not None:
                v.add_css_class("good" if good else "bad")

        tile(_("Modelo del driver"), st.ae5_model, f"{system.card_model()} ✓" if st.ae5_model else _("No es AE-5 ✗"),
             _("Controles «AE-5: …» presentes") if st.ae5_model else _("Subsistema {s}").format(s=st.subsystem or '?'))
        tile(_("Firmware / DSP"), bool(st.firmware), (st.firmware or _("No encontrado")), "linux-firmware")
        if st.muted:     # PipeWire apaga «Front» al silenciar: no es una avería
            tile(_("Salida principal"), None, _("Silenciada"), _("En el volumen, no en la tarjeta"))
        else:
            tile(_("Salida principal"), st.front_on, _("Activada ✓") if st.front_on else _("Silenciada ✗"),
                 _("«Front» en el driver: la toma trasera de la tarjeta"))
        ok_out = st.outputs_ok
        tile(_("Ajustes de salida"), ok_out, (_("Aplicados ✓") if ok_out else _("Restablecidos ✗")),
             f"Output Select: {OUTPUT_LABELS.get(st.output_select, st.output_select or '?')}")

        v, m = pipewire.get_volume(st.pw.sink_id)
        self.out_row.set_tooltip_text(st.pw.sink_name)
        self.out_row.set_subtitle(st.pw.sink_label or _("PipeWire no muestra la salida"))
        self.out_vol.show(st.pw.sink_id, v, m)
        v, m = pipewire.get_volume(st.pw.source_id)
        self.in_row.set_tooltip_text(st.pw.source_name)
        self.in_row.set_subtitle(st.pw.source_label or _("PipeWire no muestra la entrada"))
        self.in_vol.show(st.pw.source_id, v, m)

        self.refresh_profiles()

    def refresh_profiles(self):
        clear(self.prof_box)
        for _theme, title, items in profiles.by_theme():
            if not items:
                continue
            self.prof_box.append(Gtk.Label(label=title, xalign=0, css_classes=["dim-label", "caption"]))
            flow = pill_flow()
            for name, _note in items:
                b = Gtk.Button(label=name, css_classes=["pill-button"] + MARK_CSS[self.app.profile_mark(name)])
                b.connect("clicked", lambda _b, n=name: self.app.apply_profile(n))
                flow.append(b)
            self.prof_box.append(flow)
        # Un grupo por cada tarjeta con perfiles de efectos por software
        for g in self.soft_groups:
            self.widget.remove(g)
        self.soft_groups = []
        for _card_name, label, entries in profiles.soft_groups(self.app.soft):
            g = group(_("Perfiles rápidos para {card}").format(card=GLib.markup_escape_text(label)),
                      _("Efectos por software. Al pulsar uno, el sonido pasa a esta tarjeta con esos efectos."))
            flow = pill_flow()
            for e in entries:
                b = Gtk.Button(label=e["name"], css_classes=["pill-button"] + MARK_CSS[self.app.soft_mark(e)])
                b.connect("clicked", lambda _b, e=e: self.app.apply_soft_profile(e))
                flow.append(b)
            g.add(flow)
            self.widget.add(g)
            self.soft_groups.append(g)


class Salidas(Page):
    icon = "audio-speakers-symbolic"
    title = _("Salidas")
    subtitle = _("Auriculares o altavoces, ganancia, filtro del DAC y gestión de graves. Solo tomas traseras: el panel frontal de la caja no funciona con el driver actual.")

    def build(self):
        g = self.add(group(_("Salida")))

        def out_changed(v):
            cfg = config.load()
            cfg["output_mode"] = v
            config.save(cfg)
            self.app.refresh_status()

        def ad_changed(v):
            cfg = config.load()
            cfg["auto_detect"] = v
            config.save(cfg)

        self.bind(ComboRow(self.card, C.OUTPUT_SELECT, _("Salida activa"), _("Output Select · el guardián la mantiene"),
                           OUTPUT_LABELS, out_changed), g)
        self.bind(SwitchRow(self.card, C.AUTO_DETECT, _("Cambiar solo al enchufar"),
                            _("HP/Speaker Auto Detect · necesario para que suenen los auriculares"), ad_changed), g)

        g = self.add(group(_("Auriculares"), _("Controles propios de la AE-5.")))
        self.bind(ComboRow(self.card, C.HP_GAIN, _("Ganancia de auriculares"), _("Elige según la impedancia de tus auriculares"), GAIN_LABELS), g)
        self.bind(ComboRow(self.card, C.SOUND_FILTER, _("Filtro de sonido del DAC"), _("Filtro de interpolación del convertidor"), FILTER_LABELS), g)

        g = self.add(group(_("Altavoces"), _("Se usa al elegir «Altavoces». Para 5.1, PipeWire debe tener el perfil de 5.1.")))
        self.bind(ComboRow(self.card, "Surround Channel Config", _("Canales")), g)
        self.bind(SwitchRow(self.card, "Full-Range Front Speakers", _("Delanteros de rango completo"), _("Desactívalo si no reproducen graves")), g)
        self.bind(SwitchRow(self.card, "Full-Range Rear Speakers", _("Traseros de rango completo")), g)
        self.bind(SwitchRow(self.card, "Bass Redirection", _("Redirección de graves"), _("Envía los graves al subwoofer")), g)
        self.bind(ScaleRow(self.card, "Bass Redirection Crossover", _("Corte de graves"), _("Valor del driver (unidad sin comprobar)"), raw), g)

        self._build_spdif()

    # ----- salida óptica -----
    def _build_spdif(self):
        g = self.add(group(_("Salida óptica (S/PDIF)"),
                           _("Para un receptor o una barra de sonido conectados por cable óptico. Mientras está activa, "
                             "las tomas analógicas (auriculares y altavoces) no suenan. El Dolby Digital lo codifica el "
                             "procesador del PC, no la tarjeta: el driver de Linux no tiene Dolby Digital Live ni DTS Connect."),
                           untested=True))
        self.spdif_modes = []
        self.spdif_labels = spdif.mode_labels()
        self.spdif_model = Gtk.StringList()
        self.spdif_row = combo_row(title=_("Modo"), model=self.spdif_model)
        self.spdif_row.connect("notify::selected", self._spdif_changed)
        g.add(self.spdif_row)
        self.pass_row = Adw.SwitchRow(title=_("Paso directo de AC3 y DTS"),
                                      subtitle=_("Deja que el reproductor (VLC, Kodi, mpv) mande el sonido de la película "
                                                 "tal cual al receptor. Solo en «Estéreo digital»; actívalo también en el reproductor."))
        self.pass_row.connect("notify::active", self._pass_changed)
        g.add(self.pass_row)
        self._spdif_updating = False
        self._refresh_spdif()

    def _refresh_spdif(self):
        self._spdif_updating = True
        try:
            modes, cur = spdif.snapshot(self.card.index) if self.card.ok else (["off"], "off")
            if modes != self.spdif_modes:
                self.spdif_modes = modes
                self.spdif_model.splice(0, self.spdif_model.get_n_items(), [self.spdif_labels[m] for m in modes])
            if cur in modes:
                self.spdif_row.set_selected(modes.index(cur))
            missing = "ac3" not in modes
            self.spdif_row.set_subtitle(_("Dolby Digital no disponible: instala el paquete libasound2-plugins y reinicia la sesión.")
                                        if missing else "")
            self.pass_row.set_active(bool(config.load().get("spdif_passthrough")))
            self.pass_row.set_sensitive(cur == "pcm")
        finally:
            self._spdif_updating = False

    def _spdif_changed(self, *_a):
        if self._spdif_updating:
            return
        k = self.spdif_row.get_selected()
        if not 0 <= k < len(self.spdif_modes):
            return
        mode = self.spdif_modes[k]
        ok, text = spdif.set_mode(self.card.index, mode, self.card)
        if ok and mode == "off":
            from .. import keeper
            GLib.timeout_add(800, lambda: (keeper.apply_outputs(self.card, config.load()), False)[1])
        self.app.toast(_("Salida óptica: {t}").format(t=text) if ok else text)
        GLib.timeout_add(900, lambda: (self._refresh_spdif(), self.app.refresh_status(), False)[2])

    def _pass_changed(self, *_a):
        if self._spdif_updating:
            return
        ok, text = spdif.set_passthrough(self.card.index, self.pass_row.get_active())
        if not ok:
            self.app.toast(_("No se pudo cambiar el paso directo: {e}").format(e=text or "?"))

    def refresh(self):
        super().refresh()
        self._refresh_spdif()


class Efectos(Page):
    icon = "starred-symbolic"
    title = _("Efectos")
    subtitle = _("Se procesan en el DSP de la tarjeta: no gastan CPU.")

    FX = [
        ("Surround", "Surround", _("Abre el sonido estéreo.")),
        ("Crystalizer", "Crystalizer", _("Devuelve brillo al audio comprimido.")),
        ("Dialog Plus", "Dialog Plus", _("Refuerza las voces.")),
        ("Smart Volume", "Smart Volume", _("Iguala el volumen entre escenas.")),
        ("X-Bass", "X-Bass", _("Refuerza los graves.")),
    ]

    def build(self):
        g = self.add(group(_("Procesado de efectos")))
        self.bind(SwitchRow(self.card, "Enable OutFX Playback Switch", _("Efectos activados"), _("Interruptor general de los efectos de salida")), g)
        for key, title, desc in self.FX:
            g = self.add(group(title, desc))
            self.bind(SwitchRow(self.card, f"FX: {key} Playback Switch", _("Activado")), g)
            self.bind(ScaleRow(self.card, f"FX: {key} Playback Volume", _("Intensidad"), fmt=raw), g)
            if key == "Smart Volume":
                self.bind(ComboRow(self.card, "FX: Smart Volume Setting", _("Modo"), labels=SVM_LABELS), g)
            if key == "X-Bass":
                self.bind(ScaleRow(self.card, "FX: X-Bass Crossover Playback Volume", _("Corte"), _("Valor del driver (unidad sin comprobar)"), raw), g)


class Ecualizador(Page):
    icon = "multimedia-volume-control-symbolic"
    title = _("Ecualizador")
    subtitle = _("10 bandas en el DSP de la tarjeta, de −24 a +24 dB (rango del driver).")
    # El driver no dice la frecuencia de cada banda; estas son las habituales de un
    # ecualizador de 10 bandas y están sin comprobar.
    FREQS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]

    def build(self):
        g = self.add(group(_("Ecualizador")))
        self.bind(SwitchRow(self.card, C.EQ_ON, _("Activado"), on_change=lambda *_a: self._show()), g)
        self.choices = []
        self.preset = plain_row(_("Preset"), "", combo_row, model=Gtk.StringList())
        self.preset.set_sensitive(self.card.has(C.EQ_PRESET))
        self.preset.connect("notify::selected", self._preset_changed)
        g.add(self.preset)
        flat = Gtk.Button(label=_("Poner a 0 dB"), valign=Gtk.Align.CENTER)
        flat.connect("clicked", self._flat)
        self.preset.add_suffix(flat)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=["card", "eq-box"])
        self.curve = Curve(self.FREQS)
        box.append(self.curve)
        bands = Gtk.Box(homogeneous=True, margin_start=GUTTER)
        self.bands = []
        for i, f in enumerate(self.FREQS):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            val = Gtk.Label(css_classes=["value-label", "caption"])
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, -12, 12, 1)
            sc.set_inverted(True)
            sc.set_draw_value(False)
            sc.set_round_digits(0)      # el driver va de 1 en 1 dB
            sc.add_mark(0, Gtk.PositionType.RIGHT, None)
            sc.set_margin_end(10)       # la marca descentra la barra: así queda bajo su punto de la curva
            sc.set_size_request(-1, 200)
            sc.set_sensitive(self.card.has(C.EQ_BANDS[i]))
            sc.update_property([Gtk.AccessibleProperty.LABEL], [f + " Hz"])
            col.append(val)
            col.append(sc)
            col.append(Gtk.Label(label=f, css_classes=["dim-label", "caption"]))
            bands.append(col)
            self.bands.append((sc, val))
            sc.connect("value-changed", self._band_changed, i)
        box.append(bands)
        g = self.add(group(_("Curva y bandas")))
        g.add(box)
        self.add(Adw.PreferencesGroup(description="\n".join((
            _("Valores en dB. Si mueves una banda con un preset puesto, la curva pasa a ser tuya y partes de esos valores."),
            _("La escala llega a 12 dB; si pones una banda en 12, se amplía a 24."),
            _("Frecuencias de las bandas: las habituales, sin comprobar (el driver no las indica).")))))
        self._upd = False
        self._fit_timer = 0

    def _band_changed(self, sc, i):
        if self._upd:
            return
        if not self.card.set_eq_band(i, int(round(sc.get_value()))):
            self.app.toast(_("La tarjeta no ha aceptado el cambio."))
        self._show(fit=False)
        # La escala no cambia mientras se arrastra: la barra se movería bajo el ratón.
        if self._fit_timer:
            GLib.source_remove(self._fit_timer)
        self._fit_timer = GLib.timeout_add(400, self._fit)

    def _preset_changed(self, *_a):
        k = self.preset.get_selected()
        if self._upd or k >= len(self.choices) or not self.choices[k][0]:
            return
        kind, name, _text = self.choices[k]
        try:
            ok = profiles.apply_eq(self.card, name) if kind == "profile" else self.card.set(C.EQ_PRESET, name)
        except (OSError, ValueError):
            ok = False
        if not ok:
            self.app.toast(_("La tarjeta no ha aceptado el cambio."))
        # Fuera de este aviso: _show puede cambiar la lista que se está usando.
        GLib.idle_add(lambda: (self._show(), False)[1])

    def _show_preset(self):
        """Marca la opción que suena: la del perfil si trae curva, Flat si no hay
        ninguna, o «Personalizado» si se han movido las bandas."""
        choices = profiles.eq_choices(self.card)
        found = profiles.eq_choice(self.card, choices)
        if found is None:
            choices.append(("", "", _("Personalizado")))
            found = ("", "")
        if choices != self.choices:
            self.choices = choices
            self.preset.set_model(Gtk.StringList.new([text for _k, _n, text in choices]))
        self.preset.set_selected([c[:2] for c in choices].index(found))

    def refresh_profiles(self):
        """La ventana lo llama si cambia el perfil, también desde la bandeja."""
        if not self._fit_timer and not any(sc.get_state_flags() & Gtk.StateFlags.ACTIVE for sc, _val in self.bands):
            self.refresh()

    def _fit(self):
        if any(sc.get_state_flags() & Gtk.StateFlags.ACTIVE for sc, _val in self.bands):
            return True
        self._fit_timer = 0
        self._show()
        return False

    def _flat(self, *_a):
        if not self.card.set(C.EQ_PRESET, "Flat"):   # quita la curva del preset y pone las bandas a 0
            self.app.toast(_("La tarjeta no ha aceptado el cambio."))
        self.refresh()

    def _show(self, fit=True):
        """Pone la curva y las barras como están en la tarjeta."""
        curve = self.card.eq_curve()
        limit = self.curve.limit
        if fit:
            limit = 24 if max(abs(v) for v in curve) >= 12 else 12
        self._upd = True
        for (sc, val), v in zip(self.bands, curve):
            sc.set_range(-limit, limit)
            sc.set_value(v)
            val.set_label(db_text(v))
        self._show_preset()
        self._upd = False
        self.curve.show(curve, limit)
        self.curve.set_opacity(1 if self.card.get(C.EQ_ON, False) else 0.4)

    def refresh(self):
        super().refresh()
        self._show()


MIC_ICONS = ("audio-input-microphone-symbolic", "microphone-sensitivity-muted-symbolic")
SPEAKER_ICONS = ("audio-volume-high-symbolic", "audio-volume-muted-symbolic")


class Microfono(Live, Page):
    icon = "audio-input-microphone-symbolic"
    title = _("Micrófono")
    subtitle = _("Entrada, ganancia y efectos de voz de la tarjeta.")

    def build(self):
        g = self.add(group(_("Entrada")))
        self.bind(ComboRow(self.card, "Input Source", _("Fuente"), "Input Source", INPUT_LABELS), g)
        self.bind(ComboRow(self.card, C.MIC_BOOST, _("Ganancia del micrófono"), _("Mic Boost")), g)
        row = Adw.ActionRow(title=_("Volumen del micrófono"), subtitle=_("El mismo que en el Mezclador"))
        self.vol = Volume(MIC_ICONS, width=260)
        self.vol.add_to(row)
        g.add(row)
        self.start_live()
        g = self.add(group(_("Grabar lo que suena")))
        self.bind(SwitchRow(self.card, C.WHAT_U_HEAR, _("Activado"), _("What U Hear")), g)
        self.bind(ScaleRow(self.card, "What U Hear Capture Volume", _("Volumen"), _("Nivel con el que se graba"),
                           fmt=pct), g)
        self.voice_group = g = self.add(group(_("Efectos de voz"), experimental=True))
        self.bind(SwitchRow(self.card, "Enable InFX Capture Switch", _("Efectos de entrada activados")), g)
        self.bind(SwitchRow(self.card, "FX: Noise Reduction Capture Switch", _("Reducción de ruido"), _("Noise Reduction")), g)
        self.bind(SwitchRow(self.card, "FX: Voice Focus Capture Switch", _("Enfoque de voz"), _("Voice Focus")), g)
        self.bind(ScaleRow(self.card, "Wedge Angle Capture Volume", _("Ángulo del enfoque"), _("Wedge Angle"), lambda v, ci: f"{v}°"), g)
        self.bind(SwitchRow(self.card, "FX: Mic SVM Capture Switch", _("Volumen inteligente del micro"), _("Mic SVM")), g)
        self.bind(ScaleRow(self.card, "SVM Level Capture Volume", _("Nivel"), _("SVM Level"), raw), g)
        # En el driver es una lista de 14 voces, no un interruptor, aunque el
        # nombre acabe en «Switch» (ca0132.c, ca0132_voicefx_info).
        self.bind(ComboRow(self.card, "VoiceFX Capture Switch", _("Cambio de voz"), _("VoiceFX"),
                           VOICEFX_LABELS), g)
        self._build_test()

    def live_busy(self):
        return self.vol.busy()

    def live_read(self):
        node = self.app.status.pw.source_id
        return node, pipewire.get_volume(node)

    def live_show(self, data, started):
        node, (volume, muted) = data
        self.vol.show(node, volume, muted, started)

    def refresh(self):
        super().refresh()
        self.live_now()
        text = _("Los perfiles no los cambian: siguen como los dejes.")
        if self.app.status.power_save:
            text += " " + _("El ahorro de energía del audio está encendido y la voz puede sonar metálica: "
                            "apágalo en Primer arranque.")
        self.voice_group.set_description(text)

    def _build_test(self):
        from .. import mictest
        g = self.add(group(_("Probar el micrófono"),
                           _("Graba {n} segundos de la AE-5 y los reproduce por su salida, para oír cómo queda "
                             "tu voz con los efectos de arriba. La grabación no se guarda.").format(n=mictest.SECONDS)))
        self.test_row = Adw.ActionRow(title=_("Grabar y escuchar"), subtitle=_("Habla al pulsar."))
        self.test_btn = Gtk.Button(label=_("Probar"), valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        self.test_btn.connect("clicked", self._test)
        self.test_row.add_suffix(self.test_btn)
        if not mictest.available():
            self.test_btn.set_sensitive(False)
            self.test_row.set_subtitle(_("Hacen falta pw-record y pw-play (vienen con PipeWire)."))
        g.add(self.test_row)

    def _test(self, *_a):
        from .. import mictest
        texts = {"record": _("Grabando… habla ahora."), "play": _("Reproduciendo lo grabado…"),
                 "done": _("Hecho. Cambia un efecto y vuelve a probar.")}

        def phase(ph):
            def ui():
                if ph.startswith("error:"):
                    self.test_row.set_subtitle(_("No se pudo hacer la prueba: {err}").format(err=ph[6:]))
                else:
                    self.test_row.set_subtitle(texts.get(ph, ph))
                if ph == "done" or ph.startswith("error:"):
                    self.test_btn.set_sensitive(True)
                return False
            GLib.idle_add(ui)

        if not self.card.ok:
            return
        self.test_btn.set_sensitive(False)
        threading.Thread(target=mictest.run, args=(self.card.index, phase), daemon=True).start()


# Cómo se pinta un perfil según App.profile_mark() y App.soft_mark().
MARK_CSS = {"on": ["active-profile"], "modified": ["modified-profile"], "": []}
THEME_ICONS = {"games": "input-gaming-symbolic", "music": "audio-x-generic-symbolic",
               "movies": "video-x-generic-symbolic", "user": "avatar-default-symbolic"}


class Perfiles(Page):
    icon = "view-grid-symbolic"
    title = _("Perfiles")
    subtitle = _("Guarda y recupera de golpe efectos, ecualizador, entrada del micrófono y ajustes de auriculares (los efectos de voz y la ganancia del micrófono no). Pulsa uno para ponerlo.")
    COLUMNS = 3

    def build(self):
        g = self.add(Adw.PreferencesGroup())
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        g.add(self.box)

    def refresh(self):
        self.refresh_profiles()

    def refresh_profiles(self):
        clear(self.box)
        for theme, title, items in profiles.by_theme():
            head = Gtk.Box(spacing=10, css_classes=["section-head"])
            head.append(Gtk.Image(icon_name=THEME_ICONS[theme], css_classes=["section-icon"]))
            head.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
            self.box.append(head)
            grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
            cards = [self._profile_card(name, note, self.app.profile_mark(name)) for name, note in items]
            if theme == "user":
                cards += [self._action_card("+ " + _("Nuevo perfil"), _("Guardar lo actual como perfil nuevo"), self._new),
                          self._action_card(_("Importar un perfil…"), _("Archivo .json exportado desde AE-5 Control"),
                                            self._import)]
            for i, c in enumerate(cards):
                grid.attach(c, i % self.COLUMNS, i // self.COLUMNS, 1, 1)
            for i in range(len(cards), self.COLUMNS):   # huecos, para que las tarjetas midan siempre lo mismo
                grid.attach(Gtk.Box(), i, 0, 1, 1)
            self.box.append(grid)

    @staticmethod
    def _card_button(title, note, callback):
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        texts.append(Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["profile-name"]))
        if note:
            texts.append(Gtk.Label(label=note, xalign=0, wrap=True, css_classes=["profile-note", "caption"]))
        b = Gtk.Button(child=texts, hexpand=True, css_classes=["flat", "profile-button"])
        b.connect("clicked", callback)
        return b

    def _profile_card(self, name, note, mark):
        card = Gtk.Box(css_classes=["card", "profile-card"] + MARK_CSS[mark])
        note = {"on": _("Activo"), "modified": _("Modificado")}.get(mark, note)
        card.append(self._card_button(name, note, lambda _b: self.app.apply_profile(name)))
        pop = Gtk.Popover(css_classes=["menu"], has_arrow=False)
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for label, action, css in ((_("Guardar aquí lo actual"), self._overwrite, []),
                                   (_("Exportar…"), self._export, []),
                                   (_("Borrar"), self._delete, ["delete-button"])):
            b = Gtk.Button(child=Gtk.Label(label=label, xalign=0), css_classes=["flat", "menu-button"] + css)
            b.connect("clicked", lambda _b, a=action: (pop.popdown(), a(name)))
            menu.append(b)
        pop.set_child(menu)
        card.append(Gtk.MenuButton(icon_name="view-more-symbolic", popover=pop, valign=Gtk.Align.CENTER,
                                   tooltip_text=_("Guardar, exportar o borrar"), css_classes=["flat"]))
        return card

    def _action_card(self, title, note, callback):
        card = Gtk.Box(css_classes=["profile-card", "profile-new"])
        card.append(self._card_button(title, note, callback))
        return card

    def _new(self, *_a):
        entry = Gtk.Entry(placeholder_text=_("Nombre (p. ej. Juegos, Música, Cine)"), activates_default=True)
        dlg = Adw.AlertDialog(heading=_("Nuevo perfil"), body=_("Guarda los valores que tienes puestos ahora."),
                              extra_child=entry, default_response="ok", close_response="cancel")
        dlg.add_response("cancel", _("Cancelar"))
        dlg.add_response("ok", _("Guardar"))
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_response_enabled("ok", False)
        entry.connect("changed", lambda *_e: dlg.set_response_enabled("ok", bool(entry.get_text().strip())))
        dlg.connect("response", lambda _d, r: self._save(entry.get_text().strip()) if r == "ok" else None)
        dlg.present(self.app.win)
        entry.grab_focus()

    def _save(self, name):
        if profiles.exists(name):
            self.app.confirm(_("Ya hay un perfil «{name}»").format(name=name),
                             _("Se cambiará por los valores actuales."), _("Reemplazar"), lambda: self._store(name))
        else:
            self._store(name)

    def _store(self, name):
        try:
            profiles.save(self.card, name)
        except OSError as e:
            self.app.toast(_("No se pudo guardar el perfil: {e}").format(e=e.strerror or e))
            return
        cfg = config.load()
        cfg["active_profile"] = name
        config.save(cfg)
        self.app.toast(_("Perfil «{name}» guardado.").format(name=name))
        self.app.refresh_all()

    def _overwrite(self, name):
        self.app.confirm(_("¿Guardar en «{name}» lo que tienes puesto ahora?").format(name=name),
                         _("Los valores que tenía el perfil se pierden."), _("Reemplazar"), lambda: self._store(name))

    def _import(self, *_a):
        dlg = Gtk.FileDialog(title=_("Importar perfil"))
        dlg.open(self.app.win, None, self._import_done)

    def _import_done(self, dlg, res):
        try:
            f = dlg.open_finish(res)
        except GLib.Error:
            return
        from pathlib import Path
        try:
            if not f.get_path():
                raise OSError(_("elige un archivo que esté en este ordenador"))
            name = profiles.import_file(Path(f.get_path()))
            self.app.toast(_("Perfil «{name}» importado.").format(name=name))
        except (OSError, ValueError) as e:
            self.app.toast(_("No se pudo importar: {e}").format(e=e))
        self.app.refresh_all()

    def _export(self, name):
        dlg = Gtk.FileDialog(title=_("Exportar perfil"), initial_name=f"{name}.json")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            from pathlib import Path
            try:
                if not f.get_path():
                    raise OSError(_("elige una carpeta de este ordenador"))
                profiles.export(name, Path(f.get_path()))
            except OSError as e:
                self.app.toast(_("No se pudo exportar: {e}").format(e=e))
                return
            self.app.toast(_("Perfil exportado."))
        dlg.save(self.app.win, None, done)

    def _delete(self, name):
        def do():
            profiles.delete(name)
            self.app.toast(_("Perfil «{name}» borrado.").format(name=name))
            self.app.refresh_all()
        self.app.confirm(_("¿Borrar el perfil «{name}»?").format(name=name), _("No se puede deshacer."),
                         _("Borrar"), do)


class Ajustes(Page):
    icon = "emblem-system-symbolic"
    title = _("Ajustes")
    subtitle = _("Arranque, icono de la bandeja e idioma del programa.")

    def build(self):
        self._build_startup()
        self._build_language()

    def refresh(self):
        self._refresh_startup()

    def _build_startup(self):
        g = self.add(group(_("Inicio con el sistema"),
                           _("Al iniciar sesión, el guardián carga tus opciones de sonido y pone el icono en la bandeja.")))
        self.autostart = Adw.SwitchRow(title=_("Iniciar con el sistema"),
                                       subtitle=_("Guardián en segundo plano: mantiene la salida de auriculares"))
        self.autostart.connect("notify::active", self._autostart_changed)
        g.add(self.autostart)
        self.tray_row = Adw.SwitchRow(title=_("Icono en la bandeja del sistema"),
                                      subtitle=_("En Ubuntu lo muestra la extensión «Ubuntu AppIndicators»"))
        self.tray_row.connect("notify::active", self._tray_changed)
        g.add(self.tray_row)
        self.startup_model = Gtk.StringList()
        self.window_row = combo_row(title=_("Al iniciar sesión, mostrar"),
                                       model=Gtk.StringList.new([_("Solo el icono en la bandeja"),
                                                                 _("La ventana del programa")]))
        self.window_row.connect("notify::selected", self._window_changed)
        g.add(self.window_row)
        self.startup_row = combo_row(title=_("Al iniciar sesión, cargar"), model=self.startup_model)
        self.startup_row.connect("notify::selected", self._startup_changed)
        g.add(self.startup_row)
        self.startup_values = []
        self._st_upd = False

    def _build_language(self):
        g = self.add(group(_("Programa")))
        self.lang_values = ["auto"] + list(i18n.LANGS)
        labels = [_("Automático")] + list(i18n.LANGS.values())
        self.lang_row = combo_row(title=_("Idioma de la interfaz"),
                                     subtitle=_("Se aplica al volver a abrir el programa"),
                                     model=Gtk.StringList.new(labels))
        cur = config.load().get("language", "auto")
        self.lang_row.set_selected(self.lang_values.index(cur) if cur in self.lang_values else 0)
        self.lang_row.connect("notify::selected", self._language_changed)
        g.add(self.lang_row)

    def _language_changed(self, *_args):
        k = self.lang_row.get_selected()
        if not 0 <= k < len(self.lang_values):
            return
        cfg = config.load()
        cfg["language"] = self.lang_values[k]
        config.save(cfg)
        if system.KEEPER_AUTOSTART.exists():
            self._restart_keeper()   # el menú de la bandeja cambia de idioma ya
        self.app.toast(_("Idioma guardado. Cierra y vuelve a abrir AE-5 Control para verlo."))

    def _restart_keeper(self):
        from .. import keeper
        if keeper.stop():
            fixes.start_keeper_now()

    def _autostart_changed(self, *_a):
        if self._st_upd:
            return
        fx = fixes.Keeper(self.card, self.app.status)
        ok, msg = fx.apply() if self.autostart.get_active() else fx.undo()
        fixes.record(fx.id, self.autostart.get_active() and ok)
        self.app.toast(msg)
        self.app.refresh_all()

    def _tray_changed(self, *_a):
        if self._st_upd:
            return
        cfg = config.load()
        cfg["tray"] = self.tray_row.get_active()
        config.save(cfg)
        if system.KEEPER_AUTOSTART.exists():
            self._restart_keeper()

    def _window_changed(self, *_a):
        if self._st_upd:
            return
        cfg = config.load()
        cfg["startup_window"] = self.window_row.get_selected() == 1
        config.save(cfg)

    def _startup_changed(self, *_a):
        if self._st_upd:
            return
        k = self.startup_row.get_selected()
        if 0 <= k < len(self.startup_values):
            cfg = config.load()
            cfg["startup_load"] = self.startup_values[k]
            config.save(cfg)

    def _refresh_startup(self):
        self._st_upd = True
        cfg = config.load()
        on = system.KEEPER_AUTOSTART.exists()
        self.autostart.set_active(on)
        self.tray_row.set_active(bool(cfg.get("tray", True)))
        self.window_row.set_selected(1 if cfg.get("startup_window") else 0)
        self.startup_values = ["none", "last"] + [f"profile:{n}" for n in profiles.list_profiles()]
        labels = [_("No cambiar nada"), _("Lo último que dejé")] + [_("Perfil «{name}»").format(name=n) for n in profiles.list_profiles()]
        self.startup_model.splice(0, self.startup_model.get_n_items(), labels)
        cur = cfg.get("startup_load", "last")
        self.startup_row.set_selected(self.startup_values.index(cur) if cur in self.startup_values else 1)
        for row in (self.tray_row, self.window_row, self.startup_row):   # después de splice, que la reactiva
            row.set_sensitive(on)
        self._st_upd = False


class Diagnostico(Page):
    icon = "dialog-information-symbolic"
    title = _("Diagnóstico")
    subtitle = _("Qué ve el sistema y qué ha cambiado el programa. Todo se puede deshacer.")

    JACKS = {C.HP_JACK: _("Auriculares (detrás, junto al micrófono)"), "Mic Jack": _("Micrófono (detrás)"),
             "Line Out Front Jack": _("Altavoces (detrás)"), "Line Out CLFE Jack": _("Central y subgrave (detrás)")}

    def build(self):
        g = group(_("Tomas de la AE-5"), _("Lo que detecta la tarjeta en cada toma. En la de altavoces traseros, "
                                           "la entrada de línea y la óptica no puede saberlo."))
        self.jacks = {}
        for name, _plugged in self.card.jacks():
            row = Adw.ActionRow(title=self.JACKS[name], subtitle=name)
            self.jacks[name] = Gtk.Label()
            row.add_suffix(self.jacks[name])
            g.add(row)
        if self.jacks:
            row = Adw.ActionRow(title=_("Frontal de la torre"), subtitle=_("No funciona con el driver actual"))
            row.add_suffix(Gtk.Label(label=_("no disponible"), css_classes=["dim-label"]))
            g.add(row)
            self.add(g)
            GLib.timeout_add_seconds(1, self._jack_tick)
        self.state_group = self.add(group(_("Estado")))
        self.state_rows = []
        self.fix_group = self.add(group(_("Cambios del programa"), _("Arreglos del asistente que están aplicados.")))
        self.fix_rows = []
        self.users_group = self.add(group(
            _("Otros programas"),
            _("Programas que usan la AE-5 por ALSA directamente, saltándose PipeWire.")))
        self.users_rows = []
        g = self.add(group(_("Herramientas")))
        row = Adw.ActionRow(title=_("Copiar informe"), subtitle=_("Para pegarlo cuando pidas ayuda"))
        b = Gtk.Button(label=_("Copiar"), valign=Gtk.Align.CENTER)
        b.connect("clicked", self._copy)
        row.add_suffix(b)
        g.add(row)
        row = Adw.ActionRow(title=_("Asistente de primer arranque"), subtitle=_("Revisa el sistema y propone los arreglos"))
        b = Gtk.Button(label=_("Abrir"), valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        b.connect("clicked", lambda *_a: self.app.show_page("asistente"))
        row.add_suffix(b)
        g.add(row)

    def _jack_tick(self):
        if self.widget.get_mapped():
            self._refresh_jacks()
        return True

    def _refresh_jacks(self):
        for name, plugged in self.card.jacks():
            label = self.jacks.get(name)
            if label:
                label.set_label("✓ " + _("enchufado") if plugged else _("nada enchufado"))
                label.set_css_classes(["jack-on"] if plugged else ["dim-label"])

    def _copy(self, *_a):
        self.app.win.get_clipboard().set(self.app.status.report())
        self.app.toast(_("Informe copiado."))

    def refresh(self):
        self._refresh_jacks()
        st = self.app.status
        for r in self.state_rows:
            self.state_group.remove(r)
        self.state_rows = []
        info = self.card.info or {}
        data = [
            ("Kernel", st.kernel),
            (_("Tarjeta"), "ALSA {} · {}".format(info.get("index", "?"), f"Creative Sound BlasterX {system.card_model()}" if info else _("no encontrada"))),
            (_("Subsistema PCI"), st.subsystem or "?"),
            (_("Modelo AE-5"), (_("activo") if st.ae5_model else _("NO activo")) + (_(" · forzado") if st.model_forced else _(" · sin forzar"))),
            ("Firmware", st.firmware or _("no encontrado")),
            ("PipeWire", "{} · {}".format(st.pw.sink_name or "-", ", ".join(st.pw.routes) or _("sin ruta"))),
            (_("Ahorro de energía del audio"), {None: _("sin datos"), 0: _("apagado")}.get(st.power_save, _("encendido"))),
            (_("Empaquetado"), system.packaging()),
        ]
        for k, v in data:
            r = plain_row(title=k, subtitle=v, subtitle_selectable=True)
            self.state_group.add(r)
            self.state_rows.append(r)
        for g, t in st.problems():
            r = Adw.ActionRow(title=_("Error") if g == "error" else _("Aviso"), subtitle=t)
            r.add_prefix(Gtk.Image.new_from_icon_name("dialog-error-symbolic" if g == "error" else "dialog-warning-symbolic"))
            self.state_group.add(r)
            self.state_rows.append(r)

        for r in self.fix_rows:
            self.fix_group.remove(r)
        self.fix_rows = []
        applied = set(config.load().get("applied_fixes", []))
        for fx in fixes.build(self.card, st):
            if fx.id not in applied or fx.manual:
                continue
            r = Adw.ActionRow(title=fx.title, subtitle=fx.why)
            b = Gtk.Button(label=_("Deshacer"), valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, f=fx: self.app.undo_fix(f))
            r.add_suffix(b)
            self.fix_group.add(r)
            self.fix_rows.append(r)
        if not self.fix_rows:
            r = Adw.ActionRow(title=_("Ninguno"), subtitle=_("El programa no ha cambiado nada del sistema."))
            self.fix_group.add(r)
            self.fix_rows.append(r)
        self._refresh_users()

    def _refresh_users(self):
        from .. import alsa_users
        for r in self.users_rows:
            self.users_group.remove(r)
        self.users_rows = []

        def add(title, sub, warn=True):
            r = plain_row(title=title, subtitle=sub, subtitle_selectable=True)
            if warn:
                r.add_prefix(Gtk.Image.new_from_icon_name("dialog-warning-symbolic"))
            self.users_group.add(r)
            self.users_rows.append(r)

        if not self.card.ok:
            add(_("Sin datos"), _("No se encuentra la AE-5."), warn=False)
            return
        info = self.card.info or {}
        for coll, name in alsa_users.obs_alsa_sources(info.get("id"), self.card.index):
            add(_("OBS Studio: fuente «{name}» por ALSA").format(name=name),
                _("En la colección de escenas «{coll}». Si PipeWire usa la AE-5 a la vez, la fuente no puede abrirla "
                  "y OBS puede quedarse colgado al cerrar. Bórrala y añade en su lugar «Captura de entrada de audio "
                  "(PulseAudio)» con la AE-5; luego cierra OBS y vuelve a abrirlo.").format(coll=coll))
        for pid, comm, kind in alsa_users.direct_users(self.card.index):
            what = _("la grabación") if kind == "c" else _("la reproducción")
            add(_("«{prog}» usa la AE-5 directamente").format(prog=comm),
                _("Proceso {pid}: tiene abierta {what} de la tarjeta por ALSA, sin pasar por PipeWire. Mientras tanto, "
                  "otros programas pueden no poder usarla. Si el programa lo permite, elige en él PulseAudio o PipeWire.").format(
                    pid=pid, what=what))
        if not self.users_rows:
            sub = _("Ningún programa usa la AE-5 saltándose PipeWire.")
            if system.packaging() == "flatpak":
                sub = _("Desde el Flatpak solo se pueden revisar las escenas de OBS Studio, no los demás programas.")
            add(_("Ninguno"), sub, warn=False)


class Controles(Page):
    """Controles ALSA de las demás tarjetas, que no tienen páginas propias."""
    icon = "preferences-other-symbolic"
    title = _("Otras tarjetas")
    subtitle = _("Volúmenes e interruptores de las demás tarjetas, con los nombres que les da su driver. "
                 "La AE-5 tiene sus propias páginas.")

    def build(self):
        g = self.add(group(_("Tarjeta")))
        self.cards = []
        self.card_model = Gtk.StringList()
        self.card_row = combo_row(title=_("Tarjeta"), model=self.card_model)
        self.card_row.connect("notify::selected", self._card_changed)
        g.add(self.card_row)
        self.ctl_group = None
        self.current = None
        self._upd = False

    def _card_changed(self, *_a):
        if self._upd:
            return
        k = self.card_row.get_selected()
        if 0 <= k < len(self.cards):
            self._show(self.cards[k]["index"])

    def _show(self, index):
        from .. import alsa
        if self.ctl_group is not None:
            self.widget.remove(self.ctl_group)
        self.bound = []
        card = C.Card(index)
        self.current = index
        g = group(_("Controles"), "" if card.ok else card.error)
        self.ctl_group = g
        self.widget.add(g)
        ctls = card.mixer_controls()
        if card.ok and not ctls:
            g.add(Adw.ActionRow(title=_("Esta tarjeta no tiene controles que se puedan cambiar.")))
        for ci in ctls:
            if ci.type == alsa.TYPE_BOOLEAN:
                self.bind(SwitchRow(card, ci.name, ci.name), g)
            elif ci.type == alsa.TYPE_INTEGER:
                self.bind(ScaleRow(card, ci.name, ci.name, fmt=pct), g)
            else:
                self.bind(ComboRow(card, ci.name, ci.name), g)

    def refresh(self):
        self._upd = True
        self.cards = [c for c in system.list_cards() if not (self.card.ok and c["index"] == self.card.index)]
        self.card_model.splice(0, self.card_model.get_n_items(),
                               [f"{c['index']} · {c['name']}" for c in self.cards])
        want = self.current
        if want is None:
            # Por defecto, la tarjeta de la salida de sonido actual.
            nodes, default = pipewire.nodes("Audio/Sink")
            want = next((n.card for n in nodes if n.id == default and n.card is not None), None)
        idx = next((i for i, c in enumerate(self.cards) if c["index"] == want), 0)
        self.card_row.set_selected(idx)
        self._upd = False
        self.card_row.set_sensitive(bool(self.cards))
        self.card_row.set_subtitle("" if self.cards else _("No hay más tarjetas de sonido."))
        if self.cards:
            self._show(self.cards[idx]["index"])
        elif self.ctl_group is not None:
            self.widget.remove(self.ctl_group)
            self.ctl_group, self.current = None, None


class EfectosSoftware(Page):
    """Efectos por software (filter-chain de PipeWire) para las tarjetas sin DSP."""
    icon = "applications-multimedia-symbolic"
    title = _("Efectos por software")
    subtitle = _("Para las tarjetas que no son la AE-5 (USB, HDMI…). Se hacen con filtros de PipeWire: "
                 "se parecen a los de la AE-5, pero no son los mismos, y gastan algo de CPU.")

    def build(self):
        from .. import softfx
        self.fx = softfx
        self.s = softfx.settings()
        self._upd = False
        self._timer = 0
        g = self.add(group(_("Estado")))
        self.on_row = Adw.SwitchRow(use_markup=False, title=_("Efectos por software activados"))
        self.on_row.connect("notify::active", self._on_changed)
        g.add(self.on_row)

        g = self.add(group(_("Efectos")))
        self.scales = {}
        for key, title, sub, lo, hi, fmt in (
                ("bass", _("Graves"), _("Realce por debajo de 100 Hz (parecido a X-Bass)"), 0, 12, "db"),
                ("voice", _("Voces"), _("Realce en 2,5 kHz (parecido a Dialog Plus)"), 0, 9, "db"),
                ("clarity", _("Claridad"), _("Realce de agudos desde 8 kHz (no es el Crystalizer)"), 0, 9, "db"),
                ("width", _("Amplitud estéreo"), _("Abre el sonido estéreo (parecido a Surround)"), 0, 100, "pct")):
            self.scales[key] = self._scale_row(g, title, sub, lo, hi, fmt, key)
        self.lev_row = Adw.SwitchRow(title=_("Volumen igualado"),
                                     subtitle=_("Sube lo flojo y baja lo fuerte (parecido a Smart Volume)"))
        self.lev_row.connect("notify::active", self._lev_changed)
        g.add(self.lev_row)
        self.scales["leveler_level"] = self._scale_row(g, _("Nivel del volumen igualado"), "", 0, 100, "pct",
                                                       "leveler_level")

        g = self.add(group(_("Ecualizador"), _("10 bandas, de −12 a +12 dB.")))
        self.eq_row = Adw.SwitchRow(title=_("Activado"))
        self.eq_row.connect("notify::active", self._eq_on_changed)
        flat = Gtk.Button(label=_("Poner a 0 dB"), valign=Gtk.Align.CENTER)
        flat.connect("clicked", self._flat)
        self.eq_row.add_suffix(flat)
        g.add(self.eq_row)
        bands = Gtk.Box(spacing=6, homogeneous=True, css_classes=["card", "eq-box"])
        self.bands = []
        for i, f in enumerate(softfx.EQ_FREQS):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            val = Gtk.Label(css_classes=["value-label", "caption"])
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, -softfx.EQ_RANGE, softfx.EQ_RANGE, 0.5)
            sc.set_inverted(True)
            sc.set_draw_value(False)
            sc.set_size_request(-1, 200)
            sc.add_mark(0, Gtk.PositionType.RIGHT, None)
            col.append(val)
            col.append(sc)
            col.append(Gtk.Label(label=f"{f // 1000}k" if f >= 1000 else str(f), css_classes=["dim-label", "caption"]))
            bands.append(col)
            self.bands.append((sc, val))
            sc.connect("value-changed", self._band_changed, i, val)
        g2 = self.add(Adw.PreferencesGroup())
        g2.add(bands)

        self.pg = self.add(group(_("Perfiles de esta tarjeta")))
        self.p_entry = Adw.EntryRow(title=_("Nombre (p. ej. Juegos, Música, Cine)"))
        self.p_save = Gtk.Button(label=_("Guardar lo actual"), valign=Gtk.Align.CENTER,
                                 css_classes=["suggested-action"])
        self.p_save.connect("clicked", self._save_profile)
        self.p_entry.add_suffix(self.p_save)
        self.pg.add(self.p_entry)
        self.p_rows = []
        self.og = self.add(group(_("Perfiles de otras tarjetas"),
                                 _("Al activar uno, el sonido pasa a su tarjeta con esos efectos.")))
        self.o_rows = []

    def _profile_card(self):
        """(node.name, nombre visible) de la tarjeta a la que van los perfiles, o None."""
        return self.app.soft_card()

    def _save_profile(self, *_a):
        name = self.p_entry.get_text().strip()
        pc = self._profile_card()
        if not name:
            self.app.toast(_("Escribe un nombre para el perfil."))
            return
        if pc is None:
            self.app.toast(_("Elige antes la tarjeta en el botón de arriba."))
            return
        if profiles.soft_exists(name, pc[0]):
            self.app.confirm(_("Ya hay un perfil «{name}»").format(name=name),
                             _("Se cambiará por los valores actuales."), _("Reemplazar"),
                             lambda: self._store_profile(name, pc))
        else:
            self._store_profile(name, pc)

    def _store_profile(self, name, pc):
        try:
            profiles.soft_save(name, pc[0], pc[1], self.fx.settings())
        except OSError as e:
            self.app.toast(_("No se pudo guardar el perfil: {e}").format(e=e.strerror or e))
            return
        self.p_entry.set_text("")
        self.app.toast(_("Perfil «{name}» guardado para {card}.").format(name=name, card=pc[1]))
        self.app.refresh_all()

    def refresh_profiles(self):
        for r in self.p_rows:
            self.pg.remove(r)
        for r in self.o_rows:
            self.og.remove(r)
        pc = self._profile_card()
        self.pg.set_description(_("Se guardan para: {card}").format(card=GLib.markup_escape_text(pc[1])) if pc else
                                _("Elige otra tarjeta en el botón de arriba para crear sus perfiles."))
        self.p_entry.set_sensitive(pc is not None)
        mine = [profiles.soft_flat(*pc)] + profiles.soft_list(pc[0]) if pc else []
        others = [e for e in profiles.soft_list() if not pc or e["card"] != pc[0]]
        self.p_rows = [self._profile_row(e, {"on": _("En uso"), "modified": _("Modificado")}.get(self.app.soft_mark(e), "")) for e in mine]
        self.o_rows = [self._profile_row(e, e["label"], overwrite=False) for e in others]
        for r in self.p_rows:
            self.pg.add(r)
        for r in self.o_rows:
            self.og.add(r)
        self.og.set_visible(bool(others))

    def _profile_row(self, e, subtitle, overwrite=True):
        row = plain_row(title=e["name"], subtitle=subtitle)
        buttons = [(_("Activar"), lambda _b: self.app.apply_soft_profile(e), ["suggested-action"])]
        if overwrite and not e.get("flat"):
            buttons.append((_("Guardar aquí"), lambda _b: self._overwrite(e), []))
        for label, cb, css in buttons:
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, css_classes=css)
            b.connect("clicked", cb)
            row.add_suffix(b)
        if not e.get("flat"):
            row.add_suffix(delete_button(lambda: self.app.delete_soft_profile(e)))
        return row

    def _overwrite(self, e):
        self.app.confirm(_("¿Guardar en «{name}» lo que tienes puesto ahora?").format(name=e["name"]),
                         _("Los valores que tenía el perfil se pierden."), _("Reemplazar"), lambda: self._replace(e))

    def _replace(self, e):
        profiles.soft_save(e["name"], e["card"], e["label"], self.fx.settings())
        self.app.toast(_("Perfil «{name}» actualizado con los valores actuales.").format(name=e["name"]))
        self.app.refresh_all()

    def _scale_row(self, g, title, sub, lo, hi, fmt, key):
        row = Adw.ActionRow(title=title, subtitle=sub)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1 if fmt == "pct" else 0.5)
        sc.set_draw_value(False)
        sc.set_size_request(260, -1)
        sc.set_valign(Gtk.Align.CENTER)
        val = Gtk.Label(css_classes=["value-label"], width_chars=7, xalign=1)
        row.add_suffix(sc)
        row.add_suffix(val)
        g.add(row)
        sc.connect("value-changed", self._scale_changed, key, fmt, val)
        return sc, val, fmt, row

    @staticmethod
    def _fmt(v, fmt):
        return f"{round(v)} %" if fmt == "pct" else f"+{v:.1f} dB" if v > 0 else f"{v:.1f} dB"

    @staticmethod
    def _band_fmt(v):
        return f"{v:+.1f}" if v else "0"

    # ----- cambios -----
    def _changed(self):
        self.fx.save_settings(self.s)
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(120, self._apply)

    def _apply(self):
        self._timer = 0
        if self.fx.running_pid():
            self.fx.apply_live(self.s)
        return False

    def _scale_changed(self, sc, key, fmt, val):
        v = sc.get_value()
        val.set_label(self._fmt(v, fmt))
        if self._upd:
            return
        self.s[key] = v / 100 if key == "width" else (int(v) if key == "leveler_level" else v)
        self._changed()

    def _band_changed(self, sc, i, val):
        v = sc.get_value()
        val.set_label(self._band_fmt(v))
        if self._upd:
            return
        self.s["eq"][i] = v
        self._changed()

    def _flat(self, *_a):
        for sc, _v in self.bands:
            sc.set_value(0)

    def _lev_changed(self, *_a):
        self.scales["leveler_level"][3].set_sensitive(self.lev_row.get_active())
        if self._upd:
            return
        self.s["leveler"] = self.lev_row.get_active()
        self._changed()

    def _eq_on_changed(self, *_a):
        if self._upd:
            return
        self.s["eq_on"] = self.eq_row.get_active()
        self._changed()

    def _on_changed(self, *_a):
        if self._upd:
            return
        ok, err = self.fx.set_enabled(self.on_row.get_active(), self.card.index if self.card.ok else None)
        if not ok and self.on_row.get_active() and err:
            self.app.toast(_("No se pudieron poner los efectos: {e}").format(e=err))
        self.app.refresh_all()

    def refresh(self):
        self.s = self.fx.settings()
        self._upd = True
        self.on_row.set_active(bool(self.s["enabled"]))
        cur = self.fx.current_output()
        if cur is None:
            sub = _("PipeWire no muestra ninguna salida.")
        elif self.card.ok and cur.card == self.card.index:
            sub = _("La salida es ahora la AE-5, que usa sus propios efectos (páginas Efectos y Ecualizador). "
                    "Estos se aplican cuando eliges otra tarjeta en el botón de arriba.")
        elif self.s["enabled"] and self.fx.running_pid():
            sub = _("Se aplican a: {name}").format(name=cur.description)
        else:
            sub = _("Se aplicarán a: {name}").format(name=cur.description)
        self.on_row.set_subtitle(sub)
        for key, (sc, val, fmt, _row) in self.scales.items():
            v = self.s[key] * 100 if key == "width" else self.s[key]
            sc.set_value(v)
            val.set_label(self._fmt(v, fmt))
        self.lev_row.set_active(bool(self.s["leveler"]))
        self.scales["leveler_level"][3].set_sensitive(bool(self.s["leveler"]))
        self.eq_row.set_active(bool(self.s.get("eq_on", True)))
        for (sc, val), v in zip(self.bands, self.s["eq"]):
            sc.set_value(v)
            val.set_label(self._band_fmt(v))
        self._upd = False
        self.refresh_profiles()
