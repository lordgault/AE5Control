# SPDX-License-Identifier: GPL-3.0-or-later
"""El menú de la bandeja conserva el número de cada elemento al rehacerse."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control.tray import MenuItem, Tray  # noqa: E402
from ae5control.pipewire import short_description  # noqa: E402


class Bandeja(unittest.TestCase):
    def test_ids_estables(self):
        devices = ["AE-5", "HDMI"]

        def menu():
            return [MenuItem("Abrir"), MenuItem(separator=True),
                    MenuItem("Salida", children=[MenuItem(d, toggle="radio") for d in devices]),
                    MenuItem("Efectos", toggle="checkmark"), MenuItem(separator=True), MenuItem("Salir")]

        t = Tray("id", "t", "i", "", menu, lambda: None)
        antes = {it.label or f"sep{i}": i for i, it in t.items.items() if i}
        devices.insert(0, "Elgato")      # aparece una tarjeta nueva delante
        t.refresh_menu()
        despues = {it.label or f"sep{i}": i for i, it in t.items.items() if i}
        for label in ("Abrir", "Salida", "AE-5", "HDMI", "Efectos", "Salir"):
            self.assertEqual(antes[label], despues[label], label)
        self.assertNotIn(despues["Elgato"], antes.values())
        self.assertEqual(len(set(t.items)), len(t.items))

    def test_marca_nueva_se_manda(self):
        """Al rehacer el menú se mandan también las propiedades (versión 0.8.15)."""
        activo = ["Plano"]

        def menu():
            return [MenuItem("Perfiles", children=[MenuItem(n, toggle="radio", checked=(n == activo[0]))
                                                   for n in ("Plano", "Juegos")])]

        class Bus:
            senales = []

            def emit_signal(self, _dest, _path, _iface, name, variant):
                self.senales.append((name, variant))

        t = Tray("id", "t", "i", "", menu, lambda: None)
        t.bus = Bus()
        activo[0] = "Juegos"
        t.refresh_menu()
        nombres = [n for n, _v in t.bus.senales]
        self.assertEqual(nombres, ["LayoutUpdated", "ItemsPropertiesUpdated"])
        props = dict(t.bus.senales[1][1].unpack()[0])
        juegos = next(i for i, it in t.items.items() if it.label == "Juegos")
        plano = next(i for i, it in t.items.items() if it.label == "Plano")
        self.assertEqual(props[juegos]["toggle-state"], 1)
        self.assertEqual(props[plano]["toggle-state"], 0)

    def test_perfil_desde_la_ventana(self):
        """Si la ventana cambia el perfil, el guardián rehace el menú."""
        import tempfile
        os.environ["AE5_SIMULAR"] = "1"
        os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
        from ae5control import config
        from ae5control.keeper import Keeper
        k = Keeper()
        cfg = config.load()
        cfg["active_profile"] = "Plano"
        primera = k._menu_signature(cfg)
        cfg["active_profile"] = "Juegos"
        self.assertNotEqual(primera, k._menu_signature(cfg))
        cfg["soft_active"] = {"otra": ""}
        self.assertNotEqual(primera, k._menu_signature(cfg))


    def test_nombre_corto_tarjeta(self):
        ae5 = ("CA0132 Sound Core3D [Sound Blaster Recon3D / Z-Series / Sound BlasterX AE-5 Plus] "
               "(CA0132 Sound Core3D - CA0113 [ Sound BlasterX AE-5 Plus]) Estéreo analógico")
        self.assertEqual(short_description(ae5), "Sound BlasterX AE-5 Plus Estéreo analógico")
        for d in ("Razer Barracuda X 2.4 Estéreo analógico",
                  "AD104 High Definition Audio Controller Digital Stereo (HDMI 2)"):
            self.assertEqual(short_description(d), d)


if __name__ == "__main__":
    unittest.main()
