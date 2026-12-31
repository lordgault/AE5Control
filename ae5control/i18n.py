# SPDX-License-Identifier: GPL-3.0-or-later
"""Idioma de la interfaz.

Los textos del código están en español; las traducciones son catálogos
gettext en ae5control/locale/<idioma>/LC_MESSAGES/ae5-control.mo
(fuentes en po/). El idioma se elige en Ajustes («Automático»
sigue al sistema) y se aplica al volver a abrir el programa.
"""

import gettext
import os
import re
from pathlib import Path

DOMAIN = "ae5-control"
LOCALEDIR = Path(__file__).resolve().parent / "locale"
# Idiomas de la interfaz, con su nombre en ese idioma.
LANGS = {"es": "Español", "en": "English"}
FALLBACK = "en"   # si el sistema está en un idioma sin traducción


def system_languages():
    """Códigos de idioma del sistema por orden de preferencia (p. ej. ['es', 'en'])."""
    out = []
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        if not val:
            continue
        for part in val.split(":"):
            code = part.split(".")[0].split("@")[0].split("_")[0].lower()
            if code and code not in ("c", "posix") and code not in out:
                out.append(code)
        if var != "LANGUAGE":
            break  # LC_ALL > LC_MESSAGES > LANG: manda el primero que exista
    return out


def choose(pref):
    """Idioma que se usará: el elegido, o el del sistema si es «auto»."""
    if pref in LANGS:
        return pref
    for code in system_languages():
        if code in LANGS:
            return code
    return FALLBACK


def preference():
    try:
        from . import config
        return config.load().get("language", "auto")
    except Exception:  # sin configuración legible: seguir al sistema
        return "auto"


LANG = choose(os.environ.get("AE5_LANG") or preference())
# Para que los textos propios de GTK y libadwaita (diálogos) sigan al programa.
os.environ["LANGUAGE"] = LANG
_t = gettext.translation(DOMAIN, str(LOCALEDIR), languages=[LANG], fallback=True)


_GENERIC = re.compile(r"AE-5(?! Control| Plus|:| LED|-)")
_model = None


def _(text):
    """El texto en el idioma elegido. Los del código dicen «AE-5»; en la pantalla
    sale el modelo de la tarjeta que hay en el equipo («AE-5 Plus»)."""
    global _model
    text = _t.gettext(text)
    if "AE-5" not in text:
        return text
    if _model is None:
        from . import system
        _model = system.card_model()
    return _GENERIC.sub(_model, text)
