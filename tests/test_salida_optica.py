# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la salida óptica con la tarjeta simulada. Ejecutar: python3 -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import card as C, config, spdif  # noqa: E402


class SalidaOptica(unittest.TestCase):
    def setUp(self):
        spdif._sim.update(profile=1, codecs=["PCM"])
        cfg = config.load()
        cfg.update(spdif_mode="off", spdif_passthrough=False, spdif_prev_profile="")
        config.save(cfg)

    def test_modos_disponibles(self):
        self.assertEqual(spdif.available_modes(0), ["off", "pcm", "ac3"])
        self.assertEqual(spdif.current_mode(0), "off")

    def test_ac3_y_vuelta(self):
        spdif._sim["profile"] = 2      # venía de 5.1 analógico: hay que volver a él
        card = C.Card()
        card.set(spdif.SPDIF_SWITCH, False)
        ok, _t = spdif.set_mode(0, "ac3", card)
        self.assertTrue(ok)
        self.assertTrue(card.get(spdif.SPDIF_SWITCH))
        self.assertEqual(spdif.current_mode(0), "ac3")
        _d, _p, cur = spdif.device(0)
        self.assertEqual(cur, "output:iec958-ac3-surround-51+input:analog-stereo")   # conserva el micro
        ok, _t = spdif.set_mode(0, "off")
        self.assertTrue(ok)
        self.assertEqual(spdif.device(0)[2], "output:analog-surround-51+input:analog-stereo")

    def test_sin_a52(self):
        old = list(spdif._SIM_PROFILES)
        try:
            del spdif._SIM_PROFILES[4]
            self.assertEqual(spdif.available_modes(0), ["off", "pcm"])
            ok, text = spdif.set_mode(0, "ac3")
            self.assertFalse(ok)
            self.assertIn("libasound2-plugins", text)
        finally:
            spdif._SIM_PROFILES[:] = old

    def test_paso_directo(self):
        ok, _t = spdif.set_passthrough(0, True)
        self.assertFalse(ok)                       # en analógico no hay salida digital
        self.assertTrue(config.load()["spdif_passthrough"])
        spdif.set_mode(0, "pcm")                   # al pasar a estéreo digital se aplica solo
        self.assertEqual(spdif._sim["codecs"], ["PCM", "AC3", "DTS"])
        self.assertEqual(spdif.ensure(0, None), 63)
        self.assertEqual(spdif.codecs_param(True), '{ params = [ "iec958.codecs" "[ PCM AC3 DTS ]" ] }')

    def test_estado_digital(self):
        from ae5control import pipewire
        st = pipewire.PwState()
        st.profile = "output:iec958-stereo+input:analog-stereo"
        self.assertTrue(st.digital)
        st.profile = "output:analog-stereo+input:analog-stereo"
        self.assertFalse(st.digital)


if __name__ == "__main__":
    unittest.main()
