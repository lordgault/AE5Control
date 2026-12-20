# SPDX-License-Identifier: GPL-3.0-or-later
"""Aviso de programas que usan la AE-5 por ALSA saltándose PipeWire."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ae5control import alsa_users as U  # noqa: E402


def fake_proc(root, pid, comm, targets):
    d = Path(root, str(pid))
    (d / "fd").mkdir(parents=True)
    (d / "comm").write_text(comm + "\n")
    for i, t in enumerate(targets):
        os.symlink(t, d / "fd" / str(i))


class AlsaDirecto(unittest.TestCase):
    def test_procesos(self):
        with tempfile.TemporaryDirectory() as root:
            fake_proc(root, 100, "pipewire", ["/dev/snd/pcmC0D0c", "/dev/snd/pcmC0D0p"])
            fake_proc(root, 200, "obs", ["/dev/snd/pcmC0D0c", "/dev/snd/controlC0"])
            fake_proc(root, 300, "ae5-control", ["/dev/snd/controlC0"])
            fake_proc(root, 400, "audacity", ["/dev/snd/pcmC1D0p"])
            self.assertEqual(U.direct_users(0, proc_root=root), [(200, "obs", "c")])
            self.assertEqual(U.direct_users(1, proc_root=root), [(400, "audacity", "p")])
            self.assertEqual(U.direct_users(None, proc_root=root), [])

    def test_obs(self):
        with tempfile.TemporaryDirectory() as home:
            sc = Path(home, ".config/obs-studio/basic/scenes")
            sc.mkdir(parents=True)
            sc.joinpath("Sin_titulo.json").write_text(json.dumps({"name": "Sin título", "sources": [
                {"id": "alsa_input_capture", "name": "Micro", "settings": {"device_id": "front:CARD=Creative,DEV=0"}},
                {"id": "alsa_input_capture", "name": "Otra", "settings": {"device_id": "front:CARD=Creative2,DEV=0"}},
                {"id": "alsa_input_capture", "name": "A mano", "settings": {"device_id": "__custom__",
                                                                             "custom_pcm": "plughw:0,0"}},
                {"id": "pulse_input_capture", "name": "Audio", "settings": {"device_id": "alsa_input.pci"}},
            ]}))
            sc.joinpath("roto.json").write_text("{")
            self.assertEqual(U.obs_alsa_sources("Creative", 0, home=home),
                             [("Sin título", "Micro"), ("Sin título", "A mano")])
            self.assertEqual(U.obs_alsa_sources("Otra", 5, home=home), [])


if __name__ == "__main__":
    unittest.main()
