# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de los arreglos de la versión 1.0. Ejecutar: python3 -m unittest discover tests"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp()
RUN = tempfile.mkdtemp()
os.environ.update(AE5_SIMULAR="1", XDG_CONFIG_HOME=os.path.join(TMP, "cfg"), HOME=os.path.join(TMP, "home"),
                  XDG_RUNTIME_DIR=RUN, AE5_LANG="es")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from ae5control import __version__, alsa, card as C, config, fixes, i18n, keeper, pipewire, profiles, softfx, system  # noqa: E402

VOL = "FX: Crystalizer Playback Volume"


class Chip(alsa.FakeMixer):
    """Imita al driver: apunta los valores y solo manda al chip los que cambian."""

    def __init__(self):
        super().__init__(0)
        self.chip = dict(self._vals)

    def set(self, name, value):
        ci, old = self._infos[name], self._vals[name]
        if ci.type == alsa.TYPE_ENUMERATED and isinstance(value, str) and value not in ci.items:
            raise ValueError(value)      # como Mixer.set
        super().set(name, value)
        if ci.type == alsa.TYPE_INTEGER and old == self._vals[name]:
            return
        self.chip[name] = self._vals[name]
        if name == C.EQ_PRESET:          # el preset cambia la curva entera
            self.chip.update({b: ("preset", value) for b in C.EQ_BANDS})

    def suspend(self):
        for n in self.chip:
            if n in C.RESEND:
                self.chip[n] = "fábrica"


def chip_card():
    c = C.Card()
    c.mixer = Chip()
    return c


class Configuracion(unittest.TestCase):
    def setUp(self):
        config.save({})

    def test_dos_procesos_no_se_pisan(self):
        a, b = config.load(), config.load()
        a["output_mode"] = "Speakers"
        config.save(a)
        b["language"] = "en"
        config.save(b)
        now = config.load()
        self.assertEqual((now["output_mode"], now["language"]), ("Speakers", "en"))

    def test_muchas_escrituras_a_la_vez(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1])\nfrom ae5control import config\n"
                "for i in range(150):\n c = config.load(); c['x' + sys.argv[2]] = i; config.save(c)")
        ps = [subprocess.Popen([sys.executable, "-c", code, ROOT, str(n)]) for n in range(3)]
        self.assertEqual([p.wait() for p in ps], [0, 0, 0])
        self.assertEqual([config.load()[f"x{n}"] for n in range(3)], [149] * 3)
        self.assertFalse(list(config.config_dir().glob("*.tmp")) + list(config.config_dir().glob(".*.tmp")))

    def test_archivo_estropeado(self):
        for text in ("null", "[]", '{"applied_fixes": 3, "tray": "x", "softfx": 1}', "{", "[" * 100000):
            (config.config_dir() / "config.json").write_text(text)
            self.assertEqual(config.load(), config.DEFAULTS)
            self.assertEqual(softfx.settings()["bass"], 0.0)


class Suspension(unittest.TestCase):
    def test_vuelve_a_mandar_lo_que_el_driver_no_repone(self):
        for preset, band in (("Flat", 30), ("Rock", 24)):
            c = chip_card()
            c.set(C.EQ_PRESET, preset)
            c.set(C.EQ_BANDS[2], band)
            c.set(VOL, 33)
            values, chip = dict(c.mixer._vals), dict(c.mixer.chip)
            c.mixer.suspend()
            self.assertEqual(c.resend(), [])
            self.assertEqual(c.mixer._vals, values)          # nada cambia para el usuario
            chip.pop("VoiceFX Capture Switch")               # «Neutral» es el valor de fábrica
            self.assertEqual({n: c.mixer.chip[n] for n in chip}, chip)

    def test_no_toca_los_interruptores_generales(self):
        self.assertFalse({"Enable OutFX Playback Switch", "Enable InFX Capture Switch"} & set(C.RESEND))

    def test_el_guardian_lo_nota(self):
        k = keeper.Keeper()
        k.card, k.first, k.last_snapshot = C.Card(), False, {}
        k.card.resend = mock.Mock(return_value=[])
        with mock.patch.object(keeper.GLib, "timeout_add_seconds") as t, mock.patch.object(keeper, "log"):
            k.step()
            t.assert_not_called()
            with mock.patch.object(system, "suspended_seconds", return_value=k.asleep + 60):
                k.step()
                k.step()
            t.assert_called_once_with(3, k._after_sleep)
            k._after_sleep()
        k.card.resend.assert_called_once()


