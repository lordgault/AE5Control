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

from ae5control import alsa, card as C, config, profiles  # noqa: E402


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


class MezcladorComoElDriver(alsa.FakeMixer):
    """Imita ca0132.c: una banda no se escribe en el chip si el driver recuerda
    el mismo valor, y un preset cambia el chip sin que el driver lo apunte."""

    CURVAS = {"Flat": [0] * 10, "Rock": [-1.2, -1.2, 1.1, 2, -1.2, -1.2, 0, 0, 4, 4]}

    def __init__(self, *args):
        super().__init__(*args)
        self.chip = [0] * 10

    def set(self, name, value):
        antes = self.get(name)
        super().set(name, value)
        if name in C.EQ_BANDS and value != antes:
            self.chip[C.EQ_BANDS.index(name)] = value - 24
        elif name == C.EQ_PRESET:
            self.chip = list(self.CURVAS[value])


class Ecualizador(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()
        self.card.mixer = MezcladorComoElDriver(self.card.index)

    def test_activar_dos_veces_un_perfil_con_bandas(self):
        for i, n in enumerate(C.EQ_BANDS):
            self.card.set(n, 24 + i)
        profiles.save(self.card, "Mío")
        for _i in range(2):
            profiles.apply(self.card, "Mío")
            self.assertEqual(self.card.mixer.chip, list(range(10)))

    def test_un_preset_no_arrastra_las_bandas_de_antes(self):
        self.card.set(C.EQ_PRESET, "Rock")
        profiles.save(self.card, "Con Rock")
        self.card.set(C.EQ_BANDS[3], 40)
        profiles.apply(self.card, "Con Rock")
        self.assertEqual(self.card.mixer.chip, MezcladorComoElDriver.CURVAS["Rock"])
        self.assertEqual(self.card.get(C.EQ_BANDS[3]), 24)


class Predeterminados(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()
        for name in profiles.list_profiles():
            profiles.delete(name)
        config.save(dict(config.load(), factory_profiles=[]))

    def test_se_anaden_una_vez_y_no_vuelven(self):
        profiles.ensure_factory(self.card)
        self.assertEqual(len(profiles.list_profiles()), 10)
        profiles.delete("Rock")
        profiles.ensure_factory(self.card)
        self.assertNotIn("Rock", profiles.list_profiles())

    def test_no_pisan_uno_del_usuario(self):
        self.card.set("FX: Surround Playback Volume", 12)
        profiles.save(self.card, "juegos")
        antes = profiles.load("juegos")
        profiles.ensure_factory(self.card)
        self.assertEqual(profiles.load("juegos"), antes)
        self.assertNotIn("Juegos", profiles.list_profiles())

    def test_todos_se_aplican(self):
        profiles.ensure_factory(self.card)
        for name, ctrls in profiles.factory_profiles().values():
            self.assertEqual(profiles.apply(self.card, name), [], name)
            for n, v in ctrls.items():
                self.assertEqual(self.card.get(n), v, f"{name}: {n}")


if __name__ == "__main__":
    unittest.main()
