# AE-5 Control

![Icono de AE-5 Control](data/io.github.lordgault.AE5Control.svg)

**Español** · [English](#english)

Centro de control para la tarjeta de sonido **Creative Sound BlasterX AE-5 Plus** en Linux. Creative solo da su programa para Windows; AE-5 Control maneja desde una ventana lo que el driver de Linux (`snd_hda_codec_ca0132`) sí permite: salidas, ganancia de auriculares, filtro del DAC, efectos, ecualizador, micrófono y perfiles.

![Página de inicio de AE-5 Control](docs/capturas/inicio.png)

> ⚠️ **Hecho con IA.** El código, el icono y la documentación de AE-5 Control los ha escrito Claude, una IA de Anthropic, siguiendo las indicaciones de Patrick, autor del proyecto, que lo ha dirigido y probado en su PC. Revísalo antes de usarlo, como con cualquier programa.

> 🧪 **Versión beta (0.1).** Probada en un PC con Ubuntu 26.04, GNOME, PipeWire y kernel 7.0 con una AE-5 Plus. Comprobado con la tarjeta real: arranca y lee la tarjeta, el asistente, el icono de la bandeja, el inicio con la sesión y el tamaño de la ventana. **Sin probar todavía con la tarjeta real:** el efecto audible de cada efecto, el ecualizador, el micrófono, los perfiles, los altavoces y la salida óptica. Lo que no se ha probado aparece marcado «sin probar» en el programa.

## Qué hace

| Página | Contenido |
|---|---|
| Inicio | Estado de la tarjeta (modelo del driver, firmware, salida principal «Front», ajustes de salida), volumen de salida y entrada, perfiles rápidos |
| Salidas | Auriculares o altavoces, detección automática, ganancia de auriculares, filtro del DAC, canales y graves de los altavoces |
| Efectos | Surround, Crystalizer, Dialog Plus, Smart Volume y X-Bass (los procesa el DSP de la tarjeta) |
| Ecualizador | 10 bandas del DSP (−24 a +24 dB) y presets de fábrica |
| Micrófono | Fuente, ganancia (Mic Boost), «What U Hear» y efectos de voz |
| Perfiles | Guardar, activar, exportar e importar perfiles; inicio con la sesión |
| Otras tarjetas | Controles de cualquier otra tarjeta de sonido del equipo (interruptores, volúmenes y listas) |
| Diagnóstico | Estado detallado, informe para copiar y cambios hechos por el programa, con «Deshacer» |
| Primer arranque | Asistente que revisa el sistema y propone los arreglos |

- **Elegir tarjeta:** el botón de arriba a la izquierda despliega las salidas y entradas de sonido y deja elegir por separado cuál se usa para el sonido y cuál para el micrófono.
- **Bandeja del sistema:** con «Iniciar con el sistema» activado, al iniciar sesión aparece un icono con: Abrir AE-5 Control, Salida de sonido, Entrada (micrófono), Perfiles, Auriculares/Altavoces, Efectos activados y Salir. En GNOME el icono lo muestra la extensión «Ubuntu AppIndicators», que Ubuntu trae activada.
- **Al iniciar sesión** carga lo que elijas: nada, lo último que dejaste o un perfil.
- La ventana recuerda su tamaño.

![Ecualizador](docs/capturas/eq.png)

### Arreglos del asistente

En una instalación nueva de Ubuntu, la AE-5 Plus a veces arranca mal o sin sonido por la toma trasera. El asistente revisa el sistema y propone, marcados, solo los arreglos que hacen falta. Todos se pueden deshacer desde Diagnóstico.

1. **Forzar el modelo AE-5** (`/etc/modprobe.d/ae5-plus.conf` con `options snd-hda-intel model=ae5`). Sin él, la tarjeta a veces se identifica como Sound Blaster Z y faltan la ganancia de auriculares y el filtro. Pide la contraseña y hay que reiniciar.
2. **Activar la salida principal** (el driver la llama «Front», pero es la toma trasera de la tarjeta, no el panel frontal de la caja): si está silenciada, la toma trasera no suena.
3. **Usar la salida «Línea de salida / Altavoz»** de PipeWire. Se elige a mano en Configuración → Sonido: las salidas «Auriculares / …» silencian esa salida principal («Front»).
4. **Iniciar con el sistema**: el proceso en segundo plano (`ae5-control --keeper`) pone el icono de la bandeja, carga tus ajustes y vuelve a poner «Output Select» y la detección de auriculares cuando PipeWire los restablece.
5. Ajustes recomendados, desmarcados: Mic Boost a 30 dB; Center, LFE y Surround a 90.

### Lo que no hace (todavía)

- **Luces LED:** el kernel 7.0 no tiene controles para ellas.
- **Panel frontal de la caja:** no funciona con el driver actual.
- Dolby Digital Live, DTS Connect y Scout Mode: no existen en el driver de Linux.
- La interfaz está solo en español.

## Instalar

Descarga el paquete de la [última versión](https://github.com/lordgault/AE5Control/releases/latest).

### .deb (Ubuntu, Debian y derivadas)

```
sudo apt install ./ae5-control_0.1.0-beta_all.deb
```

Después abre «AE-5 Control» desde el menú de aplicaciones. Para desinstalarlo: `sudo apt remove ae5-control`.

### AppImage

```
chmod +x AE-5_Control-0.1.0-beta-x86_64.AppImage
./AE-5_Control-0.1.0-beta-x86_64.AppImage
```

Es una AppImage ligera: usa el Python 3, GTK 4 y libadwaita del sistema, que tienen que estar instalados (en Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).

### Flatpak

Todavía no hay paquete Flatpak. El manifiesto está en `packaging/flatpak/`, sin probar.

## Requisitos

Python 3.10 o posterior, PyGObject, GTK 4, libadwaita 1.5 o posterior, alsa-lib y WirePlumber (`wpctl`). En Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 libasound2t64 wireplumber pkexec`.

## Construir

```
sh packaging/deb/build-deb.sh                                   # → dist/ae5-control_0.1.0-beta_all.deb
sh packaging/appimage/build-appimage.sh /ruta/a/appimagetool    # → dist/AE-5_Control-0.1.0-beta-x86_64.AppImage
flatpak-builder --user --install --force-clean build-flatpak packaging/flatpak/io.github.lordgault.AE5Control.yml   # sin probar
```

Probar sin instalar:

```
python3 data/ae5-control                 # con la tarjeta real
AE5_SIMULAR=1 python3 data/ae5-control   # con una tarjeta simulada
python3 data/ae5-control --informe       # informe en la terminal
python3 -m unittest discover tests       # pruebas con la tarjeta simulada
```

## Avisos

Si algo no funciona, abre un aviso (*issue*) en GitHub y pega el informe de la página Diagnóstico.

El aspecto de la interfaz está inspirado en [Project Atlas](https://github.com/1985a/project-atlas). El código es propio.

## Licencia

Copyright © 2026 Patrick.

GPL-3.0-or-later. Consulta [LICENSE](LICENSE).

---

<a id="english"></a>
## English

Control center for the **Creative Sound BlasterX AE-5 Plus** sound card on Linux. Creative only ships its app for Windows; AE-5 Control gives you a window for what the Linux driver (`snd_hda_codec_ca0132`) does support: outputs, headphone gain, DAC filter, effects, equalizer, microphone and profiles.

> ⚠️ **Made with AI.** The code, icon and documentation of AE-5 Control were written by Claude, an AI by Anthropic, following the directions of Patrick, the project's author, who guided it and tested it on his PC. Review it before use, as with any program.

> 🧪 **Beta version (0.1).** Tested on a PC with Ubuntu 26.04, GNOME, PipeWire and kernel 7.0 with an AE-5 Plus. Checked with the real card: startup and card reading, the assistant, the tray icon, start with the session and the window size. **Not yet tested with the real card:** the audible result of each effect, the equalizer, the microphone, profiles, speakers and the optical output. Untested parts are marked «sin probar» in the app.

**The interface is in Spanish only** for now.

### What it does

- **Pages:** Home (card status, volume, quick profiles), Outputs (headphones or speakers, auto-detect, headphone gain, DAC filter, speaker channels), Effects (Surround, Crystalizer, Dialog Plus, Smart Volume, X-Bass, processed by the card's DSP), Equalizer (10 DSP bands, −24 to +24 dB, factory presets), Microphone, Profiles, Other cards (controls of any other sound card), Diagnostics (report and undo of every change) and a first-run assistant.
- **Device choice:** the top-left button lets you pick the output and the input device separately.
- **System tray:** with «Iniciar con el sistema» (start with the system) on, a tray icon appears at login with the same device menus, profiles, headphones/speakers and effects switch. On GNOME it needs the «Ubuntu AppIndicators» extension, enabled by default on Ubuntu.
- **At login** it loads nothing, your last settings, or a profile, as you choose.

### First-run fixes

On a fresh Ubuntu install the AE-5 Plus sometimes starts in the wrong mode or with no sound on the rear jack. The assistant checks the system and only proposes the fixes that are needed, all of them reversible from Diagnostics: force the AE-5 model (`options snd-hda-intel model=ae5` in `/etc/modprobe.d/ae5-plus.conf`, needs password and reboot), unmute the main output (the driver calls it «Front», but it is the card's rear jack, not the case's front panel), use the PipeWire output «Line Out / Speaker» (the «Headphones» outputs mute that main output), and start with the session to keep the output settings that PipeWire resets.

### Not supported (yet)

- **LED lighting:** kernel 7.0 has no controls for it.
- **Front panel of the case:** does not work with the current driver.
- Dolby Digital Live, DTS Connect and Scout Mode: not in the Linux driver.

### Install

Download a package from the [latest release](https://github.com/lordgault/AE5Control/releases/latest).

- **.deb:** `sudo apt install ./ae5-control_0.1.0-beta_all.deb` — remove with `sudo apt remove ae5-control`.
- **AppImage:** `chmod +x AE-5_Control-0.1.0-beta-x86_64.AppImage` and run it. It is a light AppImage: it uses the system's Python 3, GTK 4 and libadwaita (on Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).
- **Flatpak:** not available yet; the manifest in `packaging/flatpak/` is untested.

Requirements: Python 3.10+, PyGObject, GTK 4, libadwaita 1.5+, alsa-lib and WirePlumber.

If something does not work, open an issue and paste the report from the Diagnostics page.

The look of the interface is inspired by [Project Atlas](https://github.com/1985a/project-atlas). The code is original.

### License

Copyright © 2026 Patrick.

GPL-3.0-or-later. See [LICENSE](LICENSE).
