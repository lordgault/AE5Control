#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compila un .po en .mo sin depender del paquete gettext.

Uso: python3 tools/msgfmt.py entrada.po salida.mo
Admite lo que usan los catálogos de AE-5 Control: msgid/msgstr de varias
líneas, cabecera y entradas marcadas «fuzzy» (que se omiten). Sin plurales.
"""
import ast
import struct
import sys


def parse(path):
    entries, cur, key, fuzzy = {}, {}, None, False

    def flush():
        nonlocal cur, fuzzy
        if "msgid" in cur and cur.get("msgstr") and not fuzzy:
            entries[cur["msgid"]] = cur["msgstr"]
        cur, fuzzy = {}, False

    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("#,") and "fuzzy" in line:
            if "msgid" in cur:
                flush()
            fuzzy = True
        elif line.startswith("#") or not line:
            if not line and "msgid" in cur:
                flush()
        elif line.startswith("msgid "):
            if "msgid" in cur:
                flush()
            key = "msgid"
            cur[key] = ast.literal_eval(line[6:])
        elif line.startswith("msgstr "):
            key = "msgstr"
            cur[key] = ast.literal_eval(line[7:])
        elif line.startswith('"') and key:
            cur[key] += ast.literal_eval(line)
    flush()
    return entries


def write_mo(entries, out):
    keys = sorted(entries)
    ids = [k.encode("utf-8") for k in keys]
    strs = [entries[k].encode("utf-8") for k in keys]
    n = len(keys)
    o_ids = 7 * 4
    o_strs = o_ids + n * 8
    data_start = o_strs + n * 8
    id_tab, str_tab, blob = [], [], b""
    for s in ids:
        id_tab.append((len(s), data_start + len(blob)))
        blob += s + b"\0"
    for s in strs:
        str_tab.append((len(s), data_start + len(blob)))
        blob += s + b"\0"
    head = struct.pack("<7I", 0x950412DE, 0, n, o_ids, o_strs, 0, 0)
    tabs = b"".join(struct.pack("<2I", *t) for t in id_tab + str_tab)
    with open(out, "wb") as f:
        f.write(head + tabs + blob)


if __name__ == "__main__":
    write_mo(parse(sys.argv[1]), sys.argv[2])
