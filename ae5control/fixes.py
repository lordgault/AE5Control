# SPDX-License-Identifier: GPL-3.0-or-later
"""Arreglos del asistente de primer arranque.

Son los que hizo el hilo «Funcionamiento en Ubuntu» (Registro, Entradas 10 a 22).
Cada arreglo sabe si hace falta, cómo aplicarse y cómo deshacerse.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import config, pipewire, system
from .card import FRONT_SW, MIC_BOOST
from .i18n import _

MODPROBE_CMD = f"echo '{system.MODPROBE_LINE.strip()}' | sudo tee {system.MODPROBE_FILE}"
MODPROBE_UNDO_CMD = f"sudo rm {system.MODPROBE_FILE}"


class Fix:
    id = ""
    title = ""
    why = ""
    optional = False      # True = «ajuste recomendado», desmarcado por defecto
    needs_root = False
    needs_reboot = False
    manual = False        # True = el usuario lo hace a mano (no hay «Aplicar»)

    def __init__(self, card, status):
        self.card = card
        self.status = status

    def needed(self):
        return True

    def apply(self):
        return True, _("Hecho.")

    def undo(self):
        return True, _("Deshecho.")

    def before(self):
        """Antes de aplicarlo con la contraseña."""

    def after(self):
        """Después de aplicarlo con la contraseña, si ha ido bien."""

    def applies(self):
        """False si no hay ninguna tarjeta Creative: los cambios del sistema no servirían."""
        return not self.needs_root or self.card.ok or bool(self.status.subsystem)


class ForceModel(Fix):
    id = "force-model"
    title = _("Forzar el modelo AE-5")
    why = _("Crea /etc/modprobe.d/ae5-plus.conf. Sin él, en algunos arranques la tarjeta se "
            "identifica como Sound Blaster Z y faltan la ganancia de auriculares y el filtro.")
    needs_root = True
    needs_reboot = True

    def needed(self):
        if not self.status.model_forced:
            return True
        # Forzado con el archivo de la 0.9, que solo vale para la primera tarjeta, y sin efecto en esta.
        return self.card.ok and not self.status.ae5_model and not self.status.forced_for_all

    @staticmethod
    def script():
        return f"umask 022; echo '{system.MODPROBE_LINE.strip()}' > {system.MODPROBE_FILE}"

    @staticmethod
    def manual_command():
        return MODPROBE_CMD

    done = _("Creado. Reinicia el ordenador para que surta efecto.")

    # En .deb y AppImage, pkexec se lanza directamente; en Flatpak, en el sistema
    # anfitrión con flatpak-spawn --host (decisión del usuario, 19-12-2026).
    # Si falla, se da la orden para copiarla en la terminal.

    def apply(self):
        code, _o, err = system.run(["pkexec", "/usr/bin/tee", system.MODPROBE_FILE],
                                  input_text=system.MODPROBE_LINE, timeout=120)
        if code == 0:
            return True, self.done
        why = _("Cancelado o sin permiso") if code in (126, 127) else (err.strip() or _("Error {code}").format(code=code))
        return False, _("{why}. También puedes copiar en la terminal: {cmd}").format(why=why, cmd=MODPROBE_CMD)

    def undo(self):
        code, _o, err = system.run(["pkexec", "/usr/bin/rm", "-f", system.MODPROBE_FILE], timeout=120)
        if code == 0:
            return True, _("Borrado. Reinicia para que surta efecto.")
        return False, _("No se pudo borrar. Copia en la terminal: {cmd}").format(cmd=MODPROBE_UNDO_CMD)


class FrontOn(Fix):
    id = "front-on"
    title = _("Activar la salida principal («Front»)")
    why = _("El driver la llama «Front», pero es la toma trasera de la tarjeta, no el panel frontal "
            "de la caja. Si está silenciada, la toma trasera no suena.")

    def needed(self):
        return self.card.has(FRONT_SW) and not self.status.front_on and not self.status.muted

    def apply(self):
        ok = self.card.set(FRONT_SW, True)
        return ok, _("Activada.") if ok else _("No se pudo cambiar el control.")

    def undo(self):
        ok = self.card.set(FRONT_SW, False)
        return ok, _("Silenciada otra vez.") if ok else _("No se pudo cambiar el control.")


class LineoutRoute(Fix):
    id = "lineout-route"
    title = _("Usar la salida «Línea de salida / Altavoz»")
    why = _("Las salidas «Auriculares / …» de PipeWire silencian la salida principal («Front») y la tarjeta queda muda. "
            "PipeWire las elige solo al desenchufar y volver a enchufar; el guardián, si está en marcha, lo corrige "
            "en unos segundos.")
    manual = True

    def needed(self):
        pw = self.status.pw
        return pw.ok and not pw.digital and not pw.lineout_route

    def apply(self):
        if pipewire.use_lineout(self.status.pw):
            return True, _("Elegida la salida «Línea de salida / Altavoz».")
        try:
            subprocess.Popen(system.host_cmd(["gnome-control-center", "sound"]),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return False, _("Abre Configuración → Sonido a mano.")
        return True, _("Abierta la configuración de sonido.")


_NO_RESTORE_SCRIPT = (
    f"systemctl mask {' '.join(system.ALSA_SERVICES)} && "
    f"if [ -e {system.ALSA_STATE_FILE} ]; then mv -f {system.ALSA_STATE_FILE} {system.ALSA_STATE_BACKUP}; fi")
_RESTORE_SCRIPT = (
    f"systemctl unmask {' '.join(system.ALSA_SERVICES)} && "
    f"if [ -e {system.ALSA_STATE_BACKUP} ] && [ ! -e {system.ALSA_STATE_FILE} ]; then "
    f"mv {system.ALSA_STATE_BACKUP} {system.ALSA_STATE_FILE}; fi")


class NoAlsaRestore(Fix):
    id = "no-alsa-restore"
    title = _("Que Ubuntu no reponga los ajustes al arrancar")
    why = _("Ubuntu guarda al apagar los ajustes internos de las tarjetas y los vuelve a poner al arrancar, cuando no "
            "suena nada. Puede pisar los de la AE-5 y, con el ahorro de energía encendido, dejar la tarjeta silbando "
            "o muda hasta reiniciar (visto el 21-12-2026). Apaga los servicios alsa-restore y "
            "alsa-state y aparta el archivo /var/lib/alsa/asound.state sin borrarlo. Tus ajustes de la AE-5 los "
            "repone AE-5 Control; los volúmenes de GNOME no cambian.")
    needs_root = True

    def needed(self):
        return self.status.ubuntu_restore

    @staticmethod
    def script():
        return _NO_RESTORE_SCRIPT

    @staticmethod
    def manual_command():
        return f"sudo sh -c '{_NO_RESTORE_SCRIPT}'"

    done = _("Hecho. Desde el próximo arranque Ubuntu no repone los ajustes de las tarjetas.")

    def apply(self):
        code, _o, err = system.run(["pkexec", "/bin/sh", "-c", _NO_RESTORE_SCRIPT], timeout=120)
        if code == 0:
            return True, self.done
        why = _("Cancelado o sin permiso") if code in (126, 127) else (err.strip() or _("Error {code}").format(code=code))
        return False, _("{why}. También puedes copiar en la terminal: {cmd}").format(why=why, cmd=self.manual_command())

    def undo(self):
        code, _o, err = system.run(["pkexec", "/bin/sh", "-c", _RESTORE_SCRIPT], timeout=120)
        if code == 0:
            return True, _("Deshecho: Ubuntu vuelve a guardar y reponer los ajustes de las tarjetas.")
        return False, _("No se pudo deshacer. Copia en la terminal: {cmd}").format(cmd=f"sudo sh -c '{_RESTORE_SCRIPT}'")


_POWER_OFF_SCRIPT = (
    f"umask 022; echo '{system.POWER_LINE}' > {system.POWER_FILE} && "
    f"if [ -e {system.POWER_PARAM} ]; then echo 0 > {system.POWER_PARAM}; fi")


def _power_undo_script(prev):
    script = f"rm -f {system.POWER_FILE}"
    if prev:
        script += f" && if [ -e {system.POWER_PARAM} ]; then echo {int(prev)} > {system.POWER_PARAM}; fi"
    return script


class NoPowerSave(Fix):
    id = "no-power-save"
    title = _("Apagar el ahorro de energía del audio")
    why = _("Ubuntu duerme las tarjetas de sonido tras un segundo sin uso. Si después cambia algún ajuste, "
            "la AE-5 puede sonar metálica o silbar; con el ahorro apagado no ha pasado en las pruebas (22-12-2026). "
            "Crea /etc/modprobe.d/ae5-ahorro.conf y vale sin reiniciar. Afecta a todas las tarjetas que usan "
            "el mismo driver (snd_hda_intel), como la integrada en la placa y la de la gráfica: tampoco se duermen y "
            "gastan algo más.")
    needs_root = True

    def needed(self):
        # Un 0 sin el archivo puede ser un cambio hasta el próximo arranque: también hace falta.
        return self.status.power_save is not None and (self.status.power_save != 0 or not self.status.power_fixed)

    @staticmethod
    def script():
        return _POWER_OFF_SCRIPT

    @staticmethod
    def manual_command():
        return f'sudo sh -c "{_POWER_OFF_SCRIPT}"'

    done = _("Hecho. Vale desde ahora y en cada arranque.")

    def before(self):
        self.prev = system.power_save()

    def after(self):
        cfg = config.load()
        cfg["power_save_prev"] = self.prev
        config.save(cfg)

    def apply(self):
        self.before()
        code, _o, err = system.run(["pkexec", "/bin/sh", "-c", _POWER_OFF_SCRIPT], timeout=120)
        if code == 0:
            self.after()
            return True, self.done
        why = _("Cancelado o sin permiso") if code in (126, 127) else (err.strip() or _("Error {code}").format(code=code))
        return False, _("{why}. También puedes copiar en la terminal: {cmd}").format(why=why, cmd=self.manual_command())

    def undo(self):
        prev = config.load().get("power_save_prev")
        script = _power_undo_script(prev)
        code, _o, _err = system.run(["pkexec", "/bin/sh", "-c", script], timeout=120)
        if code != 0:
            return False, _("No se pudo deshacer. Copia en la terminal: {cmd}").format(cmd=f"sudo sh -c '{script}'")
        if prev:
            return True, _("Deshecho: el ahorro de energía vuelve a estar como antes.")
        return True, _("Deshecho. El ahorro de energía vuelve en el próximo arranque.")


def keeper_exec():
    pk = system.packaging()
    if pk == "flatpak":
        return f"flatpak run --command=ae5-control {system.APP_ID} --keeper"
    if pk == "appimage":
        return f"{shlex.quote(os.environ['APPIMAGE'])} --keeper"
    return "ae5-control --keeper"


def refresh_autostart():
    """Pone al día la orden del inicio con el sistema: si la AppImage se ha
    cambiado de nombre o de sitio, el archivo sigue apuntando a la antigua."""
    if system.simulated() or (system.packaging() == "system" and not shutil.which("ae5-control")):
        return
    try:
        old = system.KEEPER_AUTOSTART.read_text()
        new = re.sub(r"^Exec=.*$", lambda _m: f"Exec={keeper_exec()}", old, flags=re.M)
        if new != old:
            config.write_text(system.KEEPER_AUTOSTART, new)
    except OSError:
        pass


def start_keeper_now():
    if system.packaging() == "flatpak":
        # Con su propio espacio aislado: si no, terminaría al cerrar la ventana que lo lanza.
        subprocess.Popen(system.host_cmd(shlex.split(keeper_exec())), stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return
    if system.packaging() == "appimage":
        # La AppImage se desmonta al cerrar la ventana: el guardián se lanza con su propia copia.
        subprocess.Popen([os.environ["APPIMAGE"], "--keeper"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return
    pkg_parent = str(Path(__file__).resolve().parent.parent)
    env = dict(os.environ)
    env["PYTHONPATH"] = pkg_parent + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    subprocess.Popen([sys.executable, "-m", "ae5control", "--keeper"], env=env, cwd=pkg_parent,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


class Keeper(Fix):
    id = "keeper"
    title = _("Iniciar con el sistema (guardián e icono en la bandeja)")
    can_turn_off = True  # el asistente ofrece «Desactivar» cuando ya está puesto
    why = _("Al iniciar sesión carga tus opciones de sonido y pone el icono en la bandeja. Además mantiene "
            "«Output Select» y la detección de auriculares, que PipeWire restablece en cada cambio de salida. "
            "Sustituye al archivo ae5-auriculares.desktop, que se guarda con otro nombre.")

    def needed(self):
        return not system.KEEPER_AUTOSTART.exists()

    def apply(self):
        system.AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
        system.KEEPER_AUTOSTART.write_text(
            "[Desktop Entry]\nType=Application\nName=AE-5 Control (guardián)\n"
            "Comment=Mantiene los ajustes de salida de la Sound BlasterX AE-5\n"
            f"Exec={keeper_exec()}\nIcon={system.APP_ID}\nNoDisplay=true\n"
            "X-GNOME-Autostart-enabled=true\n")
        msg = _("Activado al iniciar sesión.")
        from . import keeper
        if system.OLD_AUTOSTART.exists():
            system.OLD_AUTOSTART.rename(system.OLD_AUTOSTART.with_suffix(".desktop.desactivado"))
            msg += " " + _("El archivo anterior se ha guardado como ae5-auriculares.desktop.desactivado.")
        if not keeper.running_pid():
            start_keeper_now()
        return True, msg

    def undo(self):
        from . import keeper
        keeper.stop()
        if system.KEEPER_AUTOSTART.exists():
            system.KEEPER_AUTOSTART.unlink()
        old = system.OLD_AUTOSTART.with_suffix(".desktop.desactivado")
        if old.exists() and not system.OLD_AUTOSTART.exists():
            old.rename(system.OLD_AUTOSTART)
        return True, _("Desactivado: ya no arranca con el sistema. Se ha restaurado el archivo anterior si existía.")


class MicBoost30(Fix):
    id = "mic-boost-30"
    title = _("Ganancia del micrófono a 30 dB")
    why = _("Para micrófonos de auriculares con poca señal. El guardián la vuelve a poner al iniciar sesión.")
    optional = True

    def needed(self):
        return self.card.has(MIC_BOOST) and self.card.get(MIC_BOOST) != "30 dB"

    def apply(self):
        ok = self.card.set(MIC_BOOST, "30 dB")
        if ok:
            cfg = config.load()
            cfg["keeper_mic_boost"] = "30 dB"
            config.save(cfg)
        return ok, _("Puesta a 30 dB.") if ok else _("No se pudo cambiar el control.")

    def undo(self):
        cfg = config.load()
        cfg["keeper_mic_boost"] = None
        config.save(cfg)
        ok = self.card.set(MIC_BOOST, "0 dB")
        return ok, _("Vuelta a 0 dB.") if ok else _("No se pudo cambiar el control.")


class Surround90(Fix):
    id = "surround-90"
    title = _("Center, LFE y Surround a 90 y activados")
    why = _("Para altavoces 5.1. Con auriculares no cambia nada.")
    optional = True
    CH = ("Center", "LFE", "Surround")

    def needed(self):
        return any(self.card.has(f"{c} Playback Switch") and not self.card.get(f"{c} Playback Switch")
                   for c in self.CH)

    def apply(self):
        ok = True
        for c in self.CH:
            ok &= self.card.set(f"{c} Playback Volume", 90)
            ok &= self.card.set(f"{c} Playback Switch", True)
        return ok, _("Hecho.") if ok else _("Algún control no se pudo cambiar.")

    def undo(self):
        ok = True
        for c in self.CH:
            ok &= self.card.set(f"{c} Playback Volume", 0)
            ok &= self.card.set(f"{c} Playback Switch", False)
        return ok, _("Vueltos a 0 y silenciados.")


ALL = (ForceModel, FrontOn, LineoutRoute, NoAlsaRestore, NoPowerSave, Keeper, MicBoost30, Surround90)


def apply_root(items):
    """Aplica los arreglos que piden contraseña, pidiéndola una sola vez.
    Devuelve [(arreglo, ok, texto)]. Tarda lo que se tarde en escribirla: no se
    llama desde el hilo de la ventana."""
    if len(items) < 2:
        return [(fx, *fx.apply()) for fx in items]
    for fx in items:
        fx.before()
    script = "\n".join(f"if ( {fx.script()} ); then echo ok:{fx.id}; fi" for fx in items)
    code, out, err = system.run(["pkexec", "/bin/sh", "-c", script], timeout=300)
    done = set(out.split())
    why = _("Cancelado o sin permiso") if code in (126, 127) else (err.strip() or _("Error {code}").format(code=code))
    result = []
    for fx in items:
        ok = f"ok:{fx.id}" in done
        if ok:
            fx.after()
        result.append((fx, ok, fx.done if ok else _("{why}. También puedes copiar en la terminal: {cmd}").format(
            why=why, cmd=fx.manual_command())))
    return result


def build(card, status):
    return [cls(card, status) for cls in ALL]


def record(fix_id, applied):
    cfg = config.load()
    s = set(cfg.get("applied_fixes", []))
    (s.add if applied else s.discard)(fix_id)
    cfg["applied_fixes"] = sorted(s)
    config.save(cfg)
