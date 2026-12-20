#!/bin/sh
# Instala AE-5 Control bajo PREFIX (p. ej. /usr, /app o AppDir/usr).
# Uso: tools/install.sh PREFIX [DESTDIR]
set -eu
PREFIX="${1:?falta PREFIX}"
DESTDIR="${2:-}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
ID=io.github.lordgault.AE5Control
R="$DESTDIR$PREFIX"

install -d "$R/bin" "$R/share/ae5-control" "$R/share/applications" "$R/share/metainfo" \
           "$R/share/icons/hicolor/scalable/apps"
cp -r "$SRC/ae5control" "$R/share/ae5-control/"
find "$R/share/ae5-control" -name '__pycache__' -prune -exec rm -rf {} +
install -m 755 "$SRC/data/ae5-control" "$R/bin/ae5-control"
install -m 644 "$SRC/data/$ID.desktop" "$R/share/applications/$ID.desktop"
install -m 644 "$SRC/data/$ID.metainfo.xml" "$R/share/metainfo/$ID.metainfo.xml"
install -m 644 "$SRC/data/$ID.svg" "$R/share/icons/hicolor/scalable/apps/$ID.svg"
echo "Instalado en $R"
