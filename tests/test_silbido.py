# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del arreglo del silbido (Registro, Entradas 63 a 65) con la tarjeta simulada.
Ejecutar: python3 -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import card as C, fixes, infx, system  # noqa: E402

INFX = infx.NAME


class FakeProc:
    def __init__(self):
        self.stopped = False

    def poll(self):
        return None

    def terminate(self):
        self.stopped = True

    def wait(self, timeout=None):
        return 0


class EnableInFX(unittest.TestCase):
    """Con la salida parada, «Enable InFX» solo se cambia con silencio sonando."""

    def setUp(self):
        p = mock.patch.object(infx, "card_sleeps", return_value=True)   # ahorro de energía encendido
        p.start()
        self.addCleanup(p.stop)
        self.card = C.Card()
        self.card.mixer.set(INFX, False)
        self.writes = []

    def _write(self, v):
        self.writes.append(v)
        self.card.mixer.set(INFX, v)

    def test_con_salida_en_marcha_se_cambia_sin_mas(self):
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=True), \
             mock.patch.object(infx, "capture_running", return_value=True), \
             mock.patch.object(infx, "_start_silence") as start:
            self.assertTrue(infx.set_safely(self.card, True, self._write))
        start.assert_not_called()
        self.assertEqual(self.writes, [True])

    def test_con_salida_parada_pone_silencio(self):
        proc = FakeProc()
        estados = iter([False, False, True, True, True])
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", side_effect=lambda i: next(estados)), \
             mock.patch.object(infx, "capture_running", return_value=True), \
             mock.patch.object(infx, "_start_silence", return_value=proc), \
             mock.patch.object(infx, "SETTLE", 0):
            self.assertTrue(infx.set_safely(self.card, True, self._write))
        self.assertEqual(self.writes, [True])
        self.assertTrue(proc.stopped)

    def test_si_la_salida_no_arranca_no_se_toca(self):
        proc = FakeProc()
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=False), \
             mock.patch.object(infx, "_start_silence", return_value=proc), \
             mock.patch.object(infx, "WAIT_RUNNING", 0.1):
            self.assertFalse(infx.set_safely(self.card, True, self._write))
        self.assertEqual(self.writes, [])
        self.assertTrue(proc.stopped)

    def test_con_micro_parado_lo_abre(self):
        # Entrada 69: cambiarlo con el micro parado deja la voz metálica.
        proc = FakeProc()
        estados = iter([False, False, True])
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=True), \
             mock.patch.object(infx, "capture_running", side_effect=lambda i: next(estados)), \
             mock.patch.object(infx, "_start_silence") as silence, \
             mock.patch.object(infx, "_start_capture", return_value=proc), \
             mock.patch.object(infx, "SETTLE", 0):
            self.assertTrue(infx.set_safely(self.card, True, self._write))
        silence.assert_not_called()
        self.assertEqual(self.writes, [True])
        self.assertTrue(proc.stopped)

    def test_si_el_micro_no_arranca_no_se_toca(self):
        proc = FakeProc()
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=True), \
             mock.patch.object(infx, "capture_running", return_value=False), \
             mock.patch.object(infx, "_start_capture", return_value=proc), \
             mock.patch.object(infx, "WAIT_RUNNING", 0.1):
            self.assertFalse(infx.set_safely(self.card, True, self._write))
        self.assertEqual(self.writes, [])
        self.assertTrue(proc.stopped)

    def test_efectos_de_voz_con_infx_encendido(self):
        nr = "FX: Noise Reduction Capture Switch"
        self.card.mixer.set(INFX, False)
        self.assertFalse(infx.needs_care(self.card, nr))
        self.card.mixer.set(INFX, True)
        self.assertTrue(infx.needs_care(self.card, nr))
        self.assertTrue(infx.needs_care(self.card, "VoiceFX Capture Switch"))
        self.assertFalse(infx.needs_care(self.card, "Wedge Angle Capture Volume"))
        with mock.patch.object(infx, "set_safely", return_value=True) as safe:
            self.assertTrue(self.card.set(nr, True))
        self.assertEqual(safe.call_args[0][3], nr)

    def test_efecto_de_voz_reinicia_infx(self):
        nr = "FX: Noise Reduction Capture Switch"
        self.card.mixer.set(INFX, True)
        self.card.mixer.set(nr, False)
        orden = []
        real = self.card.mixer.set
        def spy(n, v):
            orden.append((n, v))
            real(n, v)
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=True), \
             mock.patch.object(infx, "capture_running", return_value=True), \
             mock.patch.object(infx, "SETTLE", 0), \
             mock.patch.object(self.card.mixer, "set", side_effect=spy):
            self.assertTrue(self.card.set(nr, True))
        self.assertEqual(orden, [(nr, True), (INFX, False), (INFX, True)])

    def test_reset_al_arrancar(self):
        orden = []
        real = self.card.mixer.set
        def spy(n, v):
            orden.append((n, v))
            real(n, v)
        self.card.mixer.set(INFX, False)
        with mock.patch.object(self.card.mixer, "set", side_effect=spy):
            self.assertTrue(infx.reset(self.card))
        self.assertEqual(orden, [])          # apagado: no se toca
        self.card.mixer.set(INFX, True)
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=True), \
             mock.patch.object(infx, "capture_running", return_value=True), \
             mock.patch.object(infx, "SETTLE", 0), \
             mock.patch.object(self.card.mixer, "set", side_effect=spy):
            self.assertTrue(infx.reset(self.card))
        self.assertEqual(orden, [(INFX, False), (INFX, True)])

    def test_cambio_en_el_chip_reinicia_infx_una_vez(self):
        from gi.repository import GLib
        self.card.mixer.set(INFX, True)
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(C.Card, "INFX_RESET_DELAY_MS", 50), \
             mock.patch.object(infx, "reset") as reset:
            for v in (3, 4, 5):     # como al mover un deslizador
                self.card.set("EQ Band0 Playback Volume", v)
            loop = GLib.MainLoop()
            GLib.timeout_add(300, loop.quit)
            loop.run()
        self.assertEqual(reset.call_count, 1)

    def test_sin_pw_cat_no_se_toca(self):
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(infx, "playback_running", return_value=False), \
             mock.patch.object(infx, "_start_silence", return_value=None):
            self.assertFalse(infx.set_safely(self.card, True, self._write))
        self.assertEqual(self.writes, [])

    def test_mismo_valor_no_escribe(self):
        with mock.patch.object(infx, "_start_silence") as start:
            self.assertTrue(infx.set_safely(self.card, False, self._write))
        start.assert_not_called()
        self.assertEqual(self.writes, [])


