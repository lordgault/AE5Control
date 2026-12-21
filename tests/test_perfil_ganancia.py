# SPDX-License-Identifier: GPL-3.0-or-later
"""Los perfiles no cambian la ganancia del micrófono (versión 0.8.15)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["AE5_SIMULAR"] = "1"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["XDG_CONFIG_HOME"]

from ae5control import profiles  # noqa: E402
from ae5control.card import Card, MIC_BOOST  # noqa: E402


class PerfilGanancia(unittest.TestCase):
    def test_no_se_guarda_ni_se_pone(self):
        c = Card()
        profiles.save(c, "Prueba")
        self.assertNotIn(MIC_BOOST, profiles.load("Prueba")["controls"])
        # Un perfil viejo que sí la lleva: no se aplica.
        f = profiles._file("Viejo")
        f.write_text(json.dumps({"name": "Viejo", "version": 1, "controls": {MIC_BOOST: "0 dB"}}))
        antes = c.get(MIC_BOOST)
        profiles.apply(c, "Viejo")
        self.assertEqual(c.get(MIC_BOOST), antes)


if __name__ == "__main__":
    unittest.main()
