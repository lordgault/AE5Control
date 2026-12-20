# SPDX-License-Identifier: GPL-3.0-or-later
"""Las siete páginas del programa."""

from gi.repository import Adw, Gtk, Gio, GLib

from .. import card as C, config, pipewire, profiles, fixes, system
from .widgets import SwitchRow, ComboRow, ScaleRow, group, untested_tag

GAIN_LABELS = {"Low (16-31 Ohms)": "Baja (16-31 Ω)", "Medium (32-149 Ohms)": "Media (32-149 Ω)",
               "High (150-600 Ohms)": "Alta (150-600 Ω)"}
FILTER_LABELS = {"Slow Roll Off": "Caída lenta (Slow Roll Off)", "Minimum Phase": "Fase mínima (Minimum Phase)",
                 "Fast Roll Off": "Caída rápida (Fast Roll Off)"}
OUTPUT_LABELS = {"Speakers": "Altavoces", "Headphone": "Auriculares"}
INPUT_LABELS = {"Microphone": "Micrófono (trasero)", "Line In": "Entrada de línea",
                "Front Microphone": "Micrófono frontal (no funciona con el driver actual)"}
SVM_LABELS = {"Normal": "Normal", "Loud": "Alto (Loud)", "Night": "Noche (Night)"}


def pct(v, ci):
    span = (ci.max - ci.min) or 1
    return f"{round(100 * (v - ci.min) / span)} %"


def raw(v, ci):
    return str(v)


class Page:
    icon = ""
    title = ""
    subtitle = ""

    def __init__(self, app):
        self.app = app
        self.card = app.card
        self.bound = []
        self.widget = Adw.PreferencesPage()
        head = Adw.PreferencesGroup()
        box = Gtk.Box(spacing=14)
        ic = Gtk.Image.new_from_icon_name(self.icon)
        ic.set_pixel_size(22)
        ic_bin = Gtk.Box(css_classes=["page-icon"], valign=Gtk.Align.CENTER)
        ic_bin.append(ic)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        texts.append(Gtk.Label(label=self.title, xalign=0, css_classes=["title-1"]))
        texts.append(Gtk.Label(label=self.subtitle, xalign=0, wrap=True, css_classes=["dim-label"]))
        box.append(ic_bin)
        box.append(texts)
        head.add(box)
        self.widget.add(head)
        self.build()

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


