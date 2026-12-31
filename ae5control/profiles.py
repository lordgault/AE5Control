# SPDX-License-Identifier: GPL-3.0-or-later
"""Perfiles: guardan y recuperan los controles de sonido de la tarjeta.

Cada perfil es un JSON en ~/.config/ae5-control/perfiles/ con el valor de
cada control. No guarda los controles de salida que mantiene el guardián.
"""

import json
import re

from . import alsa, config
from .card import EQ_BANDS, EQ_ON, EQ_PRESET, EQ_PRESETS, EQ_ZERO, eq_curve
from .i18n import _

# Controles que entran en un perfil (si la tarjeta los tiene).
PROFILE_CONTROLS = [
    "AE-5: Headphone Gain", "AE-5: Sound Filter",
    "Enable OutFX Playback Switch",
    "FX: Surround Playback Switch", "FX: Surround Playback Volume",
    "FX: Crystalizer Playback Switch", "FX: Crystalizer Playback Volume",
    "FX: Dialog Plus Playback Switch", "FX: Dialog Plus Playback Volume",
    "FX: Smart Volume Playback Switch", "FX: Smart Volume Playback Volume", "FX: Smart Volume Setting",
    "FX: X-Bass Playback Switch", "FX: X-Bass Playback Volume", "FX: X-Bass Crossover Playback Volume",
    "FX: Equalizer Playback Switch", "FX: Equalizer Preset Switch",
] + [f"EQ Band{i} Playback Volume" for i in range(10)] + [
    "Enable InFX Capture Switch", "Input Source", "Mic Boost Capture Switch",
    "FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch",
    "FX: Mic SVM Capture Switch", "SVM Level Capture Volume", "Wedge Angle Capture Volume",
    "VoiceFX Capture Switch",
    "Surround Channel Config", "Full-Range Front Speakers", "Full-Range Rear Speakers",
    "Bass Redirection", "Bass Redirection Crossover",
]

# Controles que están en PROFILE_CONTROLS (para «Lo último que dejé») pero que
# un perfil no guarda ni cambia: siguen como los deje el usuario al cambiar de
# perfil. Los efectos de voz, por petición del usuario (21-12-2026, versión 0.8.10),
# y la ganancia del micrófono (21-12-2026, versión 0.8.15).
NOT_IN_PROFILES = {
    "Mic Boost Capture Switch",
    "Enable InFX Capture Switch", "FX: Noise Reduction Capture Switch", "FX: Voice Focus Capture Switch",
    "Wedge Angle Capture Volume", "FX: Mic SVM Capture Switch", "SVM Level Capture Volume",
    "VoiceFX Capture Switch",
}


MAX_SIZE = 64 * 1024     # caracteres; un perfil completo no llega a 2 KB
MAX_INT = 2 ** 31        # los controles ALSA enteros caben de sobra


def folder():
    d = config.config_dir() / "perfiles"
    d.mkdir(exist_ok=True)
    return d


def _short(text, limit=200):
    """Recorta un nombre para que quepa en el sistema de archivos (255 bytes con la extensión)."""
    return text.encode(errors="replace")[:limit].decode(errors="ignore").strip()


def _file(name):
    return folder() / f"{_short(re.sub(r'[^\w\- ]', '_', name).strip()) or 'perfil'}.json"


def _good_value(name, value):
    if value is None:        # un control que no se pudo leer al guardar: no se aplica
        return True
    if isinstance(value, int) and not isinstance(value, bool):
        return abs(value) < MAX_INT
    return isinstance(value, (bool, str)) and name not in EQ_BANDS


