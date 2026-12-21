# SPDX-License-Identifier: GPL-3.0-or-later
"""Icono en la bandeja del sistema (StatusNotifierItem + menú dbusmenu).

GTK 4 no tiene API de bandeja. Esto implementa directamente, con Gio y D-Bus,
los dos protocolos que usan las bandejas de Linux:
  - org.kde.StatusNotifierItem (el icono)
  - com.canonical.dbusmenu (su menú)
En Ubuntu los muestra la extensión «Ubuntu AppIndicators» de GNOME.

El icono se registra con su ruta de objeto (sin reservar un nombre de bus),
así funciona también dentro de Flatpak con solo
--talk-name=org.kde.StatusNotifierWatcher.
"""

from gi.repository import Gio, GLib

ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"

SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus"><arg type="s"/></signal>
  </interface>
</node>
"""

MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
      <arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" direction="in"/><arg type="as" direction="in"/>
      <arg type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/>
    </method>
    <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
    <method name="AboutToShowGroup">
      <arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})"/><arg type="a(ias)"/></signal>
    <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
  </interface>
</node>
"""


class MenuItem:
    def __init__(self, label="", callback=None, toggle=None, checked=False, separator=False,
                 enabled=True, children=None):
        self.label = label
        self.callback = callback
        self.toggle = toggle          # None, "checkmark" o "radio"
        self.checked = checked
        self.separator = separator
        self.enabled = enabled
        self.children = children or []
        self.id = 0

    def props(self):
        p = {}
        if self.separator:
            p["type"] = GLib.Variant("s", "separator")
            return p
        p["label"] = GLib.Variant("s", self.label)
        p["enabled"] = GLib.Variant("b", self.enabled)
        if self.toggle:
            p["toggle-type"] = GLib.Variant("s", self.toggle)
            p["toggle-state"] = GLib.Variant("i", 1 if self.checked else 0)
        if self.children:
            p["children-display"] = GLib.Variant("s", "submenu")
        return p