class Inicio(Page):
    icon = "go-home-symbolic"
    title = "Inicio"
    subtitle = "Estado de la tarjeta, volumen y perfiles rápidos."

    def build(self):
        self.hero_group = self.add(Adw.PreferencesGroup())
        self.hero = Gtk.Box(spacing=16, css_classes=["card", "hero"])
        self.hero_icon = Gtk.Image(pixel_size=30, css_classes=["hero-icon"])
        hb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.hero_title = Gtk.Label(xalign=0, css_classes=["title-3"])
        self.hero_text = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        hb.append(self.hero_title)
        hb.append(self.hero_text)
        btn = Gtk.Button(label="Comprobar ahora", valign=Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: self.app.refresh_all())
        self.hero.append(self.hero_icon)
        self.hero.append(hb)
        self.hero.append(btn)
        self.hero_group.add(self.hero)

        tiles = self.add(Adw.PreferencesGroup())
        self.grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
        self.tiles = {}
        for i, key in enumerate(("Modelo del driver", "Firmware / DSP", "Canal «Front»", "Ajustes de salida")):
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "tile"])
            t.append(Gtk.Label(label=key, xalign=0, css_classes=["dim-label", "caption"]))
            v = Gtk.Label(xalign=0, css_classes=["tile-value"])
            d = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
            t.append(v)
            t.append(d)
            self.grid.attach(t, i, 0, 1, 1)
            self.tiles[key] = (t, v, d)
        tiles.add(self.grid)

        vol = self.add(group("Volumen", "Volumen de PipeWire de la AE-5."))
        self.out_row = Adw.ActionRow(title="Salida")
        self.out_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.out_scale.set_draw_value(False)
        self.out_scale.set_size_request(300, -1)
        self.out_val = Gtk.Label(css_classes=["value-label"], width_chars=6, xalign=1)
        self.out_row.add_suffix(self.out_scale)
        self.out_row.add_suffix(self.out_val)
        self.in_row = Adw.ActionRow(title="Entrada")
        self.in_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.in_scale.set_draw_value(False)
        self.in_scale.set_size_request(300, -1)
        self.in_val = Gtk.Label(css_classes=["value-label"], width_chars=6, xalign=1)
        self.in_row.add_suffix(self.in_scale)
        self.in_row.add_suffix(self.in_val)
        vol.add(self.out_row)
        vol.add(self.in_row)
        self._vol_updating = False
        self.out_scale.connect("value-changed", self._vol_changed, "sink")
        self.in_scale.connect("value-changed", self._vol_changed, "source")

        self.prof_group = self.add(group("Perfiles rápidos", "Cada perfil guarda efectos, ecualizador, micrófono y ajustes de auriculares."))
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, column_spacing=8, row_spacing=8)
        self.prof_group.add(self.flow)

    def _vol_changed(self, scale, which):
        v = int(scale.get_value())
        (self.out_val if which == "sink" else self.in_val).set_label(f"{v} %")
        if self._vol_updating:
            return
        st = self.app.status
        node = st.pw.sink_id if which == "sink" else st.pw.source_id
        pipewire.set_volume(node, v / 100)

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
            self.hero_title.set_label("Hay algo que impide que suene bien")
            self.hero_text.set_label("\n".join(errors))
        elif warns:
            self.hero.add_css_class("hero-warn")
            self.hero_icon.set_from_icon_name("dialog-warning-symbolic")
            self.hero_title.set_label("Suena, con avisos")
            self.hero_text.set_label("\n".join(warns))
        else:
            self.hero.add_css_class("hero-ok")
            self.hero_icon.set_from_icon_name("audio-volume-high-symbolic")
            self.hero_title.set_label("Todo en orden")
            self.hero_text.set_label("La tarjeta está reconocida como AE-5, la salida es la correcta y «Front» está activado.")

        def tile(key, good, value, detail):
            t, v, d = self.tiles[key]
            v.set_label(value)
            d.set_label(detail)
            for c in ("good", "bad"):
                v.remove_css_class(c)
            v.add_css_class("good" if good else "bad")

        tile("Modelo del driver", st.ae5_model, "AE-5 ✓" if st.ae5_model else "No es AE-5 ✗",
             "Controles «AE-5: …» presentes" if st.ae5_model else f"Subsistema {st.subsystem or '?'}")
        tile("Firmware / DSP", bool(st.firmware), (st.firmware or "No encontrado"), "linux-firmware")
        tile("Canal «Front»", st.front_on, "Activado ✓" if st.front_on else "Silenciado ✗", "Por él sale la toma trasera")
        ok_out = st.auto_detect
        tile("Ajustes de salida", ok_out, ("Aplicados ✓" if ok_out else "Restablecidos ✗"),
             f"Output Select: {OUTPUT_LABELS.get(st.output_select, st.output_select or '?')}")

        self._vol_updating = True
        v, _ = pipewire.get_volume(st.pw.sink_id)
        self.out_row.set_subtitle(st.pw.sink_name or "PipeWire no muestra la salida")
        self.out_scale.set_sensitive(v is not None)
        if v is not None:
            self.out_scale.set_value(round(v * 100))
        v, _ = pipewire.get_volume(st.pw.source_id)
        self.in_row.set_subtitle(st.pw.source_name or "PipeWire no muestra la entrada")
        self.in_scale.set_sensitive(v is not None)
        if v is not None:
            self.in_scale.set_value(round(v * 100))
        self._vol_updating = False

        child = self.flow.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.flow.remove(child)
            child = nxt
        active = config.load().get("active_profile", "")
        for name in profiles.list_profiles():
            b = Gtk.Button(label=name, css_classes=["pill-button"] + (["active-profile"] if name == active else []))
            b.connect("clicked", lambda _b, n=name: self.app.apply_profile(n))
            self.flow.append(b)