class SalidaEsperada(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()
        self.card.set(C.AUTO_DETECT, True)

    def test_altavoces_con_auriculares_enchufados_es_un_fallo(self):
        # Lo que pasó al reiniciar WirePlumber (Entrada 63).
        self.card.mixer.set(C.HP_JACK, True)
        self.card.set(C.OUTPUT_SELECT, "Speakers")
        cfg = {"output_mode": "Headphone", "auto_detect": True}
        self.assertFalse(C.outputs_ok(self.card, cfg))
        self.card.set(C.OUTPUT_SELECT, "Headphone")
        self.assertTrue(C.outputs_ok(self.card, cfg))

    def test_auriculares_desenchufados_no_se_fuerza(self):
        self.card.mixer.set(C.HP_JACK, False)
        self.card.set(C.OUTPUT_SELECT, "Speakers")
        self.assertTrue(C.outputs_ok(self.card, {"output_mode": "Headphone", "auto_detect": True}))

    def test_deteccion_apagada_es_un_fallo(self):
        self.card.set(C.AUTO_DETECT, False)
        self.assertFalse(C.outputs_ok(self.card, {"output_mode": "Headphone", "auto_detect": True}))


class ReposicionDeUbuntu(unittest.TestCase):
    def test_aviso_y_arreglo(self):
        card = C.Card()
        with mock.patch.dict(os.environ, {"AE5_SIMULAR_REPOSICION": "1"}):
            st = C.Status(card)
            self.assertTrue(st.ubuntu_restore)
            self.assertTrue(any("Ubuntu repone" in t for _g, t in st.problems()))
            fx = next(f for f in fixes.build(card, st) if f.id == "no-alsa-restore")
            self.assertTrue(fx.needed())
        st = C.Status(card)
        self.assertFalse(st.ubuntu_restore)
        fx = next(f for f in fixes.build(card, st) if f.id == "no-alsa-restore")
        self.assertFalse(fx.needed())

    def test_ordenes(self):
        self.assertIn("systemctl mask alsa-restore.service alsa-state.service", fixes._NO_RESTORE_SCRIPT)
        self.assertIn("mv -f /var/lib/alsa/asound.state /var/lib/alsa/asound.state.ae5-control.bak",
                      fixes._NO_RESTORE_SCRIPT)
        self.assertIn("systemctl unmask", fixes._RESTORE_SCRIPT)


class TarjetaSinSalida(unittest.TestCase):
    def test_integrada_apagada(self):
        import json
        from ae5control import pipewire
        dump = [
            {"id": 52, "type": "PipeWire:Interface:Device", "info": {"props": {
                "media.class": "Audio/Device", "device.description": "AE-5"}}},
            {"id": 53, "type": "PipeWire:Interface:Device", "info": {"props": {
                "media.class": "Audio/Device", "device.description": "Starship/Matisse HD Audio Controller"}}},
            {"id": 34, "type": "PipeWire:Interface:Node", "info": {"props": {
                "media.class": "Audio/Sink", "device.id": 52}}},
        ]
        with mock.patch.object(system, "simulated", return_value=False), \
             mock.patch.object(system, "run", return_value=(0, json.dumps(dump), "")):
            self.assertEqual(pipewire.idle_devices(), ["Starship/Matisse HD Audio Controller"])


if __name__ == "__main__":
    unittest.main()
