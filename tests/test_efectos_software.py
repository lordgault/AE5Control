# SPDX-License-Identifier: GPL-3.0-or-later
"""Grafo de los efectos por software (filter-chain de PipeWire)."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import softfx  # noqa: E402

# Filtros propios («builtin») de PipeWire 1.6.2 y sus puertos de audio.
PORTS = {
    "copy": ({"In"}, {"Out"}), "linear": ({"In"}, {"Out"}), "invert": ({"In"}, {"Out"}),
    "sqrt": ({"In"}, {"Out"}), "recip": ({"In"}, {"Out"}), "clamp": ({"In"}, {"Out"}),
    "mixer": ({f"In {i}" for i in range(1, 9)}, {"Out"}), "mult": ({f"In {i}" for i in range(1, 9)}, {"Out"}),
}
for bq in ("bq_lowshelf", "bq_highshelf", "bq_peaking", "bq_lowpass"):
    PORTS[bq] = ({"In"}, {"Out"})


class EfectosSoftware(unittest.TestCase):
    def check(self, s):
        g = softfx.graph(s)
        labels = {n["name"]: n["label"] for n in g["nodes"]}
        self.assertEqual(len(labels), len(g["nodes"]), "nombres repetidos")
        used_inputs = []
        for ln in g["links"]:
            on, op = ln["output"].split(":", 1)
            inn, ip = ln["input"].split(":", 1)
            self.assertIn(op, PORTS[labels[on]][1], ln)
            self.assertIn(ip, PORTS[labels[inn]][0], ln)
            used_inputs.append(ln["input"])
        # Cada entrada de un filtro recibe un solo enlace (para juntar hay que usar el mezclador).
        self.assertEqual(len(used_inputs), len(set(used_inputs)))
        for p in g["inputs"] + g["outputs"]:
            self.assertIn(p.split(":", 1)[0], labels)
        # Controles dentro de los márgenes que da PipeWire (vistos con pw-dump, PropInfo).
        for k, v in softfx.controls(s).items():
            node, ctl = k.split(":", 1)
            self.assertIn(node, labels, k)
            if labels[node] == "mixer":
                self.assertTrue(0 <= v <= 10, k)
            elif labels[node] == "linear":
                self.assertTrue(-10 <= v <= 10, k)
            elif ctl == "Gain":
                self.assertTrue(-120 <= v <= 20, k)
        txt = softfx.conf_text(s, "prueba")
        self.assertIn('"node.name" = "ae5control_fx"', txt)
        self.assertEqual(txt.count("{"), txt.count("}"))
        self.assertEqual(txt.count("["), txt.count("]"))

    def test_por_defecto(self):
        self.check(softfx.settings())

    def test_al_maximo(self):
        s = softfx.settings()
        s.update(bass=12.0, voice=9.0, clarity=9.0, width=1.0, leveler=True, leveler_level=100,
                 eq=[12.0] * 10, target="x", enabled=True)
        self.check(s)
        c = softfx.controls(s)
        self.assertAlmostEqual(c["preL:Mult"], 10 ** (-12 / 20), places=5)

    def test_eq_apagado(self):
        s = softfx.settings()
        s.update(eq=[6.0] * 10, eq_on=False, enabled=True)
        c = softfx.controls(s)
        self.assertEqual(c["eqL0:Gain"], 0.0)

    def test_desactivados_neutro(self):
        # Desactivados con el filtro en marcha: todo a cero, sin quitar la salida virtual.
        s = softfx.settings()
        s.update(bass=9.0, width=1.0, leveler=True, eq=[6.0] * 10, enabled=False)
        c = softfx.controls(s)
        self.assertEqual((c["bassL:Gain"], c["eqR5:Gain"], c["wideL:Gain 2"], c["preL:Mult"]), (0.0, 0.0, 0.0, 1.0))
        self.assertEqual((c["lvclamp:Min"], c["lvclamp:Max"]), (1.0, 1.0))

    def test_perfiles_por_tarjeta(self):
        from ae5control import profiles
        s = softfx.settings()
        s.update(bass=7.0)
        profiles.soft_save("Juegos", "alsa_output.usb-Razer", "Razer Barracuda X 2.4", s)
        profiles.soft_save("Juegos", "alsa_output.hdmi", "HDMI", s)
        self.assertEqual(len(profiles.soft_list()), 2)
        razer = profiles.soft_list("alsa_output.usb-Razer")
        self.assertEqual([(e["name"], e["label"]) for e in razer], [("Juegos", "Razer Barracuda X 2.4")])
        self.assertNotIn("Juegos", profiles.list_profiles())   # no se mezclan con los de la AE-5
        # el último guardado o puesto queda marcado como activo en su tarjeta
        self.assertTrue(profiles.soft_is_active(razer[0]))
        groups = {c: es for c, _l, es in profiles.soft_groups(("alsa_output.usb-Nuevo", "Nuevo"))}
        self.assertEqual(set(groups), {"alsa_output.usb-Razer", "alsa_output.hdmi", "alsa_output.usb-Nuevo"})
        self.assertTrue(all(es[0].get("flat") for es in groups.values()))   # «Plano» siempre delante
        self.assertEqual(len(groups["alsa_output.usb-Nuevo"]), 1)
        profiles.soft_delete(razer[0])
        self.assertEqual(len(profiles.soft_list()), 1)
        self.assertIsNone(profiles.soft_active("alsa_output.usb-Razer"))


if __name__ == "__main__":
    unittest.main()