class Salidas(Page):
    icon = "audio-speakers-symbolic"
    title = "Salidas"
    subtitle = "Auriculares o altavoces, ganancia, filtro del DAC y gestión de graves. Solo tomas traseras: el panel frontal de la caja no funciona con el driver actual."

    def build(self):
        g = self.add(group("Salida"))

        def out_changed(v):
            cfg = config.load()
            cfg["output_mode"] = v
            config.save(cfg)
            self.app.refresh_status()

        def ad_changed(v):
            cfg = config.load()
            cfg["auto_detect"] = v
            config.save(cfg)

        self.bind(ComboRow(self.card, C.OUTPUT_SELECT, "Salida activa", "Output Select · el guardián la mantiene",
                           OUTPUT_LABELS, out_changed), g)
        self.bind(SwitchRow(self.card, C.AUTO_DETECT, "Cambiar solo al enchufar",
                            "HP/Speaker Auto Detect · necesario para que suenen los auriculares", ad_changed), g)

        g = self.add(group("Auriculares", "Controles propios de la AE-5."))
        self.bind(ComboRow(self.card, C.HP_GAIN, "Ganancia de auriculares", "Elige según la impedancia de tus auriculares", GAIN_LABELS), g)
        self.bind(ComboRow(self.card, C.SOUND_FILTER, "Filtro de sonido del DAC", "Filtro de interpolación del convertidor", FILTER_LABELS), g)

        g = self.add(group("Altavoces", "Se usa al elegir «Altavoces». Para 5.1, PipeWire debe tener el perfil de 5.1.", untested=True))
        self.bind(ComboRow(self.card, "Surround Channel Config", "Canales"), g)
        self.bind(SwitchRow(self.card, "Full-Range Front Speakers", "Delanteros de rango completo", "Desactívalo si no reproducen graves"), g)
        self.bind(SwitchRow(self.card, "Full-Range Rear Speakers", "Traseros de rango completo"), g)
        self.bind(SwitchRow(self.card, "Bass Redirection", "Redirección de graves", "Envía los graves al subwoofer"), g)
        self.bind(ScaleRow(self.card, "Bass Redirection Crossover", "Corte de graves", "Valor del driver (unidad sin comprobar)", raw), g)


class Efectos(Page):
    icon = "starred-symbolic"
    title = "Efectos"
    subtitle = "Se procesan en el DSP de la tarjeta: no gastan CPU."

    FX = [
        ("Surround", "Surround", "Abre el sonido estéreo."),
        ("Crystalizer", "Crystalizer", "Devuelve brillo al audio comprimido."),
        ("Dialog Plus", "Dialog Plus", "Refuerza las voces."),
        ("Smart Volume", "Smart Volume", "Iguala el volumen entre escenas."),
        ("X-Bass", "X-Bass", "Refuerza los graves."),
    ]

    def build(self):
        g = self.add(group("Procesado de efectos"))
        self.bind(SwitchRow(self.card, "Enable OutFX Playback Switch", "Efectos activados", "Interruptor general de los efectos de salida"), g)
        for key, title, desc in self.FX:
            g = self.add(group(title, desc, untested=True))
            self.bind(SwitchRow(self.card, f"FX: {key} Playback Switch", "Activado"), g)
            self.bind(ScaleRow(self.card, f"FX: {key} Playback Volume", "Intensidad", fmt=raw), g)
            if key == "Smart Volume":
                self.bind(ComboRow(self.card, "FX: Smart Volume Setting", "Modo", labels=SVM_LABELS), g)
            if key == "X-Bass":
                self.bind(ScaleRow(self.card, "FX: X-Bass Crossover Playback Volume", "Corte", "Valor del driver (unidad sin comprobar)", raw), g)


