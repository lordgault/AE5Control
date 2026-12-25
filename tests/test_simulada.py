# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas con la tarjeta simulada. Ejecutar: python3 -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import card as C, fixes, keeper, config, profiles, system  # noqa: E402


class Simulada(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()

    def test_problemas_front(self):
        self.card.set(C.FRONT_SW, False)
        st = C.Status(self.card)
        self.assertIn("error", [g for g, _ in st.problems()])
        fx = {f.id: f for f in fixes.build(self.card, st)}
        self.assertTrue(fx["front-on"].needed())
        ok, _ = fx["front-on"].apply()
        self.assertTrue(ok and self.card.get(C.FRONT_SW))

    def test_guardian_reaplica(self):
        self.card.set(C.AUTO_DETECT, False)
        self.card.set(C.OUTPUT_SELECT, "Speakers")
        keeper.apply_outputs(self.card, config.load())
        self.assertEqual(self.card.get(C.OUTPUT_SELECT), "Headphone")
        self.assertTrue(self.card.get(C.AUTO_DETECT))

    def test_guardian_autostart_reversible(self):
        system.AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
        system.OLD_AUTOSTART.write_text("viejo")
        k = fixes.Keeper(self.card, C.Status(self.card))
        with mock.patch.object(fixes, "start_keeper_now"):     # sin arrancar un guardián de verdad
            k.apply()
        self.assertTrue(system.KEEPER_AUTOSTART.exists())
        self.assertFalse(system.OLD_AUTOSTART.exists())
        k.undo()
        self.assertFalse(system.KEEPER_AUTOSTART.exists())
        self.assertTrue(system.OLD_AUTOSTART.exists())

    def test_perfiles(self):
        self.card.set("FX: Crystalizer Playback Volume", 33)
        profiles.save(self.card, "Prueba")
        self.card.set("FX: Crystalizer Playback Volume", 0)
        self.assertEqual(profiles.apply(self.card, "Prueba"), [])
        self.assertEqual(self.card.get("FX: Crystalizer Playback Volume"), 33)


if __name__ == "__main__":
    unittest.main()
