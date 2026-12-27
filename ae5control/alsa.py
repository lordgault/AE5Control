# SPDX-License-Identifier: GPL-3.0-or-later
"""Acceso a los controles ALSA de una tarjeta mediante libasound (ctypes).

Hace lo mismo que `amixer -c N cget/cset`, pero sin lanzar un programa
cada vez. Solo usa la API pública de alsa-lib (snd_ctl_*).
"""

import ctypes
import ctypes.util
import os

IFACE_CARD = 0
IFACE_MIXER = 2

TYPE_BOOLEAN = 1
TYPE_INTEGER = 2
TYPE_ENUMERATED = 3
TYPE_BYTES = 4


class AlsaError(Exception):
    pass


def _load_lib():
    name = ctypes.util.find_library("asound") or "libasound.so.2"
    lib = ctypes.CDLL(name)
    vp = ctypes.c_void_p
    sigs = {
        "snd_ctl_open": (ctypes.c_int, [ctypes.POINTER(vp), ctypes.c_char_p, ctypes.c_int]),
        "snd_ctl_close": (ctypes.c_int, [vp]),
        "snd_strerror": (ctypes.c_char_p, [ctypes.c_int]),
        "snd_ctl_elem_list_malloc": (ctypes.c_int, [ctypes.POINTER(vp)]),
        "snd_ctl_elem_list_free": (None, [vp]),
        "snd_ctl_elem_list": (ctypes.c_int, [vp, vp]),
        "snd_ctl_elem_list_get_count": (ctypes.c_uint, [vp]),
        "snd_ctl_elem_list_alloc_space": (ctypes.c_int, [vp, ctypes.c_uint]),
        "snd_ctl_elem_list_free_space": (None, [vp]),
        "snd_ctl_elem_list_get_used": (ctypes.c_uint, [vp]),
        "snd_ctl_elem_list_get_numid": (ctypes.c_uint, [vp, ctypes.c_uint]),
        "snd_ctl_elem_list_get_name": (ctypes.c_char_p, [vp, ctypes.c_uint]),
        "snd_ctl_elem_list_get_interface": (ctypes.c_int, [vp, ctypes.c_uint]),
        "snd_ctl_elem_list_get_index": (ctypes.c_uint, [vp, ctypes.c_uint]),
        "snd_ctl_elem_info_malloc": (ctypes.c_int, [ctypes.POINTER(vp)]),
        "snd_ctl_elem_info_free": (None, [vp]),
        "snd_ctl_elem_info_set_numid": (None, [vp, ctypes.c_uint]),
        "snd_ctl_elem_info": (ctypes.c_int, [vp, vp]),
        "snd_ctl_elem_info_get_type": (ctypes.c_int, [vp]),
        "snd_ctl_elem_info_get_count": (ctypes.c_uint, [vp]),
        "snd_ctl_elem_info_get_min": (ctypes.c_long, [vp]),
        "snd_ctl_elem_info_get_max": (ctypes.c_long, [vp]),
        "snd_ctl_elem_info_get_step": (ctypes.c_long, [vp]),
        "snd_ctl_elem_info_get_items": (ctypes.c_uint, [vp]),
        "snd_ctl_elem_info_set_item": (None, [vp, ctypes.c_uint]),
        "snd_ctl_elem_info_get_item_name": (ctypes.c_char_p, [vp]),
        "snd_ctl_elem_info_is_writable": (ctypes.c_int, [vp]),
        "snd_ctl_elem_value_malloc": (ctypes.c_int, [ctypes.POINTER(vp)]),
        "snd_ctl_elem_value_free": (None, [vp]),
        "snd_ctl_elem_value_set_numid": (None, [vp, ctypes.c_uint]),
        "snd_ctl_elem_read": (ctypes.c_int, [vp, vp]),
        "snd_ctl_elem_write": (ctypes.c_int, [vp, vp]),
        "snd_ctl_elem_value_get_boolean": (ctypes.c_int, [vp, ctypes.c_uint]),
        "snd_ctl_elem_value_set_boolean": (None, [vp, ctypes.c_uint, ctypes.c_long]),
        "snd_ctl_elem_value_get_integer": (ctypes.c_long, [vp, ctypes.c_uint]),
        "snd_ctl_elem_value_set_integer": (None, [vp, ctypes.c_uint, ctypes.c_long]),
        "snd_ctl_elem_value_get_byte": (ctypes.c_ubyte, [vp, ctypes.c_uint]),
        "snd_ctl_elem_value_set_byte": (None, [vp, ctypes.c_uint, ctypes.c_ubyte]),
        "snd_ctl_elem_value_get_enumerated": (ctypes.c_uint, [vp, ctypes.c_uint]),
        "snd_ctl_elem_value_set_enumerated": (None, [vp, ctypes.c_uint, ctypes.c_uint]),
    }
    for fname, (res, args) in sigs.items():
        f = getattr(lib, fname)
        f.restype = res
        f.argtypes = args
    return lib


