# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del micrófono con la tarjeta simulada. Ejecutar: python3 -m unittest discover tests"""
import json
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import alsa, card as C, profiles  # noqa: E402

VOICEFX = "VoiceFX Capture Switch"


class Microfono(unittest.TestCase):
    def setUp(self):
        self.card = C.Card()

    def test_cambio_de_voz_es_lista(self):
        # Como en el equipo (diagnostico/microfono_1.txt, 21-12-2026): 14 voces.
        ci = self.card.info_of(VOICEFX)
        self.assertEqual(ci.type, alsa.TYPE_ENUMERATED)
        self.assertEqual(len(ci.items), 14)
        self.assertEqual(self.card.get(VOICEFX), "Neutral")
        self.card.set(VOICEFX, "Robot")
        self.assertEqual(self.card.get(VOICEFX), "Robot")

    def test_perfil_antiguo_con_si_no(self):
        self.card.set(VOICEFX, "Neutral")
        profiles._file("viejo").write_text(json.dumps(
            {"name": "viejo", "version": 1, "controls": {VOICEFX: True, "Input Source": "Microphone"}}))
        profiles.apply(self.card, "viejo")
        self.assertEqual(self.card.get(VOICEFX), "Neutral")   # el True no se aplica

    def test_perfil_no_toca_la_voz(self):
        # Desde la 0.8.10 los efectos de voz no van en los perfiles (petición del usuario).
        self.card.set(VOICEFX, "Orc")
        profiles.save(self.card, "orco")
        self.assertNotIn(VOICEFX, profiles.load("orco")["controls"])
        self.card.set(VOICEFX, "Robot")
        profiles.apply(self.card, "orco")
        self.assertEqual(self.card.get(VOICEFX), "Robot")

    def test_prueba_del_micro_simulada(self):
        from ae5control import mictest
        fases = []
        mictest.run(self.card.index, fases.append)
        self.assertEqual(fases, ["record", "play", "done"])

    def test_infx_no_cambia_con_perfiles(self):
        infx = "Enable InFX Capture Switch"
        self.card.set(infx, False)
        profiles.save(self.card, "sin_infx")
        self.assertNotIn(infx, profiles.load("sin_infx")["controls"])
        self.card.set(infx, True)
        profiles.apply(self.card, "sin_infx")
        self.assertTrue(self.card.get(infx))
        # perfil antiguo (antes de la 0.8.10) que sí lo guardaba
        profiles._file("antiguo").write_text(json.dumps(
            {"name": "antiguo", "version": 1, "controls": {infx: False}}))
        profiles.apply(self.card, "antiguo")
        self.assertTrue(self.card.get(infx))
        self.assertIn(infx, profiles.capture(self.card))   # «Lo último» sí lo guarda


if __name__ == "__main__":
    unittest.main()