class Ecualizador(Page):
    icon = "multimedia-volume-control-symbolic"
    title = "Ecualizador"
    subtitle = "10 bandas en el DSP de la tarjeta, de −24 a +24 dB (rango del driver)."
    # El driver no dice la frecuencia de cada banda; estas son las habituales de un
    # ecualizador de 10 bandas y están sin comprobar.
    FREQS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]

    def build(self):
        g = self.add(group("Ecualizador", untested=True))
        self.bind(SwitchRow(self.card, "FX: Equalizer Playback Switch", "Activado"), g)
        self.preset = self.bind(ComboRow(self.card, "FX: Equalizer Preset Switch", "Preset de fábrica",
                                         on_change=lambda *_: GLib.timeout_add(150, self._refresh_bands)), g)
        flat = Gtk.Button(label="Poner a 0 dB", valign=Gtk.Align.CENTER)
        flat.connect("clicked", self._flat)
        self.preset.row.add_suffix(flat)
        bands = Gtk.Box(spacing=6, homogeneous=True, css_classes=["card", "eq-box"])
        self.bands = []
        for i, f in enumerate(self.FREQS):
            name = f"EQ Band{i} Playback Volume"
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            val = Gtk.Label(css_classes=["value-label", "caption"])
            ok = self.card.has(name)
            ci = self.card.info_of(name) if ok else None
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, ci.min if ci else 0, ci.max if ci else 48, 1)
            sc.set_inverted(True)
            sc.set_draw_value(False)
            sc.set_size_request(-1, 200)
            sc.set_sensitive(ok)
            col.append(val)
            col.append(sc)
            col.append(Gtk.Label(label=f, css_classes=["dim-label", "caption"]))
            bands.append(col)
            self.bands.append((name, sc, val))
            sc.connect("value-changed", self._band_changed, name, val)
        g2 = self.add(Adw.PreferencesGroup(description="Frecuencias de las bandas: las habituales, sin comprobar (el driver no las indica)."))
        g2.add(bands)
        self._upd = False

    @staticmethod
    def _db(v):
        d = int(v) - 24
        return f"{d:+d}"

    def _band_changed(self, sc, name, val):
        val.set_label(self._db(sc.get_value()))
        if not self._upd:
            self.card.set(name, int(sc.get_value()))

    def _flat(self, *_):
        for name, sc, _ in self.bands:
            if self.card.has(name):
                sc.set_value(24)

    def _refresh_bands(self):
        self._upd = True
        for name, sc, val in self.bands:
            if self.card.has(name):
                sc.set_value(self.card.get(name, 24))
                val.set_label(self._db(sc.get_value()))
        self._upd = False
        return False

    def refresh(self):
        super().refresh()
        self._refresh_bands()


class Microfono(Page):
    icon = "audio-input-microphone-symbolic"
    title = "Micrófono"
    subtitle = "Entrada, ganancia y efectos de voz de la tarjeta."

    def build(self):
        g = self.add(group("Entrada"))
        self.bind(ComboRow(self.card, "Input Source", "Fuente", "Input Source", INPUT_LABELS), g)
        self.bind(ComboRow(self.card, C.MIC_BOOST, "Ganancia del micrófono", "Mic Boost"), g)
        self.bind(ScaleRow(self.card, "Capture Volume", "Volumen de captura", fmt=pct), g)
        self.bind(SwitchRow(self.card, "What U Hear Capture Switch", "Grabar lo que suena", "What U Hear"), g)
        g = self.add(group("Efectos de voz", untested=True))
        self.bind(SwitchRow(self.card, "Enable InFX Capture Switch", "Efectos de entrada activados"), g)
        self.bind(SwitchRow(self.card, "FX: Noise Reduction Capture Switch", "Reducción de ruido", "Noise Reduction"), g)
        self.bind(SwitchRow(self.card, "FX: Voice Focus Capture Switch", "Enfoque de voz", "Voice Focus"), g)
        self.bind(ScaleRow(self.card, "Wedge Angle Capture Volume", "Ángulo del enfoque", "Wedge Angle", lambda v, ci: f"{v}°"), g)
        self.bind(SwitchRow(self.card, "FX: Mic SVM Capture Switch", "Volumen inteligente del micro", "Mic SVM"), g)
        self.bind(ScaleRow(self.card, "SVM Level Capture Volume", "Nivel", "SVM Level", raw), g)
        self.bind(SwitchRow(self.card, "VoiceFX Capture Switch", "Cambio de voz", "VoiceFX"), g)


