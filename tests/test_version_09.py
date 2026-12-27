# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo nuevo de la 0.9: luces LED, tarjetas apagadas y ancho del contenido."""

import os
import tempfile
import unittest
from unittest import mock

os.environ["AE5_SIMULAR"] = "1"

from ae5control import alsa, card as C, config, keeper, lights, pipewire  # noqa: E402


class Base(unittest.TestCase):
    LUCES = "1"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d.name, "AE5_SIMULAR_LUCES": self.LUCES})
        p.start()
        self.addCleanup(p.stop)
        self.card = C.Card()


class SinLuces(Base):
    LUCES = "0"

    def test_kernel_sin_controles(self):
        self.assertFalse(lights.available(self.card))
        self.assertFalse(lights.apply(self.card, "card", lights.settings({}, "card")))
        self.assertFalse(lights.apply(self.card, "strip", lights.settings({}, "strip")))
        self.assertEqual(lights.restore(self.card, {"lights": {"card": {}, "strip": {}}}), [])


class Luces(Base):
    def test_tarjeta(self):
        v = {"on": True, "brightness": 50, "colors": ["#ff0000", "#00ff00", "#0000ff", "#ffffff", "#000000"]}
        self.assertTrue(lights.apply(self.card, "card", v))
        self.assertEqual(self.card.mixer.get_all(lights.CARD),
                         [128, 0, 0, 0, 128, 0, 0, 0, 128, 128, 128, 128, 0, 0, 0])
        lights.apply(self.card, "card", dict(v, on=False))
        self.assertEqual(self.card.mixer.get_all(lights.CARD), [0] * 15)

    def test_tira(self):
        v = {"on": True, "brightness": 100, "colors": ["#102030"], "count": 24}
        self.assertTrue(lights.apply(self.card, "strip", v))
        self.assertEqual(self.card.mixer.get(lights.STRIP_COUNT), 24)
        self.assertEqual(self.card.mixer.get_all(lights.STRIP), [16, 32, 48] * 100)

    def test_sin_elegir_nada_no_se_tocan(self):
        with mock.patch.object(self.card.mixer, "set_bytes") as w:
            self.assertEqual(lights.restore(self.card, config.load()), [])
        w.assert_not_called()

    def test_apagadas_al_iniciar_se_mandan_de_verdad(self):
        """El driver recuerda ceros al arrancar y no escribe un valor que ya recuerda."""
        lights.store("card", dict(lights.settings({}, "card"), on=False))
        with mock.patch.object(self.card.mixer, "set_bytes", wraps=self.card.mixer.set_bytes) as w:
            self.assertEqual(lights.restore(self.card, config.load()), ["card"])
        self.assertEqual([c.args[1] for c in w.call_args_list], [[1] + [0] * 14, [0] * 15])

    def test_guardian_las_repone(self):
        lights.store("strip", dict(lights.settings({}, "strip"), count=7))
        k = keeper.Keeper()
        k.card = self.card
        with mock.patch.object(keeper, "log"):
            k._initial()
        self.assertEqual(self.card.mixer.get(lights.STRIP_COUNT), 7)

    def test_ajustes_estropeados(self):
        v = lights.settings({"lights": {"strip": {"colors": ["rojo"], "count": 9999, "brightness": "x"}}}, "strip")
        self.assertEqual(v, {"on": True, "brightness": 100, "colors": [lights.RED], "count": 100})

    def test_no_salen_en_otras_paginas(self):
        self.assertFalse([c.name for c in self.card.mixer_controls() if "LED" in c.name])
        with self.assertRaises(alsa.AlsaError):
            self.card.mixer.set_bytes(lights.CARD, [0])


class TarjetasApagadas(unittest.TestCase):
    """La de la placa madre del usuario (diagnostico/tarjetas_spotify_1.txt), resumida."""
    DUMP = [{"id": 53, "type": "PipeWire:Interface:Device", "info": {
        "props": {"media.class": "Audio/Device", "device.description": "Starship/Matisse HD Audio Controller",
                  "device.bus": "pci", "alsa.mixer_name": "Realtek ALC887-VD"},
        "params": {"EnumProfile": [
            {"index": 0, "name": "off", "priority": 0},
            {"index": 1, "name": "output:analog-stereo+input:analog-stereo", "priority": 6565},
            {"index": 2, "name": "output:analog-stereo", "priority": 6500},
            {"index": 4, "name": "pro-audio", "priority": 1}]}}}]

    def test_nombre_y_perfil(self):
        with mock.patch("ae5control.system.simulated", return_value=False):
            d, = pipewire.idle_devices(self.DUMP)
        self.assertEqual((d.id, d.profile), (53, 1))
        self.assertIn("Realtek ALC887-VD", d.name)

    def test_encender_no_lo_deja_guardado(self):
        with mock.patch("ae5control.system.simulated", return_value=False), \
                mock.patch("ae5control.system.run", return_value=(0, "", "")) as r:
            self.assertTrue(pipewire.wake_device(pipewire.Idle(53, "x", 1)))
        self.assertEqual(r.call_args.args[0],
                         ["pw-cli", "set-param", "53", "Profile", '{ "index": 1, "save": false }'])

    def test_encendida_sale_con_su_nombre(self):
        node = {"id": 70, "type": "PipeWire:Interface:Node", "info": {"props": {
            "media.class": "Audio/Sink", "node.name": "alsa_output.pci", "device.id": 53, "api.alsa.card": 3,
            "node.description": "Starship/Matisse HD Audio Controller Estéreo analógico",
            "device.profile.description": "Estéreo analógico"}}}
        with mock.patch("ae5control.system.simulated", return_value=False):
            (n,), _default = pipewire.nodes("Audio/Sink", self.DUMP + [node])
            self.assertEqual(pipewire.idle_devices(self.DUMP + [node]), [])
        self.assertTrue(n.description.endswith("(Realtek ALC887-VD) Estéreo analógico"))


class Spotify(unittest.TestCase):
    def orders(self, player):
        with mock.patch("ae5control.system.simulated", return_value=False), \
                mock.patch("ae5control.system.run", return_value=(0, "", "")) as r:
            pipewire.set_volume(88, 0.3, player)
        return [c.args[0] for c in r.call_args_list]

    def test_se_le_pide_a_el_y_a_pipewire(self):
        a, b = self.orders(pipewire.PLAYERS["Spotify"])
        self.assertEqual((a[0], a[3], a[-3:]), ("busctl", "org.mpris.MediaPlayer2.spotify", ["Volume", "d", "0.30"]))
        self.assertEqual(b, ["wpctl", "set-volume", "88", "0.30"])

    def test_los_demas_solo_pipewire(self):
        self.assertEqual([o[0] for o in self.orders(None)], ["wpctl"])
        for name, player in (("Spotify", "org.mpris.MediaPlayer2.spotify"), ("VLC media player", None)):
            o = {"id": 1, "info": {}}
            self.assertEqual(pipewire._app_node(o, {}, {"application.name": name}).player, player)


if __name__ == "__main__":
    unittest.main()
