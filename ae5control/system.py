# SPDX-License-Identifier: GPL-3.0-or-later
"""Datos del sistema: dónde se ejecuta el programa, qué tarjeta es la AE-5
y cómo lanzar órdenes en el sistema anfitrión."""

import os
import re
import subprocess
import time
from pathlib import Path

APP_ID = "io.github.lordgault.AE5Control"

MODPROBE_FILE = "/etc/modprobe.d/ae5-plus.conf"
# El driver reparte los valores por orden entre los controladores de sonido del
# equipo (intel.c, model[dev]): con uno solo, la AE-5 se queda sin él si no es la
# primera. A los demás codecs ese nombre no les dice nada y siguen igual.
MODPROBE_LINE = "options snd-hda-intel model=" + ",".join(["ae5"] * 8) + "\n"
OLD_AUTOSTART = Path.home() / ".config" / "autostart" / "ae5-auriculares.desktop"
AUTOSTART_DIR = Path.home() / ".config" / "autostart"
KEEPER_AUTOSTART = AUTOSTART_DIR / f"{APP_ID}.Keeper.desktop"

# Reposición de ALSA al arrancar (paquete alsa-utils de Ubuntu). Registro, Entradas 64 y 65.
ALSA_STATE_FILE = "/var/lib/alsa/asound.state"
ALSA_STATE_BACKUP = "/var/lib/alsa/asound.state.ae5-control.bak"
ALSA_SERVICES = ("alsa-restore.service", "alsa-state.service")

# Ahorro de energía del driver de sonido (Registro, Entradas 83 a 87).
POWER_FILE = "/etc/modprobe.d/ae5-ahorro.conf"
POWER_LINE = "options snd-hda-intel power_save=0"
POWER_PARAM = "/sys/module/snd_hda_intel/parameters/power_save"


def simulated():
    return os.environ.get("AE5_SIMULAR") == "1"


def packaging():
    """'flatpak', 'appimage' o 'system' (.deb o instalación a mano)."""
    if os.path.exists("/.flatpak-info"):
        return "flatpak"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    return "system"


def host_path(path):
    """Ruta de un archivo del sistema vista desde dentro del programa.
    En Flatpak, /etc del anfitrión está en /run/host/etc (permiso host-etc)."""
    if packaging() == "flatpak" and path.startswith("/etc/"):
        return "/run/host" + path
    return path


def host_cmd(args):
    """Prepara una orden para ejecutarla en el sistema anfitrión."""
    if packaging() == "flatpak":
        return ["flatpak-spawn", "--host"] + list(args)
    return list(args)