class Perfiles(Page):
    icon = "view-grid-symbolic"
    title = "Perfiles"
    subtitle = "Guarda y recupera de golpe efectos, ecualizador, micrófono y ajustes de auriculares, y elige qué se carga al iniciar el sistema."

    def build(self):
        g = self.add(group("Nuevo perfil"))
        self.entry = Adw.EntryRow(title="Nombre (p. ej. Juegos, Música, Cine)")
        save = Gtk.Button(label="Guardar lo actual", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        save.connect("clicked", self._save)
        self.entry.add_suffix(save)
        g.add(self.entry)
        self.list_group = self.add(group("Perfiles guardados"))
        self.rows = []
        self._build_startup()
        g = self.add(group("Copias"))
        row = Adw.ActionRow(title="Importar un perfil", subtitle="Archivo .json exportado desde AE-5 Control")
        b = Gtk.Button(label="Importar…", valign=Gtk.Align.CENTER)
        b.connect("clicked", self._import)
        row.add_suffix(b)
        g.add(row)

    def _build_startup(self):
        g = self.add(group("Inicio con el sistema",
                           "Al iniciar sesión, el guardián carga tus opciones de sonido y pone el icono en la bandeja."))
        self.autostart = Adw.SwitchRow(title="Iniciar con el sistema",
                                       subtitle="Guardián en segundo plano: mantiene la salida de auriculares")
        self.autostart.connect("notify::active", self._autostart_changed)
        g.add(self.autostart)
        self.tray_row = Adw.SwitchRow(title="Icono en la bandeja del sistema",
                                      subtitle="En Ubuntu lo muestra la extensión «Ubuntu AppIndicators»")
        self.tray_row.connect("notify::active", self._tray_changed)
        g.add(self.tray_row)
        self.startup_model = Gtk.StringList()
        self.startup_row = Adw.ComboRow(title="Al iniciar sesión, cargar", model=self.startup_model)
        self.startup_row.connect("notify::selected", self._startup_changed)
        g.add(self.startup_row)
        self.startup_values = []
        self._st_upd = False

    def _restart_keeper(self):
        from .. import keeper
        keeper.stop()
        GLib.timeout_add(600, lambda: (fixes.start_keeper_now(), False)[1])

    def _autostart_changed(self, *_):
        if self._st_upd:
            return
        fx = fixes.Keeper(self.card, self.app.status)
        ok, msg = fx.apply() if self.autostart.get_active() else fx.undo()
        fixes.record(fx.id, self.autostart.get_active() and ok)
        self.app.toast(msg)
        self.app.refresh_all()

    def _tray_changed(self, *_):
        if self._st_upd:
            return
        cfg = config.load()
        cfg["tray"] = self.tray_row.get_active()
        config.save(cfg)
        if system.KEEPER_AUTOSTART.exists():
            self._restart_keeper()

    def _startup_changed(self, *_):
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
        self.tray_row.set_sensitive(on)
        self.startup_row.set_sensitive(on)
        self.startup_values = ["none", "last"] + [f"profile:{n}" for n in profiles.list_profiles()]
        labels = ["No cambiar nada", "Lo último que dejé"] + [f"Perfil «{n}»" for n in profiles.list_profiles()]
        self.startup_model.splice(0, self.startup_model.get_n_items(), labels)
        cur = cfg.get("startup_load", "last")
        self.startup_row.set_selected(self.startup_values.index(cur) if cur in self.startup_values else 1)
        self._st_upd = False

    def _save(self, *_):
        name = self.entry.get_text().strip()
        if not name:
            self.app.toast("Escribe un nombre para el perfil.")
            return
        profiles.save(self.card, name)
        cfg = config.load()
        cfg["active_profile"] = name
        config.save(cfg)
        self.entry.set_text("")
        self.app.toast(f"Perfil «{name}» guardado.")
        self.app.refresh_all()

    def _import(self, *_):
        dlg = Gtk.FileDialog(title="Importar perfil")
        dlg.open(self.app.win, None, self._import_done)

    def _import_done(self, dlg, res):
        try:
            f = dlg.open_finish(res)
        except GLib.Error:
            return
        from pathlib import Path
        try:
            name = profiles.import_file(Path(f.get_path()))
            self.app.toast(f"Perfil «{name}» importado.")
        except (OSError, ValueError) as e:
            self.app.toast(f"No se pudo importar: {e}")
        self.app.refresh_all()

    def _export(self, name):
        dlg = Gtk.FileDialog(title="Exportar perfil", initial_name=f"{name}.json")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            from pathlib import Path
            profiles.export(name, Path(f.get_path()))
            self.app.toast("Perfil exportado.")
        dlg.save(self.app.win, None, done)

    def _delete(self, name):
        profiles.delete(name)
        self.app.toast(f"Perfil «{name}» borrado.")
        self.app.refresh_all()

    def refresh(self):
        self._refresh_startup()
        for r in self.rows:
            self.list_group.remove(r)
        self.rows = []
        active = config.load().get("active_profile", "")
        for name in profiles.list_profiles():
            row = Adw.ActionRow(title=name, subtitle="Activo" if name == active else "")
            for label, cb, cls in (("Activar", lambda _b, n=name: self.app.apply_profile(n), "suggested-action"),
                                   ("Guardar aquí", lambda _b, n=name: self._overwrite(n), None),
                                   ("Exportar…", lambda _b, n=name: self._export(n), None),
                                   ("Borrar", lambda _b, n=name: self._delete(n), "destructive-action")):
                b = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
                if cls:
                    b.add_css_class(cls)
                b.connect("clicked", cb)
                row.add_suffix(b)
            self.list_group.add(row)
            self.rows.append(row)

    def _overwrite(self, name):
        profiles.save(self.card, name)
        self.app.toast(f"Perfil «{name}» actualizado con los valores actuales.")


class Diagnostico(Page):
    icon = "dialog-information-symbolic"
    title = "Diagnóstico"
    subtitle = "Qué ve el sistema y qué ha cambiado el programa. Todo se puede deshacer."

    def build(self):
        self.state_group = self.add(group("Estado"))
        self.state_rows = []
        self.fix_group = self.add(group("Cambios del programa", "Arreglos del asistente que están aplicados."))
        self.fix_rows = []
        g = self.add(group("Herramientas"))
        row = Adw.ActionRow(title="Copiar informe", subtitle="Para pegarlo cuando pidas ayuda")
        b = Gtk.Button(label="Copiar", valign=Gtk.Align.CENTER)
        b.connect("clicked", self._copy)
        row.add_suffix(b)
        g.add(row)
        row = Adw.ActionRow(title="Asistente de primer arranque", subtitle="Revisa el sistema y propone los arreglos")
        b = Gtk.Button(label="Abrir", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        b.connect("clicked", lambda *_: self.app.show_page("asistente"))
        row.add_suffix(b)
        g.add(row)

    def _copy(self, *_):
        self.app.win.get_clipboard().set(self.app.status.report())
        self.app.toast("Informe copiado.")

    def refresh(self):
        st = self.app.status
        for r in self.state_rows:
            self.state_group.remove(r)
        self.state_rows = []
        info = self.card.info or {}
        data = [
            ("Kernel", st.kernel),
            ("Tarjeta", f"ALSA {info.get('index', '?')} · {info.get('codec', 'no encontrada')}"),
            ("Subsistema PCI", st.subsystem or "?"),
            ("Modelo AE-5", ("activo" if st.ae5_model else "NO activo") + (" · forzado" if st.model_forced else " · sin forzar")),
            ("Firmware", st.firmware or "no encontrado"),
            ("PipeWire", f"{st.pw.sink_name or '-'} · {', '.join(st.pw.routes) or 'sin ruta'}"),
            ("Empaquetado", system.packaging()),
        ]
        for k, v in data:
            r = Adw.ActionRow(title=k, subtitle=v, subtitle_selectable=True)
            self.state_group.add(r)
            self.state_rows.append(r)
        for g, t in st.problems():
            r = Adw.ActionRow(title="Error" if g == "error" else "Aviso", subtitle=t)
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
            b = Gtk.Button(label="Deshacer", valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, f=fx: self.app.undo_fix(f))
            r.add_suffix(b)
            self.fix_group.add(r)
            self.fix_rows.append(r)
        if not self.fix_rows:
            r = Adw.ActionRow(title="Ninguno", subtitle="El programa no ha cambiado nada del sistema.")
            self.fix_group.add(r)
            self.fix_rows.append(r)


class Controles(Page):
    """Controles ALSA de cualquier tarjeta (las demás tarjetas no tienen efectos ni asistente)."""
    icon = "preferences-other-symbolic"
    title = "Controles de la tarjeta"
    subtitle = ("Volúmenes e interruptores de cualquier tarjeta de sonido, con los nombres que les da su "
                "driver. Las opciones propias de la AE-5 están en las demás páginas.")

    def build(self):
        g = self.add(group("Tarjeta"))
        self.cards = []
        self.card_model = Gtk.StringList()
        self.card_row = Adw.ComboRow(title="Tarjeta", model=self.card_model)
        self.card_row.connect("notify::selected", self._card_changed)
        g.add(self.card_row)
        self.ctl_group = None
        self.current = None
        self._upd = False

    def _card_changed(self, *_):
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
        card = self.card if (self.card.ok and self.card.index == index) else C.Card(index)
        self.current = index
        g = group("Controles", "" if card.ok else card.error)
        self.ctl_group = g
        self.widget.add(g)
        ctls = card.mixer_controls()
        if card.ok and not ctls:
            g.add(Adw.ActionRow(title="Esta tarjeta no tiene controles que se puedan cambiar."))
        for ci in ctls:
            if ci.type == alsa.TYPE_BOOLEAN:
                self.bind(SwitchRow(card, ci.name, ci.name), g)
            elif ci.type == alsa.TYPE_INTEGER:
                self.bind(ScaleRow(card, ci.name, ci.name, fmt=pct), g)
            else:
                self.bind(ComboRow(card, ci.name, ci.name), g)

    def refresh(self):
        self._upd = True
        self.cards = system.list_cards()
        self.card_model.splice(0, self.card_model.get_n_items(),
                               [f"{c['index']} · {c['name']}" for c in self.cards])
        want = self.current
        if want is None:
            # Por defecto, la tarjeta de la salida de sonido actual.
            nodes, default = pipewire.nodes("Audio/Sink")
            want = next((n.card for n in nodes if n.id == default and n.card is not None), None)
            if want is None and self.card.ok:
                want = self.card.index
        idx = next((i for i, c in enumerate(self.cards) if c["index"] == want), 0)
        self.card_row.set_selected(idx)
        self._upd = False
        if self.cards:
            self._show(self.cards[idx]["index"])
