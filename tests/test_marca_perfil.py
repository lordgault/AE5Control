# SPDX-License-Identifier: GPL-3.0-or-later
"""El driver puede no poner un preset y no decirlo; y al cambiar de perfil solo
se escribe lo que cambia (versión 0.8.25)."""

import os
import tempfile
import unittest
from unittest import mock

os.environ["AE5_SIMULAR"] = "1"

from ae5control import card as C, config, keeper, profiles  # noqa: E402


class Marca(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.dir.name})
        p.start()
        self.addCleanup(p.stop)
        self.card = C.Card()
        profiles.ensure_factory(self.card)
        # Los del usuario sí pueden llevar un preset del driver.
        for name, preset in (("Mío pop", "Pop"), ("Mío jazz", "Jazz")):
            self.card.set(C.EQ_PRESET, preset)
            self.card.set(C.EQ_ON, True)
            profiles.save(self.card, name)
        self.put("Rock")

    def put(self, name):
        failed = profiles.apply(self.card, name)
        config.save(dict(config.load(), active_profile=name))
        return failed

    def spy(self, lost=0):
        """Apunta lo que se escribe; los primeros `lost` presets no entran, como en el driver."""
        real, written = self.card.mixer.set, []
        left = [lost]

        def fake(name, value):
            written.append((name, value))
            if name == C.EQ_PRESET and left[0]:
                left[0] -= 1
                return
            real(name, value)
        p = mock.patch.object(self.card.mixer, "set", fake)
        p.start()
        self.addCleanup(p.stop)
        return written

    def test_se_repite_si_no_entra(self):
        self.spy(lost=2)
        self.assertEqual(self.put("Mío pop"), [])
        self.assertEqual(profiles.current(self.card), ("Mío pop", False))

    def test_si_nunca_entra_se_dice(self):
        self.spy(lost=99)
        self.assertEqual(self.put("Mío pop"), [C.EQ_PRESET])

    def test_solo_se_escribe_lo_que_cambia(self):
        written = self.spy()
        self.put("Pop")
        self.assertLessEqual({n for n, _v in written}, {*C.EQ_BANDS, C.MIC_BOOST})
        # Cada banda, una vez como mucho: sin pasar por 0 dB.
        bands = [n for n, _v in written if n in C.EQ_BANDS]
        self.assertEqual(len(bands), len(set(bands)))

    def test_volver_a_pulsarlo_reenvia_los_efectos_sin_cortar(self):
        written = self.spy()
        self.put("Rock")
        names = {n for n, _v in written}
        self.assertLessEqual({C.EQ_ON, C.EQ_PRESET, "FX: Surround Playback Switch"}, names)
        self.assertNotIn(profiles.OUTFX, names)

    def test_al_iniciar_se_manda_entero(self):
        written = self.spy()
        keeper.load_startup(self.card, dict(config.load(), startup_load="profile:Pop"))
        self.assertIn(profiles.OUTFX, {n for n, _v in written})

    def test_todos_quedan_igual_vengan_de_donde_vengan(self):
        names = [n for _t, _title, items in profiles.by_theme() for n, _note in items]
        for old in names:
            for new in names:
                with self.subTest(old=old, new=new):
                    self.put(old)
                    self.put(new)
                    self.assertTrue(profiles.matches(self.card, new))
                    self.assertEqual(profiles.current(self.card), (new, False))

    def test_las_bandas_a_mano_se_quitan(self):
        self.put("Juegos")                              # ecualizador apagado, preset Flat
        self.card.set(C.EQ_BANDS[3], C.EQ_ZERO + 5)
        self.put("Cine")
        self.assertEqual(self.card.get(C.EQ_BANDS[3]), C.EQ_ZERO)


if __name__ == "__main__":
    unittest.main()
