# SPDX-License-Identifier: GPL-3.0-or-later
"""Guardián en segundo plano (ae5-control --keeper), con icono en la bandeja.

Arranca con la sesión. Hace tres cosas:
1. Al iniciar: pone «Output Select» y «HP/Speaker Auto Detect» como dice la
   configuración, y carga las opciones de sonido elegidas («Al iniciar
   sesión»: nada, lo último que se dejó o un perfil).
2. Cada 2 segundos: si PipeWire ha apagado la detección automática al cambiar
   de ruta o de perfil (Registro, Entradas 14 y 15), vuelve a poner los dos
   controles. Con la detección encendida no interviene.
   También corrige lo que hace PipeWire al desenchufar y enchufar: elegir una
   salida «Auriculares / …», que silencia la toma trasera (Registro, Entrada 107).
3. Cada 10 segundos guarda el estado de los controles de sonido, para poder
   recuperarlo en el próximo inicio («lo último que dejé»).
   También al terminar, para no perder lo último que se cambió.
4. Al volver de una suspensión, vuelve a mandar los ajustes a la tarjeta: el
   driver la deja con los niveles de fábrica (card.py, Card.resend).
Además pone el icono en la bandeja con su menú.
"""

import fcntl
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from gi.repository import GLib

from . import __version__, config, infx, lights, pipewire, profiles, softfx, spdif, system
from .card import Card, OUTPUT_SELECT, AUTO_DETECT, FRONT_SW, MIC_BOOST, outputs_ok
from .i18n import _

INTERVAL = 2
SNAPSHOT_EVERY = 10
OUTFX = "Enable OutFX Playback Switch"


def lock_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "ae5-control-keeper.lock")


def socket_path():
    """Por aquí se le pide al guardián que termine. En Flatpak la ventana y el
    guardián están en espacios aislados distintos y el PID no sirve."""
    return lock_path()[:-len("lock")] + "sock"


def session_path():
    """Marca de que en esta sesión ya se cargaron las opciones de inicio."""
    return lock_path()[:-len("lock")] + "sesion"


def _session_id():
    return os.environ.get("XDG_SESSION_ID") or "sesion"


def session_started():
    """True si otro guardián ya puso las opciones de inicio en esta sesión: al
    reiniciarlo no hay que volver a cargarlas encima de lo que se haya cambiado."""
    if not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    try:
        return Path(session_path()).read_text() == _session_id()
    except OSError:
        return False


def _lock():
    f = open(lock_path(), "a+")
    try:
        fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(f"{os.getpid()}\n{__version__}")
    f.flush()
    return f


def running():
    """(PID, versión) del guardián si está en marcha, o None. Hasta la 0.9 no
    apuntaba la versión: sale vacía."""
    try:
        f = open(lock_path(), "a+")
    except OSError:
        return None
    try:
        fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.lockf(f, fcntl.LOCK_UN)
        return None            # nadie lo tenía: no está en marcha
    except OSError:
        f.seek(0)
        lines = f.read().split("\n") + [""]
        try:
            return int(lines[0]), lines[1].strip()
        except ValueError:
            return None
    finally:
        f.close()


def running_pid():
    """PID del guardián si está en marcha, o None. En Flatpak es el de su propio
    espacio aislado: solo dice que está."""
    info = running()
    return info[0] if info else None


def stop(wait=3.0):
    """Pide al guardián que termine y espera a que lo haga. True si ya no está."""
    pid = running_pid()
    if not pid:
        return True
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(1)
            c.connect(socket_path())
            c.sendall(b"salir\n")
    except OSError:
        if system.packaging() == "flatpak":     # ese PID podría ser el de este mismo proceso
            return False
        import signal
        try:                   # uno de la 0.9 o anterior, que no atiende el socket
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    end = time.monotonic() + wait
    while running_pid():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def last_state_file():
    return config.config_dir() / "ultimo_estado.json"