_lib = None


def lib():
    global _lib
    if _lib is None:
        _lib = _load_lib()
    return _lib


class ControlInfo:
    """Descripción de un control: tipo, número de canales, rango u opciones."""

    def __init__(self, name, numid, iface, ctype, count, vmin=0, vmax=0, step=0, items=None, writable=True):
        self.name = name
        self.numid = numid
        self.iface = iface
        self.type = ctype
        self.count = count
        self.min = vmin
        self.max = vmax
        self.step = step
        self.items = items or []
        self.writable = writable

    def __repr__(self):
        return f"<ControlInfo {self.name!r} type={self.type} count={self.count}>"


class Mixer:
    """Controles de una tarjeta ALSA (hw:N)."""

    def __init__(self, card_index):
        self.card = card_index
        self._h = ctypes.c_void_p()
        L = lib()
        err = L.snd_ctl_open(ctypes.byref(self._h), f"hw:{card_index}".encode(), 0)
        if err < 0:
            raise AlsaError(f"No se puede abrir hw:{card_index}: {L.snd_strerror(err).decode()}")
        self._infos = {}
        self._load_list()

    def close(self):
        if self._h:
            lib().snd_ctl_close(self._h)
            self._h = ctypes.c_void_p()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def _check(self, err, what):
        if err < 0:
            raise AlsaError(f"{what}: {lib().snd_strerror(err).decode()}")

    def _load_list(self):
        L = lib()
        lst = ctypes.c_void_p()
        L.snd_ctl_elem_list_malloc(ctypes.byref(lst))
        try:
            self._check(L.snd_ctl_elem_list(self._h, lst), "elem_list")
            count = L.snd_ctl_elem_list_get_count(lst)
            self._check(L.snd_ctl_elem_list_alloc_space(lst, count), "alloc_space")
            self._check(L.snd_ctl_elem_list(self._h, lst), "elem_list")
            used = L.snd_ctl_elem_list_get_used(lst)
            entries = []
            for i in range(used):
                name = L.snd_ctl_elem_list_get_name(lst, i).decode(errors="replace")
                idx = L.snd_ctl_elem_list_get_index(lst, i)
                key = name if idx == 0 else f"{name},{idx}"
                entries.append((key, L.snd_ctl_elem_list_get_numid(lst, i), L.snd_ctl_elem_list_get_interface(lst, i)))
            L.snd_ctl_elem_list_free_space(lst)
        finally:
            L.snd_ctl_elem_list_free(lst)
        self._entries = {k: (n, i) for k, n, i in entries}

    def names(self):
        return list(self._entries.keys())

    def has(self, name):
        return name in self._entries

    def info(self, name):
        if name in self._infos:
            return self._infos[name]
        if name not in self._entries:
            raise KeyError(name)
        numid, iface = self._entries[name]
        L = lib()
        inf = ctypes.c_void_p()
        L.snd_ctl_elem_info_malloc(ctypes.byref(inf))
        try:
            L.snd_ctl_elem_info_set_numid(inf, numid)
            self._check(L.snd_ctl_elem_info(self._h, inf), f"info {name}")
            ctype = L.snd_ctl_elem_info_get_type(inf)
            count = L.snd_ctl_elem_info_get_count(inf)
            writable = bool(L.snd_ctl_elem_info_is_writable(inf))
            ci = ControlInfo(name, numid, iface, ctype, count, writable=writable)
            if ctype == TYPE_INTEGER:
                ci.min = L.snd_ctl_elem_info_get_min(inf)
                ci.max = L.snd_ctl_elem_info_get_max(inf)
                ci.step = L.snd_ctl_elem_info_get_step(inf)
            elif ctype == TYPE_ENUMERATED:
                n = L.snd_ctl_elem_info_get_items(inf)
                items = []
                for k in range(n):
                    L.snd_ctl_elem_info_set_item(inf, k)
                    self._check(L.snd_ctl_elem_info(self._h, inf), f"info item {name}")
                    items.append(L.snd_ctl_elem_info_get_item_name(inf).decode(errors="replace"))
                ci.items = items
        finally:
            L.snd_ctl_elem_info_free(inf)
        self._infos[name] = ci
        return ci

    def get(self, name):
        """Devuelve el valor del primer canal: bool, int o el nombre de la opción."""
        return self.get_all(name)[0]

    def get_all(self, name):
        ci = self.info(name)
        L = lib()
        val = ctypes.c_void_p()
        L.snd_ctl_elem_value_malloc(ctypes.byref(val))
        try:
            L.snd_ctl_elem_value_set_numid(val, ci.numid)
            self._check(L.snd_ctl_elem_read(self._h, val), f"leer {name}")
            out = []
            for ch in range(max(ci.count, 1)):
                if ci.type == TYPE_BOOLEAN:
                    out.append(bool(L.snd_ctl_elem_value_get_boolean(val, ch)))
                elif ci.type == TYPE_INTEGER:
                    out.append(int(L.snd_ctl_elem_value_get_integer(val, ch)))
                elif ci.type == TYPE_ENUMERATED:
                    k = L.snd_ctl_elem_value_get_enumerated(val, ch)
                    out.append(ci.items[k] if k < len(ci.items) else k)
                elif ci.type == TYPE_BYTES:
                    out.append(int(L.snd_ctl_elem_value_get_byte(val, ch)))
                else:
                    out.append(None)
            return out
        finally:
            L.snd_ctl_elem_value_free(val)

    def set(self, name, value):
        """Pone el mismo valor en todos los canales del control."""
        ci = self.info(name)
        L = lib()
        val = ctypes.c_void_p()
        L.snd_ctl_elem_value_malloc(ctypes.byref(val))
        try:
            L.snd_ctl_elem_value_set_numid(val, ci.numid)
            self._check(L.snd_ctl_elem_read(self._h, val), f"leer {name}")
            for ch in range(max(ci.count, 1)):
                if ci.type == TYPE_BOOLEAN:
                    L.snd_ctl_elem_value_set_boolean(val, ch, 1 if value else 0)
                elif ci.type == TYPE_INTEGER:
                    v = max(ci.min, min(ci.max, int(value)))
                    L.snd_ctl_elem_value_set_integer(val, ch, v)
                elif ci.type == TYPE_ENUMERATED:
                    k = ci.items.index(value) if isinstance(value, str) else int(value)
                    L.snd_ctl_elem_value_set_enumerated(val, ch, k)
                else:
                    raise AlsaError(f"Tipo de control no soportado: {name}")
            self._check(L.snd_ctl_elem_write(self._h, val), f"escribir {name}")
        finally:
            L.snd_ctl_elem_value_free(val)

    def set_bytes(self, name, data):
        """Escribe un control de bytes (las luces LED), entero."""
        ci = self.info(name)
        if ci.type != TYPE_BYTES or len(data) != ci.count:
            raise AlsaError(f"{name}: se esperaban {ci.count} bytes")
        L = lib()
        val = ctypes.c_void_p()
        L.snd_ctl_elem_value_malloc(ctypes.byref(val))
        try:
            L.snd_ctl_elem_value_set_numid(val, ci.numid)
            for i, b in enumerate(data):
                L.snd_ctl_elem_value_set_byte(val, i, b)
            self._check(L.snd_ctl_elem_write(self._h, val), f"escribir {name}")
        finally:
            L.snd_ctl_elem_value_free(val)


