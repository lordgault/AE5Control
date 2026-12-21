# SPDX-License-Identifier: GPL-3.0-or-later
"""find_card sin leer /proc/asound/cardN/codec#* (Registro, Entrada 70)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import system  # noqa: E402


class BuscarTarjeta(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(system, "simulated", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        self.tmp = Path(tempfile.mkdtemp())
        self.sys = self.tmp / "sys"
        self.proc = self.tmp / "proc"
        (self.proc / "card0").mkdir(parents=True)
        (self.proc / "card0" / "id").write_text("Creative\n")
        (self.proc / "cards").write_text(
            " 0 [Creative       ]: HDA-Intel - HDA Creative\n"
            "                      HDA Creative at 0xfcf00000 irq 160\n")
        # Si alguien lo lee, la prueba falla.
        (self.proc / "card0" / "codec#0").mkdir()

    def _hw(self, name, vendor, chip, sub):
        d = self.sys / name
        d.mkdir(parents=True)
        (d / "vendor_name").write_text(vendor + "\n")
        (d / "chip_name").write_text(chip + "\n")
        (d / "subsystem_id").write_text(sub + "\n")

    def test_por_sysfs(self):
        self._hw("hwC0D0", "Creative", "Sound BlasterX AE-5", "0x11020191")
        self._hw("hwC1D0", "Nvidia", "AD104 HDMI", "0x10de0000")
        info = system.find_card(str(self.sys), str(self.proc))
        self.assertEqual(info["index"], 0)
        self.assertEqual(info["id"], "Creative")
        self.assertEqual(info["codec"], "Creative Sound BlasterX AE-5")
        self.assertEqual(info["subsystem"], "0x11020191")

    def test_por_hdaudio(self):
        self._hw("hdaudioC0D0", "Creative", "Sound BlasterX AE-5", "0x11020191")
        info = system.find_card(str(self.sys), str(self.proc))
        self.assertEqual(info["codec"], "Creative Sound BlasterX AE-5")

    def test_sin_sysfs_usa_cards(self):
        info = system.find_card(str(self.sys), str(self.proc))
        self.assertEqual(info["index"], 0)
        self.assertEqual(info["id"], "Creative")


if __name__ == "__main__":
    unittest.main()
