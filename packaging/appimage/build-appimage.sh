#!/bin/sh
# Construye dist/AE-5_Control-VERSION-x86_64.AppImage.
# Necesita appimagetool (https://github.com/AppImage/appimagetool/releases).
# Uso: sh packaging/appimage/build-appimage.sh [ruta/a/appimagetool]
set -eu
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
TOOL="${1:-appimagetool}"
VER="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/ae5control/__init__.py")"
ID=io.github.lordgault.AE5Control
APPDIR="$(mktemp -d)/AE-5_Control.AppDir"
mkdir -p "$APPDIR"
"$SRC/tools/install.sh" /usr "$APPDIR"
install -m 755 "$SRC/packaging/appimage/AppRun" "$APPDIR/AppRun"
cp "$SRC/data/$ID.desktop" "$APPDIR/$ID.desktop"
cp "$SRC/data/$ID.png" "$APPDIR/$ID.png"
cp "$SRC/data/$ID.png" "$APPDIR/.DirIcon"     # las versiones futuras de appimagetool lo piden en PNG
mkdir -p "$SRC/dist"
OUT="$SRC/dist/AE-5_Control-$VER-x86_64.AppImage"
ARCH=x86_64 "$TOOL" "$APPDIR" "$OUT"
echo "Creado: $OUT"