class PresetDelPerfil(unittest.TestCase):
    """La lista «Preset» marca la curva del perfil puesto, o Flat si no trae ninguna."""

    def setUp(self):
        config.save({})
        self.c = chip_card()
        profiles.ensure_factory(self.c)

    def put(self, name):
        self.assertEqual(profiles.apply(self.c, name), [])
        cfg = config.load()
        cfg["active_profile"] = name
        config.save(cfg)
        return self.now()

    def now(self):
        return profiles.eq_choice(self.c, profiles.eq_choices(self.c))

    def test_perfiles(self):
        for name, ctrls in profiles.factory_profiles().values():
            self.assertEqual(self.put(name), ("profile", name) if ctrls[C.EQ_ON] else ("card", "Flat"))

    def test_a_mano_y_de_la_tarjeta(self):
        self.put("Rock")
        self.c.set_eq_band(0, 9)
        self.assertIsNone(self.now())
        self.c.set(C.EQ_PRESET, "Rock")
        self.assertEqual(self.now(), ("card", "Rock"))

    def test_elegir_la_curva_de_un_perfil(self):
        self.put("Juegos")
        before = profiles.capture(self.c)
        for name in ("Rock", "Jazz"):
            self.assertTrue(profiles.apply_eq(self.c, name))
            self.assertEqual(self.now(), ("profile", name))
        same = [n for n in before if n not in C.EQ_BANDS]
        self.assertEqual([self.c.get(n) for n in same], [before[n] for n in same])

    def test_dos_perfiles_con_la_misma_curva(self):
        self.put("Rock")
        profiles.save(self.c, "Mío")
        self.assertEqual(self.put("Mío"), ("profile", "Mío"))
        self.assertEqual(self.put("Rock"), ("profile", "Rock"))


class SinCortes(unittest.TestCase):
    """Surround y Dialog Plus se apagan con el nivel a 0, sin tocar su interruptor."""
    SW, VOL = "FX: Surround Playback Switch", "FX: Surround Playback Volume"

    def setUp(self):
        config.save({})
        self.c = chip_card()
        self.writes = []
        real = self.c.mixer.set
        self.c.mixer.set = lambda n, v: (self.writes.append(n), real(n, v))[1]

    def hw(self):
        return self.c.mixer.get(self.SW), self.c.mixer.get(self.VOL)

    def seen(self, card=None):
        card = card or self.c
        return card.get(self.SW), card.get(self.VOL)

    def test_apagar_y_encender(self):
        self.c.set(self.VOL, 67)
        self.c.set(self.SW, False)
        self.assertEqual((self.seen(), self.hw()), ((False, 67), (True, 0)))
        self.c.set(self.VOL, 50)                                  # mover la barra estando apagado
        self.assertEqual((self.seen(), self.hw()), ((False, 50), (True, 0)))
        other = C.Card()                                          # la ventana y el guardián ven lo mismo
        other.mixer = self.c.mixer
        self.assertEqual(self.seen(other), (False, 50))
        self.c.set(self.SW, True)
        self.assertEqual((self.seen(), self.hw()), ((True, 50), (True, 50)))
        self.assertNotIn(self.SW, self.writes)

    def test_nivel_cero_encendido(self):
        self.c.set(self.VOL, 0)
        self.assertEqual(self.seen(), (True, 0))

    def test_apagado_por_otro_programa(self):
        self.c.mixer.set(self.SW, False)
        self.assertEqual(self.seen(), (False, 40))
        self.c.set(self.SW, True)
        self.assertEqual((self.seen(), self.hw()), ((True, 40), (True, 40)))

    def test_todos_los_perfiles(self):
        profiles.ensure_factory(self.c)
        self.c.set(self.SW, True)
        self.c.set("FX: Dialog Plus Playback Switch", True)
        self.writes.clear()
        names = [name for name, _ctrls in profiles.factory_profiles().values()]
        last = None
        for n in [n for a in names for b in names for n in (a, b)]:
            if n != last:                 # volver a pulsar el mismo sí los manda otra vez, a propósito
                self.assertEqual(profiles.apply(self.c, n), [])
                self.assertTrue(profiles.matches(self.c, n), (last, n))
            last = n
        self.assertFalse({self.SW, "FX: Dialog Plus Playback Switch"} & set(self.writes))

    def test_tras_suspender_apagado(self):
        self.c.set(self.SW, False)
        self.c.mixer.suspend()
        self.c.resend()
        self.assertEqual((self.c.mixer.chip[self.VOL], self.c.mixer.chip[self.SW], self.seen()), (0, True, (False, 40)))


