# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de las traducciones. Ejecutar: python3 -m unittest discover tests"""
import ast
import gettext
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ae5control import i18n  # noqa: E402

PLACEHOLDER = re.compile(r"\{\w*\}")


def compile_po(lang):
    mo = os.path.join(tempfile.mkdtemp(), f"{lang}.mo")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "msgfmt.py"),
                    os.path.join(ROOT, "po", f"{lang}.po"), mo], check=True)
    with open(mo, "rb") as f:
        return gettext.GNUTranslations(f)


class Idiomas(unittest.TestCase):
    def test_elegir_idioma(self):
        old = dict(os.environ)
        try:
            for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
                os.environ.pop(var, None)
            os.environ["LANG"] = "es_ES.UTF-8"
            self.assertEqual(i18n.choose("auto"), "es")
            os.environ["LANG"] = "en_GB.UTF-8"
            self.assertEqual(i18n.choose("auto"), "en")
            os.environ["LANG"] = "fr_FR.UTF-8"     # sin traducción: inglés
            self.assertEqual(i18n.choose("auto"), "en")
            os.environ["LANG"] = "C.UTF-8"
            self.assertEqual(i18n.choose("auto"), "en")
            self.assertEqual(i18n.choose("es"), "es")
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_catalogos_completos(self):
        for lang in i18n.LANGS:
            if lang == "es":
                continue   # los textos del código ya están en español
            t = compile_po(lang)
            for msgid, msgstr in t._catalog.items():
                if not msgid:
                    continue
                self.assertTrue(msgstr, f"{lang}: sin traducir: {msgid!r}")
                self.assertEqual(sorted(PLACEHOLDER.findall(msgid)), sorted(PLACEHOLDER.findall(msgstr)),
                                 f"{lang}: huecos distintos en {msgid!r}")
            self.assertEqual(t.gettext("Ecualizador"), "Equalizer")

    def test_todos_los_textos_estan_en_el_catalogo(self):
        textos = set()
        for f in Path(ROOT, "ae5control").rglob("*.py"):
            for n in ast.walk(ast.parse(f.read_text())):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_" \
                        and n.args and isinstance(n.args[0], ast.Constant):
                    textos.add(n.args[0].value)
        for lang in i18n.LANGS:
            if lang != "es":
                self.assertEqual(textos - set(compile_po(lang)._catalog), set(), lang)


if __name__ == "__main__":
    unittest.main()