def _read(path):
    """Lee un perfil y comprueba su forma. ValueError si no es un perfil."""
    bad = _("El archivo no es un perfil de AE-5 Control.")
    try:
        with path.open() as f:
            text = f.read(MAX_SIZE + 1)
        data = json.loads(text) if len(text) <= MAX_SIZE else None
    except (ValueError, RecursionError):
        raise ValueError(bad) from None
    if len(text) > MAX_SIZE:
        raise ValueError(_("El archivo es demasiado grande para ser un perfil."))
    if not (isinstance(data, dict) and isinstance(data.get("controls"), dict)
            and isinstance(data.get("name", ""), str) and isinstance(data.get("factory", ""), str)
            and all(_good_value(n, v) for n, v in data["controls"].items())):
        raise ValueError(bad)
    return data


def list_profiles():
    out = []
    for p in sorted(folder().glob("*.json")):
        try:
            out.append(_read(p).get("name", p.stem))
        except (OSError, ValueError):
            pass
    return out


def capture(card):
    """Todos los controles, para «Lo último que dejé»."""
    return {n: card.get(n) for n in PROFILE_CONTROLS if card.has(n)}


def save(card, name):
    ctrls = {n: v for n, v in capture(card).items() if n not in NOT_IN_PROFILES}
    data = {"name": name, "version": 1, "controls": ctrls}
    if exists(name):         # un predeterminado cambiado por el usuario sigue en su tema
        try:
            fid = load(name).get("factory")
        except (OSError, ValueError):
            fid = None
        if fid:
            data["factory"] = fid
    config.write_text(_file(name), json.dumps(data, indent=2, ensure_ascii=False))


def load(name):
    return _read(_file(name))


def _allowed(name):
    """True si un perfil puede cambiar ese control."""
    return name in PROFILE_CONTROLS and name not in NOT_IN_PROFILES


def _fits(card, name, value):
    """Un sí/no guardado para un control que en la tarjeta es una lista no se
    aplica: pasaba con «Cambio de voz» en los perfiles de la tarjeta simulada
    hasta la 0.8.1 (True habría puesto la segunda voz de la lista). Tampoco una
    opción que la lista no tiene ni un texto para un número o un sí/no."""
    ci = card.info_of(name)
    if ci is None:
        return True
    if ci.type == alsa.TYPE_ENUMERATED:
        return isinstance(value, str) and value in ci.items
    if ci.type == alsa.TYPE_INTEGER:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, bool)


def _already(card, name, value):
    """True si la tarjeta ya tiene ese valor y no hace falta escribirlo. El
    preset cuenta con las bandas, porque ponerlo las deja a 0 dB."""
    return card.get(name) == value and (
        name != EQ_PRESET or all(card.get(b, EQ_ZERO) == EQ_ZERO for b in EQ_BANDS))


def apply(card, name, everything=False):
    """Pone un perfil. Devuelve los controles que no se han podido poner.

    Solo escribe lo que cambia: el driver vuelve a mandar cada valor al chip
    aunque sea el mismo, y tantas órdenes seguidas le llenan la cola (Registro,
    Entrada 110). Si ese perfil ya estaba puesto, manda otra vez los efectos y
    el ecualizador, por si el chip perdió alguno; el interruptor general no,
    porque corta el sonido unos 40 ms (medido, Entrada 111). Con `everything`,
    todo."""
    data = load(name)
    again = current(card) == (name, False)
    failed = []
    # Los perfiles guardados antes de la 0.8.10 pueden llevar «Enable InFX»
    # y otros controles que no son de un perfil: se ignoran.
    ctrls = data.get("controls", {})
    with card.many():
        for n, v in ctrls.items():
            if v is None or not _allowed(n) or not _fits(card, n, v):
                continue
            resend = everything or (again and n.startswith(("FX: ", "EQ Band")))
            if not resend and n == EQ_PRESET and card.get(n) == v == "Flat":
                # Sin preset por medio basta con las bandas: las que el perfil no lleva, a 0 dB.
                failed += [b for b in EQ_BANDS if card.get(b, EQ_ZERO) != EQ_ZERO and b not in ctrls
                           and not card.set(b, EQ_ZERO)]
                continue
            if not resend and _already(card, n, v):
                continue
            if not (card.send if resend else card.set)(n, v):
                failed.append(n)
    card.refresh_mic_boost()   # al cambiar de perfil el micro perdía volumen (Entrada 86)
    return failed