def _last_state():
    try:
        data = json.loads(last_state_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def apply_outputs(card, cfg):
    mode = cfg.get("output_mode") or "Headphone"
    card.set(OUTPUT_SELECT, mode)
    if cfg.get("auto_detect", True):
        card.set(AUTO_DETECT, True)


def load_startup(card, cfg, pending=None):
    """Carga las opciones de sonido elegidas para el inicio. Devuelve un texto.
    Si «Enable InFX» no se pudo cambiar (no se consiguió poner en marcha la
    salida), su valor queda en `pending` para volver a intentarlo."""
    pending = {} if pending is None else pending
    what = cfg.get("startup_load", "last")
    if what == "none":
        return _("sin cambios")
    if what.startswith("profile:"):
        name = what[len("profile:"):]
        try:
            failed = profiles.apply(card, name, everything=True)
        except (OSError, ValueError):
            return _("no se encuentra el perfil «{name}»").format(name=name)
        # Los efectos de voz no van en los perfiles: se reponen como se dejaron.
        last = _last_state()
        for n in profiles.NOT_IN_PROFILES:
            v = last.get(n)
            if v is not None and not card.set(n, v) and n == infx.NAME:
                pending[n] = v
        cfg["active_profile"] = name
        config.save(cfg)
        return _("perfil «{name}»").format(name=name) + (_(" ({n} controles fallaron)").format(n=len(failed)) if failed else "")
    return load_last(card, pending)


def load_last(card, pending):
    """Pone «lo último que se dejó». Devuelve un texto."""
    data = _last_state()
    if not data:
        return _("no hay estado guardado todavía")
    with card.many():
        for n, v in data.items():
            if v is not None and not card.set(n, v) and n == infx.NAME:
                pending[n] = v
    return _("lo último que se dejó")


def open_window():
    if system.packaging() == "flatpak":     # con su propio espacio aislado: si no, se cerraría con el guardián
        subprocess.Popen(system.host_cmd(["flatpak", "run", system.APP_ID]), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if system.packaging() == "appimage":
        subprocess.Popen([os.environ["APPIMAGE"]], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    pkg_parent = str(Path(__file__).resolve().parent.parent)
    env = dict(os.environ)
    env["PYTHONPATH"] = pkg_parent + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    subprocess.Popen([sys.executable, "-m", "ae5control"], env=env, cwd=pkg_parent, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def icon_theme_path():
    # .deb: el icono está en /usr/share/icons/hicolor y no hace falta ruta.
    # AppImage: el tema de iconos está dentro de la imagen montada.
    here = Path(__file__).resolve().parent.parent.parent  # .../share
    p = here / "icons"
    if system.packaging() == "appimage" and p.exists():
        return str(p)
    return ""


class Keeper:
    def __init__(self):
        self.card = None
        self.first = True
        self.last_snapshot = None
        self.tick = 0
        self.tray = None
        self.first_start = True     # la ventana se abre solo en el primer arranque, no al volver la tarjeta
        self.pending = {}           # controles que no se pudieron poner al iniciar (solo «Enable InFX»)
        self.pending_tries = 0
        self.menu_sig = None
        self.jacks = None           # tomas enchufadas en la última pasada
        self.route_tries = 0
        self.loaded = False         # opciones de inicio ya puestas por este guardián
        self.asleep = system.suspended_seconds()
        self.listener = None
        self.loop = GLib.MainLoop()

    # ----- tarjeta -----
    def step(self):
        slept = system.suspended_seconds()
        if slept - self.asleep > 1:
            GLib.timeout_add_seconds(3, self._after_sleep)     # dejar que el driver y PipeWire terminen
        self.asleep = slept
        if self.card is not None and self.card.ok and not self.card.alive():
            log(_("La tarjeta ha dejado de responder: se vuelve a abrir."))
            self.card.close()
            self.last_snapshot = None      # hasta reponerlos, los valores de la tarjeta no son los del usuario
        if self.card is None or not self.card.ok:
            self.card = Card()
            if not self.card.ok:
                return True
            self.first = True
            profiles.ensure_default(self.card)
            profiles.ensure_factory(self.card)
        cfg = config.load()
        try:
            if self.first:
                self.first = False
                GLib.timeout_add_seconds(3, self._initial)  # dejar que PipeWire termine de arrancar
                return True
            if not outputs_ok(self.card, cfg):
                apply_outputs(self.card, cfg)
                log(_("PipeWire había restablecido los ajustes: vueltos a poner."))
            self._keep_sound()
            if self.pending and self.tick % 5 == 0:
                self.pending_tries += 1
                for n, v in list(self.pending.items()):
                    if self.card.set(n, v):
                        del self.pending[n]
                        log(_("«{name}» puesto.").format(name=n))
                if self.pending and self.pending_tries >= 6:
                    log(_("No se pudo poner «{name}» sin riesgo: se deja como está.").format(name=", ".join(self.pending)))
                    self.pending = {}
            if self.tick % 5 == 0:
                self.spdif_node = spdif.ensure(self.card.index, getattr(self, "spdif_node", None))
            if self.tick % 5 == 0 and softfx.ensure_running(self.card.index):
                log(_("Efectos por software en marcha."))
                if self.tray:
                    self.tray.refresh_menu()
            # El perfil puede cambiarse desde la ventana (otro proceso): si cambia
            # lo que marca el menú, se rehace aunque los controles no cambien
            # (versión 0.8.15; antes la bandeja seguía marcando el perfil anterior).
            sig = self._menu_signature(cfg)
            if sig != self.menu_sig:
                self.menu_sig = sig
                if self.tray:
                    self.tray.refresh_menu()
            self.tick += 1
            if self.tick * INTERVAL >= SNAPSHOT_EVERY and not self.pending:
                self.tick = 0
                if self._save_state() and self.tray:
                    self.tray.refresh_menu()
        except Exception as e:  # la tarjeta puede desaparecer al suspender
            log(f"Error: {e}")
            self.card = None
            self.last_snapshot = None
        return True

    def _save_state(self):
        """Guarda «lo último que dejé» si ha cambiado. Antes de reponer los
        ajustes de inicio no se guarda nada, y un control que no se ha podido
        leer se queda con el valor que tenía."""
        if self.last_snapshot is None or self.pending or self.card is None or not self.card.ok:
            return False
        read = {n: v for n, v in profiles.capture(self.card).items() if v is not None}
        snap = {**self.last_snapshot, **read}
        if snap == self.last_snapshot:
            return False
        config.write_text(last_state_file(), json.dumps(snap, indent=2, ensure_ascii=False))
        self.last_snapshot = snap
        return True

    def _after_sleep(self):
        if self.card is not None and self.card.alive() and self.last_snapshot is not None:
            failed = self.card.resend()
            lights.restore(self.card, config.load())
            log(_("El ordenador ha estado suspendido: ajustes de sonido mandados otra vez a la tarjeta.")
                + (_(" ({n} controles fallaron)").format(n=len(failed)) if failed else ""))
        return False

    ROUTE_TRIES = 5

    def _keep_sound(self):
        """Tras enchufar o desenchufar: la salida que suena y la ganancia del micro."""
        jacks = dict(self.card.jacks())
        if jacks != self.jacks:
            if self.jacks and jacks.get("Mic Jack") and not self.jacks.get("Mic Jack"):
                # El driver rehace la entrada al enchufar y la ganancia puede perderse, como en la Entrada 86.
                GLib.timeout_add(1500, lambda: (self.card and self.card.refresh_mic_boost(), False)[1])
            self.jacks, self.route_tries = jacks, 0
        # «Front» apagado cuesta poco de leer; solo entonces se pregunta a PipeWire por qué.
        if self.card.get(FRONT_SW, True):
            self.route_tries = 0
        elif self.route_tries < self.ROUTE_TRIES:
            self.route_tries += 1
            pw = pipewire.state(self.card.index)
            if pw.headphones_route and not pw.digital and pipewire.use_lineout(pw):
                log(_("PipeWire había elegido una salida «Auriculares», que no suena: puesta «Línea de salida / Altavoz»."))
                GLib.timeout_add(700, self._after_route)     # cambiar de ruta restablece «Output Select»

    def _after_route(self):
        cfg = config.load()
        if self.card is not None and self.card.ok and not outputs_ok(self.card, cfg):
            apply_outputs(self.card, cfg)
        return False

    def _load_sound(self, cfg):
        """Las opciones de sonido al empezar. Devuelve un texto para el registro."""
        if self.loaded:        # la tarjeta ha desaparecido y ha vuelto: como estaba, no como al iniciar sesión
            return load_last(self.card, self.pending)
        self.loaded = True
        if session_started():
            return _("sin cambios (la sesión ya estaba iniciada)")
        text = load_startup(self.card, cfg, self.pending)
        if os.environ.get("XDG_RUNTIME_DIR"):
            try:
                Path(session_path()).write_text(_session_id())
            except OSError:
                pass
        return text

    def _initial(self):
        if self.card is None or not self.card.ok:
            return False
        cfg = config.load()
        apply_outputs(self.card, cfg)
        if cfg.get("keeper_mic_boost"):
            self.card.set(MIC_BOOST, cfg["keeper_mic_boost"])
        log(_("Inicio: ajustes de salida aplicados; opciones de sonido: ") + self._load_sound(cfg) + ".")
        self.card.refresh_mic_boost()
        if lights.restore(self.card, cfg):
            log(_("Luces LED puestas como las dejaste."))
        if cfg.get("startup_window") and self.first_start:
            open_window()
        self.first_start = False
        self.last_snapshot = {}
        self._save_state()
        if self.tray:
            self.tray.refresh_menu()
        return False

    # ----- menú de la bandeja -----
    def _menu_signature(self, cfg):
        """Lo que decide las marcas del menú."""
        return (cfg.get("active_profile", ""), profiles.current(self.card), json.dumps(cfg.get("softfx") or {}, sort_keys=True), json.dumps(cfg.get("soft_active") or {}, sort_keys=True),
                tuple(profiles.list_profiles()), cfg.get("output_mode"))

    def menu(self):
        from .tray import MenuItem
        c = self.card
        ok = bool(c and c.ok)
        # Con el perfil modificado no se marca ninguno.
        name, modified = profiles.current(c)
        active = None if modified else name
        prof_items = []
        for _theme, title, items in profiles.by_theme():
            if items:
                prof_items.append(MenuItem(title, enabled=False))
                prof_items += [MenuItem(n, callback=lambda n=n: self._profile(n), toggle="radio",
                                        checked=(n == active), enabled=ok) for n, _note in items]
        cur = None if self._output_is_ae5() else softfx.current_output()
        soft = [e for _c, _l, entries in profiles.soft_groups((cur.name, cur.description) if cur else None)
                for e in entries]
        if soft:
            prof_items.append(MenuItem(separator=True))
            prof_items += [MenuItem(f"{e['name']} · {e['label']}",
                                    callback=lambda e=e: profiles.soft_apply(e, c.index if ok else None),
                                    toggle="radio", checked=self._soft_checked(e, cur))
                           for e in soft]
        prof_items = prof_items or [MenuItem(_("(no hay perfiles)"), enabled=False)]
        out = c.get(OUTPUT_SELECT) if ok else None
        if self._output_is_ae5():
            fx = bool(c.get(OUTFX, False)) if ok else False
            fx_enabled = ok and c.has(OUTFX)
        else:
            fx, fx_enabled = softfx.settings()["enabled"], True
        dev_menus = []
        for mc, title in (("Audio/Sink", _("Salida de sonido")), ("Audio/Source", _("Entrada (micrófono)"))):
            nodes, default = pipewire.nodes(mc)
            items = [MenuItem(n.description, callback=lambda mc=mc, n=n: self._choose(mc, n),
                              toggle="radio", checked=(n.id == default)) for n in nodes] \
                or [MenuItem(_("(ninguna)"), enabled=False)]
            dev_menus.append(MenuItem(title, children=items))
        return [
            MenuItem(_("Abrir AE-5 Control"), callback=open_window),
            MenuItem(separator=True),
            *dev_menus,
            MenuItem(separator=True),
            MenuItem(_("Perfiles"), children=prof_items),
            MenuItem(_("Auriculares"), callback=lambda: self._output("Headphone"), toggle="radio",
                     checked=(out == "Headphone"), enabled=ok),
            MenuItem(_("Altavoces"), callback=lambda: self._output("Speakers"), toggle="radio",
                     checked=(out == "Speakers"), enabled=ok),
            MenuItem(_("Efectos activados"), callback=self._toggle_fx, toggle="checkmark", checked=fx,
                     enabled=fx_enabled),
            MenuItem(separator=True),
            MenuItem(_("Salir (hasta el próximo inicio de sesión)"), callback=self.loop.quit),
        ]

    @staticmethod
    def _soft_checked(entry, cur):
        if cur is None or entry["card"] != cur.name:
            return profiles.soft_is_active(entry)
        return profiles.soft_current(cur.name) == ("" if entry.get("flat") else entry["name"], False)

    def _profile(self, name):
        try:
            profiles.apply(self.card, name)
        except (OSError, ValueError):
            log(_("No se pudo leer el perfil «{name}».").format(name=name))
            return
        cfg = config.load()
        cfg["active_profile"] = name
        config.save(cfg)
        log(_("Perfil «{name}» aplicado desde la bandeja.").format(name=name))

    def _output(self, mode):
        cfg = config.load()
        cfg["output_mode"] = mode
        config.save(cfg)
        self.card.set(OUTPUT_SELECT, mode)

    def _choose(self, mc, node):
        if mc == "Audio/Sink":
            softfx.route_to(node, self.card.index if self.card and self.card.ok else None)
        else:
            pipewire.set_default_node(mc, node.id)

    def _output_is_ae5(self):
        cur = softfx.current_output()
        return cur is None or (self.card is not None and self.card.ok and cur.card == self.card.index)

    def _toggle_fx(self):
        if self._output_is_ae5():
            self.card.set(OUTFX, not self.card.get(OUTFX, False))
        else:   # con otra tarjeta, el mismo interruptor enciende o apaga los efectos por software
            softfx.set_enabled(not softfx.settings()["enabled"], self.card.index if self.card and self.card.ok else None)

    # ----- parar -----
    def _listen(self):
        path = socket_path()
        try:
            Path(path).unlink(missing_ok=True)     # el de un guardián que no terminó bien; el cerrojo ya es nuestro
            self.listener = socket.socket(socket.AF_UNIX)
            self.listener.bind(path)
            os.chmod(path, 0o600)
            self.listener.listen(2)
            self.listener.setblocking(False)
        except OSError as e:
            log(f"Error: {e}")
            return
        GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.listener.fileno(), GLib.IOCondition.IN, self._asked)

    def _asked(self, *_a):
        try:
            c, _addr = self.listener.accept()
            with c:
                c.settimeout(0.5)
                if c.recv(16).strip() == b"salir":
                    self.loop.quit()
        except OSError:
            pass
        return True

    def _finish(self):
        try:
            self._save_state()
        except Exception as e:
            log(f"Error: {e}")
        if self.listener:
            self.listener.close()
            Path(socket_path()).unlink(missing_ok=True)

    def run(self):
        cfg = config.load()
        self._listen()
        self.step()
        if cfg.get("tray", True):
            from .tray import Tray
            self.tray = Tray(system.APP_ID, "AE-5 Control", system.APP_ID, icon_theme_path(),
                             self.menu, open_window)
            self.tray.start()
        GLib.timeout_add_seconds(INTERVAL, self.step)
        import signal
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (self.loop.quit(), False)[1])
        self.loop.run()
        self._finish()


def main():
    lock = _lock()
    if lock is None:
        log(_("Ya hay un guardián en marcha."))
        return 0
    Keeper().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
