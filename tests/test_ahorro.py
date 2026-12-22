# SPDX-License-Identifier: GPL-3.0-or-later
"""Ahorro de energía del audio y ganancia del micrófono (versión 0.8.20; Registro, Entradas 86 a 89)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import card as C, config, fixes, infx, profiles, system  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()
        self.writes = []
        real = self.card.mixer.set

        def spy(n, v):
            self.writes.append((n, v))
            real(n, v)
        p = mock.patch.object(self.card.mixer, "set", side_effect=spy)
        p.start()
        self.addCleanup(p.stop)


class SinAhorro(Base):
    """Con el ahorro apagado no hacen falta los arreglos de infx.py."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(infx, "card_sleeps", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def test_se_escribe_sin_mas(self):
        self.card.set(infx.NAME, False)
        self.writes.clear()
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "_start_silence") as silence, \
             mock.patch.object(infx, "_start_capture") as capture:
            self.assertTrue(self.card.set(infx.NAME, True))
            self.assertTrue(self.card.set("FX: Noise Reduction Capture Switch", False))
            self.assertTrue(infx.reset(self.card))
        silence.assert_not_called()
        capture.assert_not_called()
        self.assertEqual(self.writes, [(infx.NAME, True), ("FX: Noise Reduction Capture Switch", False)])
        self.assertIsNone(self.card._reset_source)


class LecturaDelAhorro(unittest.TestCase):
    def test_card_sleeps(self):
        for value, want in ((0, False), (1, True), (None, True)):
            with mock.patch.object(infx, "_sleeps_cache", (0.0, True)), \
                 mock.patch.object(system, "power_save", return_value=value):
                self.assertEqual(infx.card_sleeps(), want)


class Arreglo(unittest.TestCase):
    def fix(self, value, fixed):
        st = mock.Mock(power_save=value, power_fixed=fixed)
        return fixes.NoPowerSave(None, st)

    def test_cuando_hace_falta(self):
        self.assertTrue(self.fix(1, False).needed())
        self.assertTrue(self.fix(1, True).needed())
        self.assertTrue(self.fix(0, False).needed())    # apagado solo hasta reiniciar
        self.assertFalse(self.fix(0, True).needed())
        self.assertFalse(self.fix(None, False).needed())

    def test_aviso(self):
        card = C.Card()
        with mock.patch.dict(os.environ, {"AE5_SIMULAR_AHORRO": "1"}):
            self.assertTrue(any("ahorro de energía" in t for _g, t in C.Status(card).problems()))
        self.assertFalse(any("ahorro de energía" in t for _g, t in C.Status(card).problems()))

    def test_ordenes_de_verdad(self):
        """Las órdenes se ejecutan con sh sobre archivos de prueba."""
        d = tempfile.mkdtemp()
        conf, param = os.path.join(d, "a.conf"), os.path.join(d, "power_save")
        with open(param, "w") as f:
            f.write("1\n")

        def sh(script):
            script = script.replace(system.POWER_FILE, conf).replace(system.POWER_PARAM, param)
            subprocess.run(["sh", "-c", script], check=True)
        sh(fixes._POWER_OFF_SCRIPT)
        self.assertEqual(Path(conf).read_text(), "options snd-hda-intel power_save=0\n")
        self.assertEqual(Path(param).read_text(), "0\n")
        sh(fixes._power_undo_script(1))
        self.assertFalse(os.path.exists(conf))
        self.assertEqual(Path(param).read_text(), "1\n")

    def test_guarda_el_valor_anterior(self):
        fx = self.fix(1, False)
        with mock.patch.object(system, "power_save", return_value=1), \
             mock.patch.object(system, "run", return_value=(0, "", "")) as run:
            self.assertTrue(fx.apply()[0])
            self.assertEqual(config.load()["power_save_prev"], 1)
            self.assertTrue(fx.undo()[0])
        self.assertIn("echo 1 >", run.call_args[0][0][-1])


class GananciaDelMicro(Base):
    def test_misma_entrada_no_se_escribe(self):
        self.assertTrue(self.card.set(C.INPUT_SOURCE, self.card.get(C.INPUT_SOURCE)))
        self.assertEqual(self.writes, [])

    def test_otra_entrada_repone_la_ganancia(self):
        self.card.set(C.INPUT_SOURCE, "Line In")
        self.assertEqual(self.writes, [(C.INPUT_SOURCE, "Line In"), (C.MIC_BOOST, "20 dB"), (C.MIC_BOOST, "30 dB")])

    def test_perfil_repone_la_ganancia(self):
        profiles.save(self.card, "Prueba")
        self.writes.clear()
        profiles.apply(self.card, "Prueba")
        self.assertNotIn(C.INPUT_SOURCE, [n for n, _v in self.writes])
        self.assertEqual(self.writes[-2:], [(C.MIC_BOOST, "20 dB"), (C.MIC_BOOST, "30 dB")])

    def test_desde_cero(self):
        self.card.set(C.MIC_BOOST, "0 dB")
        self.writes.clear()
        self.assertTrue(self.card.refresh_mic_boost())
        self.assertEqual(self.writes, [(C.MIC_BOOST, "10 dB"), (C.MIC_BOOST, "0 dB")])


if __name__ == "__main__":
    unittest.main()