def _eq(card, name):
    """Los controles del ecualizador que trae un perfil y que la tarjeta admite."""
    return {n: v for n, v in load(name).get("controls", {}).items()
            if v is not None and (n == EQ_PRESET or n in EQ_BANDS) and _fits(card, n, v)}


def eq_choices(card):
    """Las opciones de «Preset»: [(clase, nombre, texto)]. Flat, los perfiles
    que traen curva y las curvas de la propia tarjeta."""
    out = [("card", "Flat", "Flat")]
    for _theme, _title, items in by_theme():
        for name, _note in items:
            try:
                if any(eq_curve(_eq(card, name).get)):
                    out.append(("profile", name, name))
            except (OSError, ValueError):
                pass
    ci = card.info_of(EQ_PRESET)
    return out + [("card", n, _("{name} (tarjeta)").format(name=n)) for n in (ci.items if ci else []) if n != "Flat"]


def eq_choice(card, choices):
    """(clase, nombre) de la opción que suena, o None si la curva no es la de
    ninguna. Si coinciden varias, va antes la del perfil puesto."""
    now, preset = card.eq_curve(), card.get(EQ_PRESET, "Flat")
    if not any(now):
        return "card", "Flat"
    active = config.load().get("active_profile", "")
    names = [n for kind, n, _text in choices if kind == "profile"]
    if active not in names:
        active = ""
    # Con una curva de la tarjeta puesta, solo cuenta el perfil puesto.
    for name in sorted(names, key=lambda n: n != active) if preset == "Flat" else filter(None, [active]):
        try:
            if eq_curve(_eq(card, name).get) == now:
                return "profile", name
        except (OSError, ValueError):
            pass
    return ("card", preset) if preset != "Flat" else None


def apply_eq(card, name):
    """Pone solo la curva de un perfil, sin tocar los efectos. False si algo falla."""
    ctrls = _eq(card, name)
    with card.many():
        ok = card.set(EQ_PRESET, ctrls.get(EQ_PRESET, "Flat"))     # deja las bandas a 0 dB
        for b in EQ_BANDS:
            if ctrls.get(b, EQ_ZERO) != EQ_ZERO:
                ok = card.set(b, ctrls[b]) and ok
    return ok


OUTFX = "Enable OutFX Playback Switch"
EFFECTS = ("Surround", "Crystalizer", "Dialog Plus", "Smart Volume", "X-Bass")


def _sounding(ctrls):
    """Los controles, sin lo que no se oye: la intensidad de un efecto apagado,
    el preset del ecualizador apagado o, sin «Efectos activados», todos los
    efectos (en ca0132.c, ese interruptor los apaga)."""
    out = {n: v for n, v in ctrls.items() if n != OUTFX and not n.startswith(("FX: ", "EQ Band"))}
    general = ctrls.get(OUTFX, True)
    for fx in EFFECTS:
        if general and ctrls.get(f"FX: {fx} Playback Switch"):
            out.update({n: v for n, v in ctrls.items() if n.startswith(f"FX: {fx} ")})
    eq = general and ctrls.get(EQ_ON)
    out["curva"] = [float(v) for v in eq_curve(ctrls.get)] if eq else [0.0] * len(EQ_BANDS)
    return out


def matches(card, name, now=None):
    """True si poner ese perfil no cambiaría lo que se oye ahora."""
    try:
        ctrls = load(name).get("controls", {})
    except (OSError, ValueError):
        return False
    now = capture(card) if now is None else now
    after = dict(now)
    if ctrls.get(EQ_PRESET):
        after.update({n: EQ_ZERO for n in EQ_BANDS if n in now})     # lo que hace Card.set con un preset
    after.update({n: v for n, v in ctrls.items()
                  if n in now and v is not None and n not in NOT_IN_PROFILES and _fits(card, n, v)})
    return _sounding(after) == _sounding(now)