def run(args, input_text=None, timeout=20):
    """Ejecuta una orden del anfitrión. Devuelve (código, salida, error)."""
    try:
        p = subprocess.run(host_cmd(args), input=input_text, capture_output=True,
                           text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError as e:
        return 127, "", str(e)
    except subprocess.TimeoutExpired:
        from .i18n import _
        return 124, "", _("tiempo agotado")


def suspended_seconds():
    """Segundos que el equipo ha pasado suspendido desde que arrancó. El reloj
    BOOTTIME cuenta la suspensión y MONOTONIC no."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def kernel():
    return os.uname().release


def _read(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return ""


SYS_CODEC_DIRS = ("/sys/bus/hdaudio/devices", "/sys/class/sound")


def find_card(sys_roots=SYS_CODEC_DIRS, proc_root="/proc/asound"):
    """Busca la tarjeta Creative con codec AE-5. Devuelve un dict o None.

    Lee el nombre y el subsistema del codec en /sys/bus/hdaudio/devices/
    hdaudioCnDm o /sys/class/sound/hwCnDm (vendor_name, chip_name,
    subsystem_id: datos que el driver ya tiene guardados) y, si no están, el
    nombre «Creative» de /proc/asound/cards. No se lee /proc/asound/cardN/codec#*
    porque obliga al driver a consultar al chip pieza por pieza.
    """
    if simulated():
        return {"index": 0, "id": "Creative", "codec": "Creative Sound BlasterX AE-5 (simulada)",
                "subsystem": "0x11020191"}
    found = None
    if isinstance(sys_roots, str):
        sys_roots = (sys_roots,)
    hws = [hw for root in sys_roots for hw in sorted(Path(root).glob("*C[0-9]*D[0-9]*"))]
    for hw in hws:
        m = re.match(r"(?:hw|hdaudio)C(\d+)D\d+$", hw.name)
        if not m:
            continue
        idx = int(m.group(1))
        name = " ".join(x for x in (_read(hw / "vendor_name"), _read(hw / "chip_name")) if x)
        sub = _read(hw / "subsystem_id")
        if "Creative" in name or sub.lower().startswith("0x1102"):
            info = {"index": idx, "id": _read(Path(proc_root) / f"card{idx}" / "id"), "codec": name,
                    "subsystem": sub}
            if "AE-5" in name:
                return info
            found = found or info
    if found:
        return found
    for c in list_cards(proc_root):
        if "Creative" in c["name"] or c["id"] == "Creative":
            return {"index": c["index"], "id": c["id"], "codec": c["name"], "subsystem": ""}
    return None


def pci_subsystem():
    """Subsistema PCI de la tarjeta Creative (p. ej. '1102:0191'), leído de /sys."""
    if simulated():
        return "1102:0191"
    for dev in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (dev / "vendor").read_text().strip() != "0x1102":
                continue
            if (dev / "class").read_text().strip()[:6] != "0x0403":
                continue
            sv = (dev / "subsystem_vendor").read_text().strip()[2:]
            sd = (dev / "subsystem_device").read_text().strip()[2:]
            return f"{sv}:{sd}"
        except OSError:
            continue
    return ""


# Subsistemas PCI de las tarjetas que el driver trata como AE-5 (ca0132_quirks en ca0132.c).
MODELS = {"1102:0191": "AE-5 Plus", "1102:0051": "AE-5"}


def card_model():
    """Modelo de la tarjeta: «AE-5 Plus» o «AE-5». El nombre que le da el driver
    es «AE-5» para las dos, así que se mira el subsistema PCI. En algunos
    arranques la tarjeta se identifica con el de otra (Registro, 19-12-2026):
    entonces vale el último que se reconoció."""
    if simulated():
        return "AE-5 Plus"
    from . import config
    model = MODELS.get(pci_subsystem())
    try:
        cfg = config.load()
        if model is None:
            return cfg["card_model"] or "AE-5"
        if cfg["card_model"] != model:
            cfg["card_model"] = model
            config.save(cfg)
    except OSError:
        pass
    return model or "AE-5"


def model_forced_for_all():
    """True si el archivo de modprobe es el actual, que vale aunque la AE-5 no
    sea la primera tarjeta (hasta la 0.9 solo valía para la primera)."""
    return simulated() or _read(host_path(MODPROBE_FILE)) == MODPROBE_LINE.strip()


def model_forced():
    """True si el modelo AE-5 está forzado (archivo de modprobe o parámetro activo)."""
    if simulated():
        return True
    if os.path.exists(host_path(MODPROBE_FILE)):
        return True
    try:
        return "ae5" in Path("/sys/module/snd_hda_intel/parameters/model").read_text()
    except OSError:
        return False


def power_save():
    """Segundos sin uso tras los que el driver duerme las tarjetas (0 = nunca),
    o None si no se puede leer. Leerlo no despierta la tarjeta."""
    if simulated():
        return int(os.environ.get("AE5_SIMULAR_AHORRO", "0"))
    if packaging() == "flatpak":     # dentro del Flatpak no se ve /sys/module
        _code, out, _e = run(["cat", POWER_PARAM], timeout=10)
    else:
        out = _read(POWER_PARAM)
    try:
        return int(out.strip())
    except ValueError:
        return None


def power_save_fixed():
    """True si el archivo que apaga el ahorro de energía en cada arranque existe."""
    if simulated():
        return os.environ.get("AE5_SIMULAR_AHORRO", "0") == "0"
    return os.path.exists(host_path(POWER_FILE))


def firmware_loaded():
    """El driver no publica qué firmware cargó; se comprueba que exista el archivo."""
    if simulated():
        return "ctefx.bin"
    if packaging() == "flatpak":
        _, out, _ = run(["sh", "-c", "ls /lib/firmware/ctefx* 2>/dev/null"])
        files = out.split()
    else:
        files = [str(p) for p in Path("/lib/firmware").glob("ctefx*")]
    for name in ("ctefx-desktop.bin", "ctefx.bin"):
        if any(os.path.basename(f).startswith(name) for f in files):
            return name
    return ""


def list_cards(proc_root="/proc/asound"):
    """Tarjetas ALSA: lista de dicts {index, id, name} leída de /proc/asound/cards."""
    if simulated():
        return [{"index": 0, "id": "Creative", "name": "HDA Creative (AE-5 Plus)"},
                {"index": 1, "id": "NVidia", "name": "HDA NVidia"},
                {"index": 2, "id": "Generic", "name": "HD-Audio Generic (Realtek ALC887-VD)"},
                {"index": 3, "id": "X", "name": "Game Capture HD60 X"},
                {"index": 4, "id": "R24", "name": "Razer Barracuda X 2.4"}]
    out = []
    try:
        text = (Path(proc_root) / "cards").read_text(errors="replace")
    except OSError:
        return out
    for m in re.finditer(r"^\s*(\d+) \[(\S+)\s*\]: .+? - (.*)$", text, re.M):
        out.append({"index": int(m.group(1)), "id": m.group(2), "name": m.group(3).strip()})
    return out


def _unit_active(unit):
    """True si la unidad de systemd existe y no está enmascarada."""
    code, out, _e = run(["systemctl", "is-enabled", unit], timeout=10)
    word = out.strip()
    return bool(word) and word not in ("masked", "masked-runtime", "not-found")


def ubuntu_restores_alsa():
    """True si Ubuntu repondrá los ajustes guardados de las tarjetas en el
    próximo arranque: hay archivo guardado (lo repone también la regla de udev,
    no solo el servicio) o el servicio lo volverá a guardar al apagar."""
    if simulated():
        return os.environ.get("AE5_SIMULAR_REPOSICION") == "1"
    if packaging() == "flatpak":
        code, _o, _e = run(["test", "-e", ALSA_STATE_FILE], timeout=10)
        exists = code == 0
    else:
        exists = os.path.exists(ALSA_STATE_FILE)
    return exists or any(_unit_active(u) for u in ALSA_SERVICES)