class Tray:
    """Icono de bandeja. `build_menu` es una función que devuelve la lista de MenuItem."""

    def __init__(self, app_id, title, icon_name, icon_theme_path, build_menu, on_activate):
        self.app_id = app_id
        self.title = title
        self.icon_name = icon_name
        self.icon_theme_path = icon_theme_path or ""
        self.build_menu = build_menu
        self.on_activate = on_activate
        self.tooltip = title
        self.revision = 1
        self.items = {}
        self.root = MenuItem()
        self.bus = None
        self._ids = []
        # Identificador fijo por elemento (ruta de etiquetas en el menú). Si los
        # números cambiaran al rehacer el menú, la extensión AppIndicator de GNOME
        # mezcla los elementos viejos con los nuevos (Registro, Entrada 44).
        self._stable = {}
        self._next_id = 1
        self._rebuild()

    # ----- menú -----
    def _rebuild(self):
        self.items = {0: self.root}
        self.root.children = self.build_menu()

        def number(item, path):
            seen = set()
            for pos, ch in enumerate(item.children):
                key = path + (("---sep", pos) if ch.separator else (ch.label,))
                while key in seen:   # dos elementos con la misma etiqueta
                    key = key + ("+",)
                seen.add(key)
                if key not in self._stable:
                    self._stable[key] = self._next_id
                    self._next_id += 1
                ch.id = self._stable[key]
                self.items[ch.id] = ch
                number(ch, key)
        number(self.root, ())

    def refresh_menu(self):
        self._rebuild()
        self.revision += 1
        if self.bus:
            self.bus.emit_signal(None, MENU_PATH, "com.canonical.dbusmenu", "LayoutUpdated",
                                 GLib.Variant("(ui)", (self.revision, 0)))
            # Como los números de los elementos no cambian, la extensión AppIndicator
            # de GNOME puede quedarse con la marca vieja de un elemento («radio»).
            # Se le mandan también sus propiedades nuevas (versión 0.8.15).
            props = [(i, it.props()) for i, it in self.items.items() if i != 0]
            self.bus.emit_signal(None, MENU_PATH, "com.canonical.dbusmenu", "ItemsPropertiesUpdated",
                                 GLib.Variant("(a(ia{sv})a(ias))", (props, [])))

    def set_tooltip(self, text):
        self.tooltip = text
        if self.bus:
            self.bus.emit_signal(None, ITEM_PATH, "org.kde.StatusNotifierItem", "NewToolTip", None)

    def _layout(self, item, depth):
        children = []
        if depth != 0:
            for ch in item.children:
                children.append(GLib.Variant("(ia{sv}av)", self._layout_tuple(ch, depth - 1)))
        return (item.id, item.props(), children)

    def _layout_tuple(self, item, depth):
        return self._layout(item, depth)

    # ----- D-Bus -----
    def start(self):
        Gio.bus_get(Gio.BusType.SESSION, None, self._got_bus)

    def _got_bus(self, _src, res):
        try:
            self.bus = Gio.bus_get_finish(res)
        except GLib.Error as e:
            print("Bandeja: sin bus de sesión:", e.message, flush=True)
            return
        sni = Gio.DBusNodeInfo.new_for_xml(SNI_XML).interfaces[0]
        menu = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self._ids.append(self.bus.register_object(ITEM_PATH, sni, self._sni_call, self._sni_get, None))
        self._ids.append(self.bus.register_object(MENU_PATH, menu, self._menu_call, self._menu_get, None))
        Gio.bus_watch_name_on_connection(self.bus, "org.kde.StatusNotifierWatcher",
                                         Gio.BusNameWatcherFlags.NONE, self._watcher_up, None)

    def _watcher_up(self, conn, name, owner):
        conn.call("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher",
                  "org.kde.StatusNotifierWatcher", "RegisterStatusNotifierItem",
                  GLib.Variant("(s)", (ITEM_PATH,)), None, Gio.DBusCallFlags.NONE, -1, None,
                  self._registered)

    def _registered(self, conn, res):
        try:
            conn.call_finish(res)
            print("Bandeja: icono registrado.", flush=True)
        except GLib.Error as e:
            print("Bandeja: no se pudo registrar el icono:", e.message, flush=True)

    def _sni_get(self, conn, sender, path, iface, prop):
        v = {
            "Category": GLib.Variant("s", "Hardware"),
            "Id": GLib.Variant("s", self.app_id),
            "Title": GLib.Variant("s", self.title),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", self.icon_name),
            "IconThemePath": GLib.Variant("s", self.icon_theme_path),
            "AttentionIconName": GLib.Variant("s", ""),
            "OverlayIconName": GLib.Variant("s", ""),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", (self.icon_name, [], self.title, self.tooltip)),
            "ItemIsMenu": GLib.Variant("b", False),
            "Menu": GLib.Variant("o", MENU_PATH),
            "WindowId": GLib.Variant("i", 0),
        }
        return v.get(prop)

    def _sni_call(self, conn, sender, path, iface, method, params, inv):
        if method in ("Activate", "SecondaryActivate"):
            GLib.idle_add(self.on_activate)
        inv.return_value(None)

    def _menu_get(self, conn, sender, path, iface, prop):
        return {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", [self.icon_theme_path] if self.icon_theme_path else []),
        }.get(prop)

    def _menu_call(self, conn, sender, path, iface, method, params, inv):
        if method == "GetLayout":
            parent, depth, _names = params.unpack()
            item = self.items.get(parent, self.root)
            inv.return_value(GLib.Variant("(u(ia{sv}av))", (self.revision, self._layout(item, depth))))
        elif method == "GetGroupProperties":
            ids, _names = params.unpack()
            out = [(i, self.items[i].props()) for i in (ids or self.items.keys()) if i in self.items]
            inv.return_value(GLib.Variant("(a(ia{sv}))", (out,)))
        elif method == "GetProperty":
            i, name = params.unpack()
            p = self.items[i].props() if i in self.items else {}
            inv.return_value(GLib.Variant("(v)", (p.get(name, GLib.Variant("s", "")),)))
        elif method == "Event":
            i, event, _data, _ts = params.unpack()
            if event == "clicked":
                self._click(i)
            inv.return_value(None)
        elif method == "EventGroup":
            events = params.unpack()[0]
            for i, event, _d, _t in events:
                if event == "clicked":
                    self._click(i)
            inv.return_value(GLib.Variant("(ai)", ([],)))
        elif method == "AboutToShow":
            inv.return_value(GLib.Variant("(b)", (False,)))
        elif method == "AboutToShowGroup":
            inv.return_value(GLib.Variant("(aiai)", ([], [])))
        else:
            inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def _click(self, i):
        item = self.items.get(i)
        if item and item.callback:
            GLib.idle_add(lambda: (item.callback(), self.refresh_menu(), False)[-1])