def _which(active, names, is_on):
    """(nombre, modificado): el perfil puesto si sigue igual; si no, otro que
    coincida con lo que hay; si no hay ninguno, el puesto, ya modificado."""
    order = ([active] if active in names else []) + [n for n in names if n != active]
    for n in order:
        if is_on(n):
            return n, False
    return (active, True) if active in names else (None, False)


def current(card):
    """(perfil de la AE-5 que está puesto o None, True si se ha cambiado algo desde entonces)."""
    active = config.load().get("active_profile", "")
    if card is None or not card.ok:
        return active or None, False
    now = capture(card)
    # Los del usuario antes que los predeterminados, si coinciden varios.
    names = [n for _theme, _title, items in reversed(by_theme()) for n, _note in items]
    return _which(active, names, lambda n: matches(card, n, now))


def delete(name):
    """Borra el perfil y quita sus referencias de la configuración."""
    _file(name).unlink(missing_ok=True)
    cfg = config.load()
    if cfg.get("active_profile") == name:
        cfg["active_profile"] = ""
    if cfg.get("startup_load") == f"profile:{name}":
        cfg["startup_load"] = "last"
    config.save(cfg)


def exists(name):
    return _file(name).exists()


def export(name, dest):
    dest.write_text(_file(name).read_text())


def import_file(src):
    """Copia un perfil de un archivo. Solo entran los controles que guardaría
    save(); la marca «factory» tampoco, porque lo importado va con los del usuario."""
    data = _read(src)
    try:
        str(data.get("name") or src.stem).encode()
    except UnicodeEncodeError:      # medio carácter: no se podría guardar
        raise ValueError(_("El archivo no es un perfil de AE-5 Control.")) from None
    base = name = _short(data.get("name") or src.stem, 180)     # deja sitio para el número
    n = 2
    while exists(name):      # no pisar un perfil que ya está
        name = f"{base} {n}"
        n += 1
    ctrls = {n: v for n, v in data["controls"].items() if _allowed(n)}
    text = json.dumps({"name": name, "version": 1, "controls": ctrls}, indent=2, ensure_ascii=False)
    try:
        text.encode()
    except UnicodeEncodeError:
        raise ValueError(_("El archivo no es un perfil de AE-5 Control.")) from None
    config.write_text(_file(name), text)
    return name


def ensure_default(card):
    """Crea el perfil «Plano» (efectos apagados, ecualizador Flat) si no hay ninguno."""
    if list_profiles() or not card.ok:
        return
    ctrls = {}
    for n in PROFILE_CONTROLS:
        if not card.has(n):
            continue
        if n.startswith("FX: ") and n.endswith("Playback Switch"):
            ctrls[n] = False
        elif n == "FX: Equalizer Preset Switch":
            ctrls[n] = "Flat"
    config.write_text(folder() / "Plano.json", json.dumps(
        {"name": "Plano", "version": 1, "controls": ctrls}, indent=2, ensure_ascii=False))


# ----- perfiles predeterminados (versión 0.8.25) -----
# Música: las curvas de fábrica del driver, que según ca0132.c salen del programa
# de Windows de la Sound Blaster Z, más marcadas (_strong). Lo demás: niveles de fábrica de los efectos en
# ca0132.c (la combinación es propia) y, en «Disparos», la curva para unos Razer
# Nari de https://windowsreport.com/equalizer-settings-gaming/ (23-12-2026).

FACTORY_LEVELS = {"Surround": 67, "Crystalizer": 65, "Dialog Plus": 50, "Smart Volume": 74, "X-Bass": 50}


