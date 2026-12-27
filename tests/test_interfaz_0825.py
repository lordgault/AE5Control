# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que hay detrás de la interfaz de la 0.8.25: temas de los perfiles, curva
del ecualizador, mezclador y tarjeta silenciada."""

import json
import os
import tempfile
import unittest
from unittest import mock

os.environ["AE5_SIMULAR"] = "1"

from ae5control import card as C, config, fixes, pipewire, profiles, softfx  # noqa: E402


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.dir.name})
        p.start()
        self.addCleanup(p.stop)
        self.card = C.Card()

    def themes(self):
        return {t: dict(items) for t, _title, items in profiles.by_theme()}


class Temas(ConCarpeta):
    def test_cada_predeterminado_en_su_tema(self):
        profiles.ensure_factory(self.card)
        profiles.save(self.card, "Mío")
        t = self.themes()
        self.assertEqual([len(t[k]) for k in ("games", "music", "movies")], [2, 6, 2])
        self.assertEqual(list(t["user"]), ["Mío"])
        self.assertTrue(all(note for k in ("games", "music", "movies") for note in t[k].values()))

    def test_cambiado_sigue_en_su_tema_sin_descripcion(self):
        profiles.ensure_factory(self.card)
        name = profiles.factory_profiles()["rock"][0]
        self.card.set(C.EQ_PRESET, "Pop")
        profiles.save(self.card, name)
        self.assertEqual(self.themes()["music"][name], "")

    def test_marca_los_del_deb_de_prueba(self):
        profiles.ensure_factory(self.card)
        names = {fid: v[0] for fid, v in profiles.factory_profiles().items()}
        for fid, name in names.items():      # como los dejó la primera 0.8.25: sin marca
            p = profiles._file(name)
            data = json.loads(p.read_text())
            del data["factory"]
            if fid == "rock":
                data["controls"][C.EQ_PRESET] = "Jazz"   # este ya es del usuario
            p.write_text(json.dumps(data))
        self.assertEqual(len(self.themes()["user"]), 10)
        profiles.ensure_factory(self.card)
        self.assertEqual(list(self.themes()["user"]), [names["rock"]])


    def test_actualiza_las_curvas_del_deb_de_prueba(self):
        profiles.ensure_factory(self.card)
        for name, preset in (("Rock", "Rock"), ("Pop", "Pop")):     # como los dejó la 0.8.25 de prueba
            p = profiles._file(name)
            data = json.loads(p.read_text())
            data["controls"] = profiles._fx(preset=preset)
            if name == "Pop":
                data["controls"][C.EQ_ON] = False                   # cambiado por el usuario: no se toca
            p.write_text(json.dumps(data))
        profiles.ensure_factory(self.card)
        self.assertEqual(profiles.load("Rock")["controls"][C.EQ_PRESET], "Flat")
        self.assertEqual(profiles.load("Rock")["controls"][C.EQ_BANDS[9]], C.EQ_ZERO + 6)
        self.assertEqual(profiles.load("Pop")["controls"][C.EQ_PRESET], "Pop")

    def test_las_curvas_de_musica(self):
        curves = {fid: profiles._strong(p) for fid, p in profiles.MUSIC.items()}
        self.assertEqual(curves["classical"], [-4, 6, 6, 2, -4, -4, -4, -4, 2, 2])
        for c in curves.values():
            self.assertLessEqual(max(c), profiles.MAX_BOOST)
            self.assertLess(abs(sum(c)) / 10, 1)      # volumen parecido


class PerfilPuesto(ConCarpeta):
    """La marca seguía en Rock al mover una banda (Patrick, 23-12-2026)."""

    def setUp(self):
        super().setUp()
        profiles.ensure_default(self.card)       # «Plano»
        profiles.ensure_factory(self.card)
        self.put("Rock")

    def put(self, name):
        self.assertEqual(profiles.apply(self.card, name), [])
        config.save(dict(config.load(), active_profile=name))

    def test_cada_uno_se_reconoce(self):
        for name in profiles.list_profiles():
            self.put(name)
            self.assertEqual(profiles.current(self.card), (name, False))

    def test_mover_una_banda_y_volver(self):
        old = self.card.eq_curve()[3]
        self.card.set_eq_band(3, 9)
        self.assertEqual(profiles.current(self.card), ("Rock", True))
        self.card.set_eq_band(3, old)
        self.assertEqual(profiles.current(self.card), ("Rock", False))

    def test_poner_a_cero_es_plano(self):
        self.card.set(C.EQ_PRESET, "Flat")
        self.assertEqual(profiles.current(self.card), ("Plano", False))

    def test_apagar_los_efectos_es_plano(self):
        self.card.set(profiles.OUTFX, False)
        self.assertEqual(profiles.current(self.card), ("Plano", False))

    def test_lo_que_no_se_oye_no_cuenta(self):
        self.card.set("FX: X-Bass Playback Volume", 12)      # X-Bass está apagado en Rock
        self.assertEqual(profiles.current(self.card), ("Rock", False))
        self.card.set("FX: X-Bass Playback Switch", True)
        self.assertEqual(profiles.current(self.card), ("Rock", True))

    def test_guardado_por_el_usuario(self):
        self.card.set_eq_band(0, 5)
        profiles.save(self.card, "Mío")
        self.assertEqual(profiles.current(self.card), ("Mío", False))

    def test_sin_perfil(self):
        self.card.set_eq_band(0, 5)
        config.save(dict(config.load(), active_profile="borrado"))
        self.assertEqual(profiles.current(self.card), (None, False))

    def test_por_software(self):
        s = dict(softfx.settings(), enabled=True, bass=6.0)
        profiles.soft_save("Pelis", "usb", "USB", s)
        softfx.save_settings(s)
        self.assertEqual(profiles.soft_current("usb"), ("Pelis", False))
        softfx.save_settings(dict(s, bass=3.0))
        self.assertEqual(profiles.soft_current("usb"), ("Pelis", True))
        softfx.save_settings(dict(s, bass=0.0))
        self.assertEqual(profiles.soft_current("usb"), ("", False))


class Curva(ConCarpeta):
    def test_ensena_la_del_preset(self):
        self.card.set(C.EQ_PRESET, "Rock")
        self.assertEqual(self.card.eq_curve(), list(C.EQ_PRESETS["Rock"]))

    def test_todos_los_presets_del_driver(self):
        self.assertEqual(set(self.card.info_of(C.EQ_PRESET).items), set(C.EQ_PRESETS))

    def test_mover_una_banda_parte_del_preset(self):
        self.card.set(C.EQ_PRESET, "Rock")
        self.assertTrue(self.card.set_eq_band(0, 5))
        self.assertEqual(self.card.get(C.EQ_PRESET), "Flat")
        self.assertEqual(self.card.eq_curve(), [5, -1, 1, 2, -1, -1, 0, 0, 4, 4])

    def test_poner_a_cero_una_banda_del_preset(self):
        self.card.set(C.EQ_PRESET, "Rock")
        self.card.set_eq_band(9, 0)
        self.assertEqual(self.card.eq_curve()[8:], [4, 0])


def node(nid, media_class, name, volume=1.0, mute=False, **props):
    return {"id": nid, "type": "PipeWire:Interface:Node", "info": {
        "props": {"media.class": media_class, "node.name": name, **props},
        "params": {"Props": [{"volume": 1.0, "mute": mute, "channelVolumes": [volume, volume]}]}}}


class Mezclador(unittest.TestCase):
    def read(self, objs):
        with mock.patch("ae5control.system.simulated", return_value=False), \
                mock.patch("ae5control.pipewire.dump", return_value=(objs, "")):
            return pipewire.mixer()

    def test_programas_salidas_y_entradas(self):
        objs = [
            node(50, "Audio/Sink", "ae5", 0.125, True, **{"node.description": "AE-5 Estéreo",
                                                         "device.profile.description": "Estéreo"}),
            node(51, "Audio/Source", "micro"),
            node(52, "Audio/Sink", "ae5control_fx"),
            node(60, "Stream/Output/Audio", "ff", **{"application.name": "Firefox", "media.name": "YouTube"}),
            node(61, "Stream/Output/Audio", "ae5control_fx_out"),
            node(62, "Stream/Output/Audio", "pw-cat", **{pipewire.INTERNAL: True}),
            node(63, "Stream/Input/Audio", "grabadora"),
            {"type": "PipeWire:Interface:Metadata",
             "metadata": [{"key": "default.audio.sink", "value": {"name": "ae5"}}]},
        ]
        apps, outs, ins, d_out, d_in, _idle = self.read(objs)
        self.assertEqual([(a.description, a.detail) for a in apps], [("Firefox", "YouTube")])
        self.assertEqual([o.id for o in outs], [50, 52])
        self.assertEqual((outs[0].volume, outs[0].muted, outs[0].detail), (0.5, True, "Estéreo"))
        self.assertEqual([i.id for i in ins], [51])
        self.assertEqual((d_out, d_in), (50, None))

    def test_sin_datos(self):
        self.assertEqual(self.read([]), ([], [], [], None, None, []))
        self.assertEqual(pipewire._node_volume({}), (None, False))
        empty = {"params": {"Props": [{"mute": True, "channelVolumes": []}]}}
        self.assertEqual(pipewire._node_volume(empty), (1.0, True))


class Silenciada(ConCarpeta):
    def test_silenciar_no_es_una_averia(self):
        """PipeWire apaga «Front» al silenciar la salida (Registro, Entrada 102)."""
        self.card.set(C.FRONT_SW, False)
        self.assertTrue(fixes.FrontOn(self.card, C.Status(self.card)).needed())
        pipewire.set_mute(61, True)
        self.addCleanup(pipewire.set_mute, 61, False)
        st = C.Status(self.card)
        self.assertFalse([t for g, t in st.problems() if g == "error"])
        self.assertFalse(fixes.FrontOn(self.card, st).needed())


class Tomas(ConCarpeta):
    def test_las_cuatro_que_detecta(self):
        self.assertEqual([p for _n, p in self.card.jacks()], [True, True, False, False])


if __name__ == "__main__":
    unittest.main()