class FakeMixer:
    """Tarjeta simulada para probar la interfaz sin la AE-5 (AE5_SIMULAR=1).

    Los nombres de los controles son los que dio `amixer -c 0 controls` en el
    equipo de Patrick el 19-12-2026. Los rangos y opciones son de ejemplo
    salvo los que vienen del código del driver (ganancia, filtro, Mic Boost,
    Smart Volume, Input Source, Output Select, canales).
    """

    def __init__(self, card_index=0):
        self.card = card_index
        B, I, E = TYPE_BOOLEAN, TYPE_INTEGER, TYPE_ENUMERATED
        if card_index != 0:
            spec = {
                "Master Playback Switch": (B, 1, True),
                "Master Playback Volume": (I, 2, 80, 0, 100),
                "Capture Switch": (B, 1, True),
                "Capture Volume": (I, 1, 60, 0, 100),
                "Auto Gain Control": (B, 1, False),
                "Sidetone Playback Volume": (I, 1, 0, 0, 30),
            }
            self._setup(spec)
            return
        spec = {
            "Headphone Jack": (B, 1, True),
            "Master Playback Switch": (B, 1, True),
            "Master Playback Volume": (I, 2, 95, 0, 99),
            "PCM Playback Volume": (I, 2, 251, 0, 255),
            "Front Playback Switch": (B, 2, True),
            "Front Playback Volume": (I, 2, 90, 0, 99),
            "Surround Playback Switch": (B, 2, True),
            "Surround Playback Volume": (I, 2, 90, 0, 99),
            "Center Playback Switch": (B, 1, True),
            "Center Playback Volume": (I, 1, 90, 0, 99),
            "LFE Playback Switch": (B, 1, True),
            "LFE Playback Volume": (I, 1, 90, 0, 99),
            "Surround Channel Config": (E, 1, "2.0", ["2.0", "2.1", "4.0", "4.1", "5.1"]),
            "Mic Boost Capture Switch": (E, 1, "30 dB", ["0 dB", "10 dB", "20 dB", "30 dB"]),
            "Capture Switch": (B, 2, True),
            "Capture Volume": (I, 2, 99, 0, 99),
            "AE-5: Headphone Gain": (E, 1, "Low (16-31 Ohms)", ["Low (16-31 Ohms)", "Medium (32-149 Ohms)", "High (150-600 Ohms)"]),
            "AE-5: Sound Filter": (E, 1, "Slow Roll Off", ["Slow Roll Off", "Minimum Phase", "Fast Roll Off"]),
            "Bass Redirection": (B, 1, False),
            "Bass Redirection Crossover": (I, 1, 8, 0, 100),
            "Enable InFX Capture Switch": (B, 1, True),
            "Enable OutFX Playback Switch": (B, 1, True),
            "FX: Surround Playback Switch": (B, 1, True),
            "FX: Surround Playback Volume": (I, 1, 40, 0, 100),
            "FX: Crystalizer Playback Switch": (B, 1, True),
            "FX: Crystalizer Playback Volume": (I, 1, 20, 0, 100),
            "FX: Dialog Plus Playback Switch": (B, 1, False),
            "FX: Dialog Plus Playback Volume": (I, 1, 50, 0, 100),
            "FX: Smart Volume Playback Switch": (B, 1, False),
            "FX: Smart Volume Playback Volume": (I, 1, 50, 0, 100),
            "FX: Smart Volume Setting": (E, 1, "Normal", ["Normal", "Loud", "Night"]),
            "FX: X-Bass Playback Switch": (B, 1, False),
            "FX: X-Bass Playback Volume": (I, 1, 30, 0, 100),
            "FX: X-Bass Crossover Playback Volume": (I, 1, 8, 0, 100),
            "FX: Equalizer Playback Switch": (B, 1, True),
            "FX: Equalizer Preset Switch": (E, 1, "Flat", ["Flat", "Acoustic", "Classical", "Country", "Dance", "Jazz", "New Age", "Pop", "Rock", "Vocal"]),
            "FX: Voice Focus Capture Switch": (B, 1, False),
            "FX: Noise Reduction Capture Switch": (B, 1, True),
            "FX: Mic SVM Capture Switch": (B, 1, False),
            "SVM Level Capture Volume": (I, 1, 74, 0, 100),
            "Wedge Angle Capture Volume": (I, 1, 20, 20, 180),
            "VoiceFX Capture Switch": (E, 1, "Neutral", ["Neutral", "Female2Male", "Male2Female", "ScrappyKid",
                                                         "Elderly", "Orc", "Elf", "Dwarf", "AlienBrute", "Robot",
                                                         "Marine", "Emo", "DeepVoice", "Munchkin"]),
            "What U Hear Capture Switch": (B, 1, False),
            "What U Hear Capture Volume": (I, 2, 60, 0, 99),
            "Full-Range Front Speakers": (B, 1, True),
            "Full-Range Rear Speakers": (B, 1, False),
            "HP/Speaker Auto Detect Playback Switch": (B, 1, True),
            "IEC958 Playback Switch": (B, 1, False),
            "Input Source": (E, 1, "Microphone", ["Microphone", "Line In", "Front Microphone"]),
            "Output Select": (E, 1, "Headphone", ["Speakers", "Headphone"]),
        }
        for b in range(10):
            spec[f"EQ Band{b} Playback Volume"] = (I, 1, 24, 0, 48)  # 0..48, 24 = 0 dB (ca0132.c)
        spec["Headphone Jack"] = (B, 1, True)
        spec["Mic Jack"] = (B, 1, True)
        spec["Line Out Front Jack"] = (B, 1, False)
        spec["Line Out CLFE Jack"] = (B, 1, False)
        if os.environ.get("AE5_SIMULAR_LUCES") == "1":     # como en el kernel 7.5
            spec["AE-5 LED Strip"] = (TYPE_BYTES, 300, [0] * 300)
            spec["AE-5 LED Strip Count"] = (I, 1, 10, 1, 100)
            spec["AE-5 On-Card LEDs"] = (TYPE_BYTES, 15, [0] * 15)
        self._setup(spec)

    def _setup(self, spec):
        self._infos, self._vals = {}, {}
        for n, (name, s) in enumerate(spec.items(), start=1):
            t, count, value = s[0], s[1], s[2]
            ci = ControlInfo(name, n, IFACE_CARD if name.endswith(" Jack") or " LED" in name else IFACE_MIXER, t, count,
                             writable=not name.endswith(" Jack"))
            if t == TYPE_INTEGER:
                ci.min, ci.max = s[3], s[4]
            if t == TYPE_ENUMERATED:
                ci.items = s[3]
            self._infos[name] = ci
            self._vals[name] = value

    def close(self):
        pass

    def names(self):
        return list(self._infos)

    def has(self, name):
        return name in self._infos

    def info(self, name):
        return self._infos[name]

    def get(self, name):
        return self._vals[name]

    def get_all(self, name):
        if self._infos[name].type == TYPE_BYTES:
            return list(self._vals[name])
        return [self._vals[name]] * self._infos[name].count

    def set_bytes(self, name, data):
        if self._infos[name].type != TYPE_BYTES or len(data) != self._infos[name].count:
            raise AlsaError(f"{name}: tamaño distinto")
        self._vals[name] = list(data)

    def set(self, name, value):
        ci = self._infos[name]
        if ci.type == TYPE_INTEGER:
            value = max(ci.min, min(ci.max, int(value)))
        elif ci.type == TYPE_BOOLEAN:
            value = bool(value)
        elif ci.type == TYPE_ENUMERATED and not isinstance(value, str):
            value = ci.items[int(value)]
        self._vals[name] = value