class Guardian(unittest.TestCase):
    def setUp(self):
        config.save({})
        Path(keeper.session_path()).unlink(missing_ok=True)
        keeper.last_state_file().unlink(missing_ok=True)
        self.k = keeper.Keeper()
        self.k.card = chip_card()
        p = mock.patch.object(keeper, "log")
        p.start()
        self.addCleanup(p.stop)

    def saved(self):
        return json.loads(keeper.last_state_file().read_text())

    def test_guarda_al_terminar(self):
        self.k._initial()
        self.k.card.set(VOL, 71)
        self.k._finish()
        self.assertEqual(self.saved()[VOL], 71)

    def test_no_guarda_antes_de_reponer(self):
        keeper.last_state_file().write_text(json.dumps({VOL: 12}))
        self.k._finish()
        self.assertEqual(self.saved(), {VOL: 12})

    def test_tarjeta_que_no_responde(self):
        self.k._initial()
        before = self.saved()
        with mock.patch.object(self.k.card.mixer, "get", side_effect=alsa.AlsaError("no")):
            self.assertFalse(self.k.card.alive())
            self.k._save_state()
        self.assertEqual(self.saved(), before)

    def test_vuelve_a_abrir_la_tarjeta(self):
        self.k._initial()
        self.k.first = False
        old = self.k.card
        with mock.patch.object(old.mixer, "get", side_effect=alsa.AlsaError("no")), \
                mock.patch.object(keeper.GLib, "timeout_add_seconds"):
            self.k.step()
        self.assertIsNot(self.k.card, old)
        self.assertTrue(self.k.card.ok)

    def test_opcion_que_ya_no_existe(self):
        keeper.last_state_file().write_text(json.dumps({C.SOUND_FILTER: "Ya no existe", VOL: 77}))
        self.k._initial()
        self.assertEqual(self.k.card.get(VOL), 77)

    def test_reiniciarlo_no_cambia_el_sonido(self):
        profiles.save(self.k.card, "Inicio")
        cfg = config.load()
        cfg["startup_load"] = "profile:Inicio"
        config.save(cfg)
        self.k._initial()
        self.k.card.set(VOL, 88)
        other = keeper.Keeper()
        other.card = self.k.card
        other._initial()
        self.assertEqual(other.card.get(VOL), 88)

    def test_parar_y_version(self):
        env = dict(os.environ, PYTHONPATH=ROOT)
        cfg = config.load()
        cfg["tray"] = False
        config.save(cfg)
        p = subprocess.Popen([sys.executable, "-m", "ae5control", "--keeper"], env=env, stdout=subprocess.DEVNULL)
        end = time.time() + 10
        while not os.path.exists(keeper.socket_path()) and time.time() < end:
            time.sleep(0.05)
        self.assertEqual(keeper.running(), (p.pid, __version__))
        with mock.patch.object(os, "kill") as kill, mock.patch.object(system, "packaging", return_value="flatpak"):
            self.assertTrue(keeper.stop())
        kill.assert_not_called()
        self.assertEqual(p.wait(timeout=5), 0)
        self.assertIsNone(keeper.running())
        self.assertFalse(os.path.exists(keeper.socket_path()))


