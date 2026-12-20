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
                 eq=[12.0] * 10, target="x")
        self.check(s)
        c = softfx.controls(s)
        self.assertAlmostEqual(c["preL:Mult"], 10 ** (-12 / 20), places=5)

    def test_eq_apagado(self):
        s = softfx.settings()
        s.update(eq=[6.0] * 10, eq_on=False)
        c = softfx.controls(s)
        self.assertEqual(c["eqL0:Gain"], 0.0)


if __name__ == "__main__":
    unittest.main()
