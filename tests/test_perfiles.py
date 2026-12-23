# SPDX-License-Identifier: GPL-3.0-or-later
"""Borrar e importar perfiles (versión 0.8.25)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import card as C, config, profiles  # noqa: E402


class Perfiles(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()
        for name in profiles.list_profiles():
            profiles.delete(name)

    def test_borrar_quita_las_referencias(self):
        profiles.save(self.card, "Cine")
        config.save(dict(config.load(), active_profile="Cine", startup_load="profile:Cine"))
        profiles.delete("Cine")
        cfg = config.load()
        self.assertEqual((cfg["active_profile"], cfg["startup_load"]), ("", "last"))

    def test_borrar_otro_no_cambia_nada(self):
        for name in ("Cine", "Juegos"):
            profiles.save(self.card, name)
        config.save(dict(config.load(), active_profile="Cine", startup_load="profile:Cine"))
        profiles.delete("Juegos")
        cfg = config.load()
        self.assertEqual((cfg["active_profile"], cfg["startup_load"]), ("Cine", "profile:Cine"))

    def test_importar_no_pisa(self):
        profiles.save(self.card, "Cine")
        antes = profiles.load("Cine")
        src = Path(TMP) / "Cine.json"
        src.write_text(json.dumps({"name": "Cine", "version": 1, "controls": {}}))
        self.assertEqual(profiles.import_file(src), "Cine 2")
        self.assertEqual(profiles.import_file(src), "Cine 3")
        self.assertEqual(profiles.load("Cine"), antes)
        self.assertCountEqual(profiles.list_profiles(), ["Cine", "Cine 2", "Cine 3"])


if __name__ == "__main__":
    unittest.main()