def _fx(*on, preset=None, bands=None, extra=None):
    """Controles de un perfil: encendidos los efectos de `on`, apagado el resto."""
    ctrls = {"Enable OutFX Playback Switch": True}
    for fx in ("Surround", "Crystalizer", "Dialog Plus", "Smart Volume", "X-Bass"):
        ctrls[f"FX: {fx} Playback Switch"] = fx in on
        if fx in on:
            ctrls[f"FX: {fx} Playback Volume"] = FACTORY_LEVELS[fx]
    ctrls.update(extra or {})
    ctrls["FX: Equalizer Playback Switch"] = bool(preset or bands)
    ctrls[EQ_PRESET] = preset or "Flat"
    ctrls.update({n: EQ_ZERO + db for n, db in zip(EQ_BANDS, bands or [])})
    return ctrls


MUSIC = {"rock": "Rock", "pop": "Pop", "jazz": "Jazz", "classical": "Classical", "dance": "Dance", "vocal": "Vocal"}
MAX_BOOST = 6     # dB; lo más que sube una banda en los presets del driver


def _strong(preset):
    """La curva de un preset con el doble de contraste, en dB enteros.

    Con las originales, los perfiles de música sonaban casi igual entre sí
    (Registro, Entradas 111 y 113). Se centra en 0 dB para que todos suenen a
    un volumen parecido, y ninguna banda sube más de MAX_BOOST."""
    curve = [2 * db for db in EQ_PRESETS[preset]]
    middle = sum(curve) / len(curve)
    return [min(MAX_BOOST, round(db - middle)) for db in curve]


def factory_profiles():
    """{identificador: (nombre, controles)} de los perfiles predeterminados."""
    return {
        "rock": (_("Rock"), _fx(bands=_strong(MUSIC["rock"]))),
        "pop": (_("Pop"), _fx(bands=_strong(MUSIC["pop"]))),
        "jazz": (_("Jazz"), _fx(bands=_strong(MUSIC["jazz"]))),
        "classical": (_("Clásica"), _fx(bands=_strong(MUSIC["classical"]))),
        "dance": (_("Electrónica"), _fx(bands=_strong(MUSIC["dance"]))),
        "vocal": (_("Voz"), _fx(bands=_strong(MUSIC["vocal"]))),
        "games": (_("Juegos"), _fx("Surround", "Crystalizer", "X-Bass")),
        "shooters": (_("Disparos"), _fx("Surround", "Crystalizer", bands=[2, 1, 0, 0, 2, 2, 3, 3, 4, 4])),
        "movies": (_("Cine"), _fx("Surround", "Dialog Plus", "X-Bass")),
        "night": (_("Noche"), _fx("Smart Volume", "Dialog Plus", extra={"FX: Smart Volume Setting": "Night"})),
    }


# Temas de la página Perfiles y los predeterminados de cada uno, en su orden.
THEMES = (("games", ("games", "shooters")),
          ("music", ("rock", "pop", "jazz", "classical", "dance", "vocal")),
          ("movies", ("movies", "night")))


def theme_titles():
    return {"games": _("Videojuegos"), "music": _("Música"), "movies": _("Cine y noche"),
            "user": _("Perfiles de usuario")}


def factory_notes():
    return {
        "rock": _("Más agudos"), "pop": _("Agudos muy marcados"), "jazz": _("Más medios y agudos"),
        "classical": _("Más graves y algo de agudos"), "dance": _("Más graves y agudos"),
        "vocal": _("Más medios, menos graves"), "games": _("Envolvente, detalle y graves"),
        "shooters": _("Realza los pasos, sin refuerzo de graves"), "movies": _("Envolvente, diálogos y graves"),
        "night": _("Volumen igualado y diálogos claros"),
    }