class Asistente(unittest.TestCase):
    def fix(self, cls, **st):
        return cls(mock.Mock(ok=st.pop("ok", True)), mock.Mock(**st))

    def test_forzar_en_todas(self):
        self.assertIn("model=ae5,ae5,", system.MODPROBE_LINE)
        n = lambda **s: self.fix(fixes.ForceModel, **s).needed()     # noqa: E731
        self.assertTrue(n(model_forced=False))
        self.assertFalse(n(model_forced=True, ae5_model=True, forced_for_all=False))
        self.assertTrue(n(model_forced=True, ae5_model=False, forced_for_all=False))
        self.assertFalse(n(model_forced=True, ae5_model=False, forced_for_all=True))

    def test_sin_tarjeta(self):
        for cls in fixes.ALL:
            self.assertEqual(self.fix(cls, ok=False, subsystem="").applies(), not cls.needs_root)
            self.assertTrue(self.fix(cls, ok=False, subsystem="1102:0191").applies())

    def test_una_sola_contrasena(self):
        items = [self.fix(c) for c in (fixes.ForceModel, fixes.NoAlsaRestore, fixes.NoPowerSave)]
        with mock.patch.object(system, "run", return_value=(0, "ok:force-model\nok:no-power-save\n", "fallo")) as r:
            res = fixes.apply_root(items)
        r.assert_called_once()
        self.assertEqual([ok for _f, ok, _m in res], [True, False, True])
        self.assertIn("fallo", res[1][2])
        script = r.call_args.args[0][3]
        self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)
        for fx in items:
            self.assertIn(fx.script(), script)

    def test_script_conjunto(self):
        """Los arreglos son independientes: si uno falla, los demás siguen."""
        items = [mock.Mock(id=i, **{"script.return_value": s}) for i, s in (("a", "exit 3"), ("b", "true"))]
        with mock.patch.object(system, "run", side_effect=lambda a, timeout: (
                lambda p: (p.returncode, p.stdout, p.stderr))(subprocess.run(a[1:], capture_output=True, text=True))):
            self.assertEqual([ok for _f, ok, _m in fixes.apply_root(items)], [False, True])

    def test_inicio_con_el_sistema_al_dia(self):
        system.AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
        system.KEEPER_AUTOSTART.write_text("[Desktop Entry]\nExec=/viejo.AppImage --keeper\nIcon=x\n")
        with mock.patch.object(system, "simulated", return_value=False), \
                mock.patch.dict(os.environ, APPIMAGE="/nuevo/AE 5.AppImage"):
            fixes.refresh_autostart()
        self.assertEqual(system.KEEPER_AUTOSTART.read_text(),
                         "[Desktop Entry]\nExec='/nuevo/AE 5.AppImage' --keeper\nIcon=x\n")


