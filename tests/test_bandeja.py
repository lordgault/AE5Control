# SPDX-License-Identifier: GPL-3.0-or-later
"""El menú de la bandeja conserva el número de cada elemento al rehacerse."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control.tray import MenuItem, Tray  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