def by_theme():
    """Los perfiles por temas: [(tema, título, [(nombre, descripción)])]. Los
    del usuario van al final, aunque no haya ninguno; los demás temas, solo si
    les queda algún perfil."""
    factory, notes, titles = factory_profiles(), factory_notes(), theme_titles()
    known = {fid for _theme, ids in THEMES for fid in ids}
    found, user = {}, []
    for name in list_profiles():
        try:
            data = load(name)
        except (OSError, ValueError):
            continue
        fid = data.get("factory")
        if fid not in known:
            user.append((name, ""))
            continue
        # Si el usuario lo ha cambiado, la descripción ya no vale.
        same = data.get("controls", {}).items() <= factory[fid][1].items()
        found.setdefault(fid, []).append((name, notes[fid] if same else ""))
    out = []
    for theme, ids in THEMES:
        items = [e for fid in ids for e in found.get(fid, [])]
        if items:
            out.append((theme, titles[theme], items))
    return out + [("user", titles["user"], user)]


def _write_factory(card, fid, name, ctrls):
    config.write_text(_file(name), json.dumps(
        {"name": name, "version": 1, "factory": fid, "controls": {n: v for n, v in ctrls.items() if card.has(n)}},
        indent=2, ensure_ascii=False))


def _update_old(card, done):
    """Pone al día los predeterminados de las 0.8.25 de prueba: los primeros no
    llevaban la marca «factory» y los de música tenían la curva original. Solo
    si siguen sin cambios: con ese nombre podría haber uno del usuario."""
    def here(ctrls):
        return {n: v for n, v in ctrls.items() if card.has(n)}
    for fid, (name, ctrls) in factory_profiles().items():
        if fid not in done or not exists(name):
            continue
        try:
            data = load(name)
        except (OSError, ValueError):
            continue
        found = data.get("controls")
        if (fid in MUSIC and found == here(_fx(preset=MUSIC[fid]))) or ("factory" not in data and found == here(ctrls)):
            _write_factory(card, fid, name, ctrls)


def ensure_factory(card):
    """Añade los perfiles predeterminados que falten, una sola vez cada uno: si
    el usuario borra uno no vuelve, y si ya tiene otro con ese nombre no se toca."""
    if not card.ok:
        return
    cfg = config.load()
    done = list(cfg["factory_profiles"])
    _update_old(card, done)
    new = {k: v for k, v in factory_profiles().items() if k not in done}
    if not new:
        return
    taken = {n.casefold() for n in list_profiles()}
    for fid, (name, ctrls) in new.items():
        if name.casefold() not in taken and not exists(name):
            _write_factory(card, fid, name, ctrls)
    cfg["factory_profiles"] = done + list(new)
    config.save(cfg)


# ----- perfiles de los efectos por software (otras tarjetas) -----
# Van aparte, en perfiles/software/<tarjeta>/<nombre>.json: cada uno es de una
# tarjeta concreta (la de PipeWire a la que se aplica).

SOFTFX_KEYS = ("bass", "voice", "clarity", "width", "leveler", "leveler_level", "eq_on", "eq")


def _safe(text):
    return _short(re.sub(r"[^\w\- .]", "_", text).strip()) or "x"


def soft_folder(card_name=None):
    d = folder() / "software"
    if card_name:
        d = d / _safe(card_name)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_soft(path):
    """Lee un perfil por software y comprueba su forma. ValueError si no vale."""
    from . import softfx
    try:
        with path.open() as f:
            text = f.read(MAX_SIZE + 1)
        d = json.loads(text) if len(text) <= MAX_SIZE else None
    except RecursionError:
        d = None
    if not (isinstance(d, dict) and all(isinstance(d.get(k, ""), str) for k in ("name", "card", "card_label"))
            and isinstance(d.get("softfx"), dict)):
        raise ValueError(_("El archivo no es un perfil de AE-5 Control."))
    d["softfx"] = {k: v for k, v in softfx.clean(d["softfx"]).items() if k in SOFTFX_KEYS}
    return d


def soft_exists(name, card_name):
    return (soft_folder(card_name) / f"{_safe(name)}.json").exists()