class Perfiles(unittest.TestCase):
    def test_nombre_larguisimo(self):
        c = C.Card()
        name = "ñ" * 500
        profiles.save(c, name)
        self.assertTrue(profiles.exists(name))
        src = Path(TMP) / "largo.json"
        src.write_text(json.dumps({"name": name, "controls": {}}))
        self.assertNotEqual(profiles.import_file(src), profiles.import_file(src))

    def test_perfil_por_software_danado(self):
        d = profiles.soft_folder("tarjeta")
        for i, text in enumerate(("[]", "null", '{"card": 3, "softfx": {}}', '{"softfx": []}', "[" * 100000)):
            (d / f"malo{i}.json").write_text(text)
        (d / "medio.json").write_text(json.dumps({"name": "medio", "card": "tarjeta", "softfx": {
            "bass": "x", "voice": 3, "eq": [1, "a"], "leveler": 1}}))
        e, = profiles.soft_list("tarjeta")
        self.assertEqual(profiles._soft_values(e), {"voice": 3})

    def test_volver_a_pulsar_manda_los_niveles(self):
        c = chip_card()
        c.set(C.EQ_PRESET, "Rock")
        profiles.save(c, "P")
        cfg = config.load()
        cfg["active_profile"] = "P"
        config.save(cfg)
        good = dict(c.mixer.chip)
        c.mixer.chip[VOL] = "perdido"
        c.mixer.chip.update({b: "perdido" for b in C.EQ_BANDS})
        profiles.apply(c, "P")
        self.assertEqual([c.mixer.chip[n] for n in (VOL, *C.EQ_BANDS)], [("preset", "Rock") if n != VOL else good[VOL]
                                                                       for n in (VOL, *C.EQ_BANDS)])


class Modelo(unittest.TestCase):
    def model(self, sub):
        with mock.patch.object(system, "simulated", return_value=False), \
                mock.patch.object(system, "pci_subsystem", return_value=sub):
            return system.card_model()

    def test_modelo_completo(self):
        self.assertEqual(self.model("1102:0191"), "AE-5 Plus")
        self.assertEqual(self.model("1102:0010"), "AE-5 Plus")     # mal identificada: vale el último reconocido
        self.assertEqual(self.model("1102:0051"), "AE-5")

    def test_en_los_textos(self):
        i18n._model = None
        self.assertEqual(i18n._("La AE-5 no es la salida de sonido predeterminada."),
                         "La AE-5 Plus no es la salida de sonido predeterminada.")
        for same in ("Abrir AE-5 Control", "AE-5 Plus", "AE-5: Headphone Gain", "AE-5 LED Strip"):
            self.assertEqual(i18n._(same), same)


class FiltroDesenchufado(unittest.TestCase):
    def dump(self, linked=True, card=True):
        def node(i, name):
            return {"id": i, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": name}}}
        out = [node(1, softfx.NODE_NAME), node(2, softfx.NODE_NAME + "_out")] + ([node(3, "usb")] if card else [])
        return out + ([{"id": 9, "type": "PipeWire:Interface:Link", "info": {
            "output-node-id": 2, "input-node-id": 3}}] if linked else [])

    def test_conectado(self):
        for d, want in ((self.dump(), True), (self.dump(linked=False), False), (self.dump(False, False), False),
                        ([], True)):
            with mock.patch.object(pipewire, "dump", return_value=(d, "")):
                self.assertEqual(softfx.connected("usb"), want)

    def test_lo_vuelve_a_poner_a_la_segunda(self):
        s = dict(softfx.DEFAULTS, active=True, enabled=True, target="usb")
        with mock.patch.object(softfx, "settings", return_value=s), mock.patch.object(system, "simulated", return_value=False), \
                mock.patch.object(softfx, "running_pid", return_value=5), mock.patch.object(softfx, "stop") as stop, \
                mock.patch.object(pipewire, "dump", return_value=(self.dump(linked=False), "")), \
                mock.patch.object(pipewire, "nodes", return_value=([mock.Mock(card=4)], 3)) as nodes, \
                mock.patch.object(softfx, "route_to", return_value=(True, "")) as route:
            nodes.return_value[0][0].name = "usb"
            self.assertFalse(softfx.ensure_running(0))
            stop.assert_not_called()
            self.assertTrue(softfx.ensure_running(0))
            stop.assert_called_once()
            route.assert_called_once()


if __name__ == "__main__":
    unittest.main()
