#!/bin/sh
# Construye dist/ae5-control_VERSION_all.deb con dpkg-deb.
# Uso (desde la carpeta del proyecto): sh packaging/deb/build-deb.sh
set -eu
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
VER="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/ae5control/__init__.py")"
DEBVER="$(echo "$VER" | sed 's/-beta/~beta/')"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
chmod 755 "$STAGE"
"$SRC/tools/install.sh" /usr "$STAGE"
install -d "$STAGE/DEBIAN" "$STAGE/usr/share/doc/ae5-control"
DOC="$STAGE/usr/share/doc/ae5-control"
cat > "$DOC/copyright" <<COPY
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: AE-5 Control
Source: https://github.com/lordgault/AE5Control

Files: *
Copyright: 2026 Patrick
License: GPL-3.0-or-later
 This program is free software: you can redistribute it and/or modify it under
 the terms of the GNU General Public License as published by the Free Software
 Foundation, either version 3 of the License, or (at your option) any later
 version.
 .
 On Debian systems, the full text of the license is in
 /usr/share/common-licenses/GPL-3.
COPY
printf 'ae5-control (%s) stable; urgency=medium\n\n  * https://github.com/lordgault/AE5Control/releases\n\n -- Patrick <lordgault@users.noreply.github.com>  %s\n' \
    "$DEBVER" "$(LC_ALL=C date -R)" | gzip -9n > "$DOC/changelog.gz"
chmod 644 "$DOC/copyright" "$DOC/changelog.gz"
SIZE="$(du -sk "$STAGE/usr" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<CTRL
Package: ae5-control
Version: $DEBVER
Section: sound
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, libasound2t64 | libasound2, wireplumber, pipewire-bin, pkexec | policykit-1
Recommends: gnome-control-center
Suggests: libasound2-plugins
Maintainer: Patrick <lordgault@users.noreply.github.com>
Homepage: https://github.com/lordgault/AE5Control
Description: Centro de control de la Sound BlasterX AE-5 Plus
 Salidas, ganancia de auriculares, filtro del DAC, efectos, ecualizador,
 micrófono y perfiles de la Creative Sound BlasterX AE-5 Plus, con un
 asistente que prepara el sistema para que la tarjeta funcione.
CTRL
mkdir -p "$SRC/dist"
OUT="$SRC/dist/ae5-control_${DEBVER}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT"
echo "Creado: $OUT"