def soft_list(card_name=None):
    """Perfiles de efectos por software: lista de dicts {name, card, label, path},
    de una tarjeta o de todas, ordenados por tarjeta y nombre."""
    out = []
    for p in sorted(soft_folder().glob("*/*.json")):
        try:
            d = _read_soft(p)
        except (OSError, ValueError):
            continue
        if card_name and d.get("card") != card_name:
            continue
        out.append({"name": d.get("name", p.stem), "card": d.get("card", ""),
                    "label": d.get("card_label") or d.get("card", ""), "path": p})
    return out


def soft_flat(card_name, card_label):
    """El perfil «Plano» de una tarjeta: todos los efectos a cero. No es un
    archivo; existe siempre para cada tarjeta."""
    return {"name": _("Plano"), "card": card_name, "label": card_label, "path": None, "flat": True}


def soft_groups(extra=None):
    """Perfiles por tarjeta, cada grupo con «Plano» delante: lista de
    (card, label, [entradas]). `extra` = (card, label) de una tarjeta que debe
    salir aunque no tenga perfiles guardados (la salida actual)."""
    by_card = {}
    if extra:
        by_card[extra[0]] = (extra[1], [])
    for e in soft_list():
        by_card.setdefault(e["card"], (e["label"], []))[1].append(e)
    return [(card, label, [soft_flat(card, label)] + entries)
            for card, (label, entries) in by_card.items()]


def _key(entry):
    return "" if entry.get("flat") else entry["name"]


def soft_active(card_name):
    """Nombre del último perfil puesto en esa tarjeta ("" = Plano, None = ninguno)."""
    return (config.load().get("soft_active") or {}).get(card_name)


def _soft_values(entry):
    from . import softfx
    if entry.get("flat"):
        values = softfx.DEFAULTS
    else:
        values = _read_soft(entry["path"])["softfx"]
    return {k: (list(v) if isinstance(v, list) else v) for k, v in values.items() if k in SOFTFX_KEYS}


def soft_current(card_name):
    """Como current(), para los efectos por software de una tarjeta. «Plano» es ""."""
    from . import softfx
    now = softfx.settings()
    entries = {_key(e): e for e in [soft_flat(card_name, "")] + soft_list(card_name)}

    def is_on(key):
        try:
            return softfx.controls(dict(now, enabled=True, **_soft_values(entries[key]))) == softfx.controls(now)
        except (OSError, ValueError, KeyError, TypeError):
            return False

    return _which(soft_active(card_name), list(entries), is_on)


def soft_is_active(entry):
    return soft_active(entry["card"]) == _key(entry)


def _set_active(card_name, key):
    cfg = config.load()
    act = dict(cfg.get("soft_active") or {})
    if key is None:
        act.pop(card_name, None)
    else:
        act[card_name] = key
    cfg["soft_active"] = act
    config.save(cfg)


def soft_save(name, card_name, card_label, settings):
    data = {"name": name, "version": 1, "kind": "softfx", "card": card_name, "card_label": card_label,
            "softfx": {k: settings[k] for k in SOFTFX_KEYS}}
    p = soft_folder(card_name) / f"{_safe(name)}.json"
    config.write_text(p, json.dumps(data, indent=2, ensure_ascii=False))
    _set_active(card_name, name)
    return p


def soft_apply(entry, ae5_index):
    """Pone los efectos del perfil, los activa y manda el sonido a su tarjeta
    (si está conectada). Devuelve (ok, error)."""
    from . import pipewire, softfx
    s = softfx.settings()
    s.update(_soft_values(entry))
    s["enabled"] = True
    softfx.save_settings(s)
    _set_active(entry["card"], _key(entry))
    nodes, _d = pipewire.nodes("Audio/Sink")
    node = next((n for n in nodes if n.name == entry["card"]), None)
    if node is None:
        return False, "card"
    return softfx.route_to(node, ae5_index)


def soft_delete(entry):
    if soft_is_active(entry):
        _set_active(entry["card"], None)
    try:
        entry["path"].unlink()
    except OSError:
        pass
