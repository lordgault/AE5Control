# SPDX-License-Identifier: GPL-3.0-or-later
"""Al desenchufar y enchufar, PipeWire elige «Auriculares / …», que silencia la
toma trasera (Registro, Entrada 107)."""

import os
import tempfile
import unittest
from unittest import mock

os.environ["AE5_SIMULAR"] = "1"

from ae5control import card as C, keeper, pipewire  # noqa: E402

HEADPHONES = "analog-output-headphones;output-headphones"


def device(route):
    """Lo que dio pw-dump en el equipo (diagnostico/tomas_1.txt), resumido."""
    names = [("Input", "analog-input-mic"), ("Input", "analog-input-linein"), ("Output", pipewire.LINEOUT),
             ("Output", "analog-output-lineout;output-headphones"), ("Output", HEADPHONES)]
    return [{"id": 52, "type": "PipeWire:Interface:Device", "info": {
                "props": {"device.api": "alsa", "api.alsa.card": 0},
                "params": {"Route": [{"direction": "Output", "name": route}],
                           "EnumRoute": [{"index": i, "direction": d, "name": n} for i, (d, n) in enumerate(names)],
                           "Profile": [{"name": "output:analog-stereo+input:analog-stereo"}]}}},
            {"id": 34, "type": "PipeWire:Interface:Node", "info": {
                "props": {"media.class": "Audio/Sink", "node.name": "ae5", "device.id": 52}}}]


class Ruta(unittest.TestCase):
    def test_orden_de_wpctl(self):
        run = mock.Mock(return_value=(0, "", ""))
        with mock.patch("ae5control.system.simulated", return_value=False), \
                mock.patch("ae5control.pipewire.dump", return_value=(device(HEADPHONES), "")), \
                mock.patch("ae5control.system.run", run):
            st = pipewire.state(0)
            self.assertTrue(st.headphones_route)
            self.assertTrue(pipewire.use_lineout(st))
            run.assert_called_once_with(["wpctl", "set-route", "34", "2"])
            st.profile = "output:iec958-stereo+input:analog-stereo"     # salida óptica: no se toca
            self.assertFalse(pipewire.use_lineout(st))


class Guardian(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for p in (mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d.name}),
                  mock.patch("ae5control.keeper.pipewire.state", side_effect=lambda _i: self.pw),
                  mock.patch("ae5control.keeper.pipewire.use_lineout", return_value=True),
                  mock.patch("ae5control.keeper.GLib.timeout_add"), mock.patch("ae5control.keeper.log")):
            m = p.start()
            self.addCleanup(p.stop)
            if getattr(p, "attribute", "") == "use_lineout":
                self.use = m
            elif getattr(p, "attribute", "") == "timeout_add":
                self.timeout = m
        self.pw = pipewire.PwState()
        self.pw.ok, self.pw.routes = True, [HEADPHONES]
        self.k = keeper.Keeper()
        self.k.card = C.Card()

    def test_corrige_la_ruta(self):
        self.k._keep_sound()
        self.use.assert_not_called()              # «Front» encendido: nada que hacer
        self.k.card.set(C.FRONT_SW, False)
        self.k._keep_sound()
        self.use.assert_called_once_with(self.pw)

    def test_silenciada_a_proposito_no_se_toca(self):
        self.pw.routes = [pipewire.LINEOUT]
        self.k.card.set(C.FRONT_SW, False)
        self.k._keep_sound()
        self.use.assert_not_called()

    def test_no_insiste_sin_fin_y_vuelve_a_probar_al_enchufar(self):
        self.k.card.set(C.FRONT_SW, False)
        for _i in range(20):
            self.k._keep_sound()
        self.assertEqual(self.use.call_count, keeper.Keeper.ROUTE_TRIES)
        self.k.card.mixer.set(C.HP_JACK, False)
        self.k._keep_sound()
        self.assertEqual(self.use.call_count, keeper.Keeper.ROUTE_TRIES + 1)

    def test_ganancia_al_enchufar_el_micro(self):
        for on in (True, False):
            self.k.card.mixer.set("Mic Jack", on)
            self.k._keep_sound()
        self.timeout.assert_not_called()
        self.k.card.mixer.set("Mic Jack", True)
        self.k._keep_sound()
        self.timeout.assert_called_once()


class Nombre(unittest.TestCase):
    def test_cuando_arranca_como_audigy(self):
        self.assertEqual(pipewire.short_description(
            "CA0132 Sound Core3D [Sound Blaster Recon3D / Z-Series / Sound BlasterX AE-5 Plus] "
            "(SB1570 SB Audigy Fx) Estéreo analógico"), "Sound BlasterX AE-5 Plus Estéreo analógico")


if __name__ == "__main__":
    unittest.main()
