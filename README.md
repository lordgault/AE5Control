# AE-5 Control

![Icono de AE-5 Control](data/io.github.lordgault.AE5Control.svg)

**Español** · [English](#english)

Centro de control para la tarjeta de sonido **Creative Sound BlasterX AE-5 Plus** en Linux. Creative solo da su programa para Windows; AE-5 Control maneja desde una ventana lo que el driver de Linux (`snd_hda_codec_ca0132`) sí permite: salidas, ganancia de auriculares, filtro del DAC, efectos, ecualizador, micrófono y perfiles. Desde la versión 0.5 también pone efectos y ecualizador por software a las demás tarjetas del equipo (USB, HDMI…), y desde la 0.8 maneja la salida óptica con Dolby Digital 5.1 y paso directo de AC3 y DTS.

![Página de inicio de AE-5 Control](docs/capturas/inicio.png)

> ⚠️ **Hecho con IA.** El código, el icono y la documentación de AE-5 Control los ha escrito Claude, una IA de Anthropic, siguiendo las indicaciones de Patrick, autor del proyecto, que lo ha dirigido y probado en su PC. Revísalo antes de usarlo, como con cualquier programa.

> 🧪 **Versión beta (0.8.15).** Probada en un PC con Ubuntu 26.04, GNOME, PipeWire 1.6 y kernel 7.0 con una AE-5 Plus y unos auriculares Razer Kraken X Lite conectados a la tarjeta con sus dos minijacks (salida y micrófono). También se usaron unos auriculares USB Razer Barracuda X, para comprobar los efectos por software en otra tarjeta. Comprobado en ese equipo: arranque y lectura de la tarjeta, asistente, icono y menú de la bandeja, inicio con la sesión, efectos de la AE-5, ecualizador banda a banda, efectos por software con los auriculares USB, perfiles de la AE-5 y por tarjeta, cambio de tarjeta con música sonando, que la salida óptica se activa y se apaga sin dejar mudos los auriculares, y que cambiar los efectos del micrófono sin que suene nada, o cargar «Lo último que dejé» al iniciar sesión, ya no hace silbar la tarjeta, los efectos de voz del micrófono (reducción de ruido, enfoque de voz, volumen inteligente y cambio de voz) con el botón «Probar», que de momento son **experimentales** (ver «Voz metálica»), el aviso de programas que usan la AE-5 por ALSA, la marca del perfil en el menú de la bandeja, y la toma trasera de altavoces (con los Kraken X Lite enchufados en ella; con altavoces de verdad no se ha probado, pero se da por buena así). **Sin probar todavía:** la salida óptica con un receptor (ver más abajo) y el paquete Flatpak instalado.

## Qué hace

| Página | Contenido |
|---|---|
| Inicio | Estado de la tarjeta (modelo del driver, firmware, salida principal «Front», ajustes de salida), volumen de salida y entrada, perfiles rápidos de la AE-5 y de cada tarjeta |
| Salidas | Auriculares o altavoces, detección automática, ganancia de auriculares, filtro del DAC, canales y graves de los altavoces, y salida óptica (estéreo digital, Dolby Digital 5.1 y paso directo de AC3 y DTS) |
| Efectos | Surround, Crystalizer, Dialog Plus, Smart Volume y X-Bass (los procesa el DSP de la tarjeta) |
| Ecualizador | 10 bandas del DSP (−24 a +24 dB) y presets de fábrica |
| Efectos por software | Para las demás tarjetas: graves, voces, claridad, amplitud estéreo, volumen igualado y ecualizador de 10 bandas, con perfiles propios de cada tarjeta |
| Micrófono | Fuente, ganancia (Mic Boost), «What U Hear», efectos de voz y botón «Probar» (graba 5 s y lo reproduce) |
| Perfiles | Guardar, activar, exportar e importar perfiles (los efectos de voz y la ganancia del micrófono no se guardan en ellos: siguen como los dejes); inicio con la sesión; idioma del programa |
| Otras tarjetas | Controles de cualquier otra tarjeta de sonido del equipo (interruptores, volúmenes y listas) |
| Diagnóstico | Estado detallado, informe para copiar, cambios hechos por el programa, con «Deshacer», y aviso de los programas que usan la AE-5 por ALSA saltándose PipeWire |
| Primer arranque | Asistente que revisa el sistema y propone los arreglos |

- **Elegir tarjeta:** el botón de arriba, junto a la barra lateral, despliega las salidas y entradas de sonido y deja elegir por separado cuál se usa para el sonido y cuál para el micrófono. Si eliges otra tarjeta con los efectos por software activados, el sonido pasa por ellos; el reproductor no se detiene al cambiar.
- **Efectos por software:** se hacen con filtros de PipeWire (`filter-chain`), así que gastan algo de CPU. Se parecen a los de la AE-5, pero no son los algoritmos de Creative. Cada tarjeta tiene su perfil «Plano» y los que guardes; el que está en uso sale en rojo.
- **Idiomas:** español e inglés. Por defecto, el del sistema; se cambia en Perfiles → Programa.
- **Bandeja del sistema:** con «Iniciar con el sistema» activado, al iniciar sesión aparece un icono con: Abrir AE-5 Control, Salida de sonido, Entrada (micrófono), Perfiles, Auriculares/Altavoces, Efectos activados y Salir. En GNOME el icono lo muestra la extensión «Ubuntu AppIndicators», que Ubuntu trae activada.
- **Al iniciar sesión** carga lo que elijas: nada, lo último que dejaste o un perfil, y muestra solo el icono o también la ventana.
- La ventana recuerda su tamaño.
- **OBS Studio y otros programas:** usa en ellos la AE-5 por PulseAudio o PipeWire, no por ALSA. Una fuente «Dispositivo de captura de audio (ALSA)» de OBS sobre la AE-5 se pelea con PipeWire por la tarjeta y puede hacer que OBS se cuelgue al cerrar; Diagnóstico → «Otros programas» lo avisa. En OBS, cámbiala por «Captura de entrada de audio (PulseAudio)».

### Salida óptica: Dolby Digital y DTS (sin probar con receptor)

> 🙋 **Se buscan pruebas.** Si tienes la AE-5 conectada por cable óptico a un receptor o una barra de sonido con Dolby/DTS, cuéntanos cómo te va en el [aviso n.º 1](https://github.com/lordgault/AE5Control/issues/1). Sobre todo nos falta saber si funciona el **paso directo de DTS**.

En Salidas → Salida óptica hay tres modos:

- **Apagada:** las tomas analógicas de siempre (auriculares, altavoces).
- **Estéreo digital:** sonido normal en estéreo por la óptica. Con «Paso directo de AC3 y DTS» activado, el reproductor (VLC, Kodi, mpv) puede mandar al receptor la pista Dolby Digital o DTS de una película tal cual; hay que activar también el paso directo en el reproductor.
- **Dolby Digital 5.1 (AC3):** todo lo que suena en el equipo (juegos, escritorio) llega al receptor como Dolby Digital 5.1. Lo codifica el **procesador del PC** con el complemento a52 de ALSA (paquete `libasound2-plugins`), no la tarjeta: el driver de Linux no tiene el Dolby Digital Live ni el DTS Connect de Creative.

Mientras la salida óptica está activa, PipeWire solo usa la salida digital de la tarjeta y las tomas analógicas, como la de auriculares, no suenan. DTS en tiempo real no está: el único codificador libre para Linux (dcaenc) está abandonado desde 2019.

![Salida óptica](docs/capturas/salida-optica.png)

![Ecualizador](docs/capturas/eq.png)

![Efectos por software](docs/capturas/efectos-software.png)

### Arreglos del asistente

En una instalación nueva de Ubuntu, la AE-5 Plus a veces arranca mal o sin sonido por la toma trasera. El asistente revisa el sistema y propone, marcados, solo los arreglos que hacen falta. Todos se pueden deshacer desde Diagnóstico.

1. **Forzar el modelo AE-5** (`/etc/modprobe.d/ae5-plus.conf` con `options snd-hda-intel model=ae5`). Sin él, la tarjeta a veces se identifica como Sound Blaster Z y faltan la ganancia de auriculares y el filtro. Pide la contraseña y hay que reiniciar.
2. **Activar la salida principal** (el driver la llama «Front», pero es la toma trasera de la tarjeta, no el panel frontal de la caja): si está silenciada, la toma trasera no suena.
3. **Usar la salida «Línea de salida / Altavoz»** de PipeWire. Se elige a mano en Configuración → Sonido: las salidas «Auriculares / …» silencian esa salida principal («Front»).
4. **Iniciar con el sistema**: el proceso en segundo plano (`ae5-control --keeper`) pone el icono de la bandeja, carga tus ajustes y vuelve a poner «Output Select» y la detección de auriculares cuando PipeWire los restablece.
5. **Que Ubuntu no reponga los ajustes al arrancar** (enmascara `alsa-restore.service` y `alsa-state.service` y aparta `/var/lib/alsa/asound.state` sin borrarlo). Pide la contraseña. Ver «Silbido de la AE-5» más abajo.
6. Ajustes recomendados, desmarcados: Mic Boost a 30 dB; Center, LFE y Surround a 90.

### Silbido de la AE-5

Si se cambia **«Enable InFX»** (el interruptor general de los efectos del micrófono) mientras la AE-5 no está reproduciendo nada, el procesador de la tarjeta se queda mal: toda la salida silba (tonos agudos fijos) o se queda muda hasta reiniciar el ordenador. Con sonido saliendo se puede cambiar sin problema. Lo comprobamos el 21-12-2026 en el equipo de pruebas; la causa exacta dentro del driver no la sabemos.

Ubuntu, al arrancar, repone los ajustes que guardó al apagar, y lo hace cuando no suena nada; si entre ellos está ese interruptor encendido, la tarjeta arranca silbando. Por eso:

- AE-5 Control, si la salida está parada, reproduce un momento de silencio en la AE-5 mientras cambia ese interruptor (y abre también el micrófono, ver «Voz metálica» más abajo) (desde la ventana, los perfiles o al iniciar sesión). Si no consigue poner la salida en marcha, no lo cambia.
- El asistente ofrece apagar la reposición de Ubuntu, e Inicio y Diagnóstico avisan si sigue activa. Para deshacerlo a mano: `sudo systemctl unmask alsa-restore.service alsa-state.service`.
- Si ya te pasa: reinicia el ordenador.

### Voz metálica con los efectos de voz

Con el driver de Linux, al encender «Enable InFX» el procesador de la tarjeta pasa el micrófono a 16 kHz y para y vuelve a arrancar dos flujos internos (`ca0132_alt_set_vipsource` en `ca0132.c`). Comprobamos el 21-12-2026 que, si ese interruptor se cambia con el micrófono parado, o si con él encendido se activa o desactiva un efecto de voz, la voz queda metálica y distorsionada, aunque la salida suene bien. Apagarlo y encenderlo con el micrófono abierto lo arregla. Por eso AE-5 Control, al cambiar el interruptor o un efecto de voz, abre el micrófono y la salida (sin guardar nada) y, tras un efecto, apaga y enciende el interruptor. Cada cambio tarda alrededor de un segundo.

**Por qué siguen siendo experimentales.** Más tarde ese mismo día vimos que la voz también se vuelve metálica (a veces, además, acelerada) en otros momentos: al leer `/proc/asound/card0/codec#0` (el programa ya no lo lee; busca la tarjeta en `/sys/bus/hdaudio/devices`), al abrir la ventana del programa y al cargar un perfil. El programa reinicia el interruptor en esos casos, pero no siempre basta. Lo que sí ha funcionado siempre es hacerlo a mano: si la voz suena metálica, apaga y vuelve a encender «Efectos de entrada activados» en la página Micrófono y pruébalo con «Probar».

**Una causa encontrada (0.8.15).** El 21-12-2026 vimos en el equipo de pruebas que tener encendido «Grabar lo que suena» (What U Hear) deja la voz metálica; con él apagado, de momento no ha vuelto a pasar. En el driver ese interruptor solo abre o cierra la entrada de una grabación aparte de la tarjeta, así que no sabemos por qué afecta a la voz. El programa nunca lo enciende por su cuenta y lo avisa junto al interruptor. Si la voz suena metálica, apágalo primero.

### Lo que no hace (todavía)

- **Luces LED:** el kernel 7.0 no tiene controles para ellas.
- **Panel frontal de la caja:** no funciona con el driver actual.
- Dolby Digital Live, DTS Connect y Scout Mode de Creative: no existen en el driver de Linux. El Dolby Digital 5.1 se hace por software (ver «Salida óptica»).

## Instalar

Descarga el paquete de la [última versión](https://github.com/lordgault/AE5Control/releases/latest).

### .deb (Ubuntu, Debian y derivadas)

```
sudo apt install ./ae5-control_0.8.15-beta_all.deb
```

Después abre «AE-5 Control» desde el menú de aplicaciones. Para desinstalarlo: `sudo apt remove ae5-control`. Si actualizas desde la 0.1 y el guardián sigue en marcha, ciérralo antes con `pkill -f "ae5-control --keeper"` o reinicia la sesión.

### AppImage

```
chmod +x AE-5_Control-0.8.15-beta-x86_64.AppImage
./AE-5_Control-0.8.15-beta-x86_64.AppImage
```

Es una AppImage ligera: usa el Python 3, GTK 4 y libadwaita del sistema, que tienen que estar instalados (en Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).

### Flatpak

GitHub lo construye y lo añade a cada versión unos minutos después de publicarla. **Sin probar instalado.** Necesita el runtime GNOME 51 de Flathub:

```
flatpak install --user flathub org.gnome.Platform//51
flatpak install --user ./AE-5_Control-0.8.15-beta-x86_64.flatpak
```

Dentro de Flatpak, los arreglos que piden contraseña se lanzan en el sistema con `flatpak-spawn --host`.

## Requisitos

Python 3.10 o posterior, PyGObject, GTK 4, libadwaita 1.5 o posterior, alsa-lib, PipeWire y WirePlumber (`wpctl`, `pw-dump`, `pw-cli`). En Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 libasound2t64 pipewire-bin wireplumber pkexec`.

## Construir

```
sh packaging/deb/build-deb.sh                                   # → dist/ae5-control_0.8.15~beta_all.deb
sh packaging/appimage/build-appimage.sh /ruta/a/appimagetool    # → dist/AE-5_Control-0.8.15-beta-x86_64.AppImage
flatpak-builder --user --install --force-clean build-flatpak packaging/flatpak/io.github.lordgault.AE5Control.yml
```

Probar sin instalar:

```
python3 data/ae5-control                 # con la tarjeta real
AE5_SIMULAR=1 python3 data/ae5-control   # con una tarjeta simulada
python3 data/ae5-control --informe       # informe en la terminal
python3 -m unittest discover tests       # pruebas con la tarjeta simulada
AE5_LANG=en python3 data/ae5-control     # en inglés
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

Control center for the **Creative Sound BlasterX AE-5 Plus** sound card on Linux. Creative only ships its app for Windows; AE-5 Control gives you a window for what the Linux driver (`snd_hda_codec_ca0132`) does support: outputs, headphone gain, DAC filter, effects, equalizer, microphone and profiles. Since version 0.5 it also adds software effects and an equalizer to the other sound cards in the computer (USB, HDMI…), and since 0.8 it handles the optical output with Dolby Digital 5.1 and AC3/DTS passthrough.

> ⚠️ **Made with AI.** The code, icon and documentation of AE-5 Control were written by Claude, an AI by Anthropic, following the directions of Patrick, the project's author, who guided it and tested it on his PC. Review it before use, as with any program.

> 🧪 **Beta version (0.8.15).** Tested on a PC with Ubuntu 26.04, GNOME, PipeWire 1.6 and kernel 7.0 with an AE-5 Plus and a Razer Kraken X Lite headset plugged into the card with its two mini jacks (output and microphone). Razer Barracuda X USB headphones were also used, to check the software effects on another card. Checked on that PC: startup and card reading, the assistant, tray icon and menu, start with the session, the AE-5 effects, the equalizer band by band, software effects on the USB headphones, AE-5 and per-card profiles, switching cards while music plays, turning the optical output on and off without leaving the headphones silent, and that changing the microphone effects while nothing plays, or loading "The last settings I used" at login, no longer makes the card whistle, the microphone voice effects (noise reduction, voice focus, smart volume and voice change) with the "Test" button, which are **experimental** for now (see "Metallic voice"), the warning about programs that use the AE-5 through ALSA, the profile mark in the tray menu, and the rear speaker jack (with the Kraken X Lite plugged into it; not tried with real speakers, but taken as working). **Not tested yet:** the optical output with a receiver (see below) and the installed Flatpak.

The interface is in **English and Spanish** (system language by default; change it in Profiles → Program).

### What it does

- **Pages:** Home (card status, volume, quick profiles), Outputs (headphones or speakers, auto-detect, headphone gain, DAC filter, speaker channels), Effects (Surround, Crystalizer, Dialog Plus, Smart Volume, X-Bass, processed by the card's DSP), Equalizer (10 DSP bands, −24 to +24 dB, factory presets), Software effects (for other cards: bass, voices, clarity, stereo width, volume leveling and a 10-band equalizer, made with PipeWire filters; similar to the AE-5's but not Creative's algorithms, and they use some CPU), Microphone (with a "Test" button that records 5 s and plays it back), Profiles (the voice effects and the microphone gain are not stored in them: they stay as you leave them), Other cards (controls of any other sound card), Diagnostics (report, undo of every change, and a warning about programs that use the AE-5 through ALSA bypassing PipeWire) and a first-run assistant.
- **Device choice:** the top button, next to the sidebar, lets you pick the output and the input device separately. With software effects on, choosing another card sends the sound through them; the player does not stop when you switch.
- **Profiles per card:** each card has a "Flat" profile plus the ones you save; the one in use is shown in red. Home lists quick profiles for the AE-5 and for each card.
- **System tray:** with "Start with the system" on, a tray icon appears at login with the same device menus, profiles, headphones/speakers and effects switch. On GNOME it needs the «Ubuntu AppIndicators» extension, enabled by default on Ubuntu.
- **At login** it loads nothing, your last settings, or a profile, as you choose, and shows only the tray icon or the window too.
- **OBS Studio and other programs:** use the AE-5 in them through PulseAudio or PipeWire, not ALSA. An OBS "Audio Capture Device (ALSA)" source on the AE-5 fights PipeWire for the card and can make OBS hang when closing; Diagnostics → "Other programs" warns about it. In OBS, replace it with "Audio Input Capture (PulseAudio)".

### Optical output: Dolby Digital and DTS (not tested with a receiver)

> 🙋 **Testers wanted.** If your AE-5 is connected with an optical cable to a receiver or soundbar with Dolby/DTS, please tell us how it goes in [issue #1](https://github.com/lordgault/AE5Control/issues/1). Above all, we need to know whether **DTS passthrough** works.

Outputs → Optical output has three modes:

- **Off:** the usual analog jacks (headphones, speakers).
- **Digital stereo:** normal stereo over the optical cable. With "AC3 and DTS passthrough" on, the player (VLC, Kodi, mpv) can send a movie's Dolby Digital or DTS track to the receiver as is; turn on passthrough in the player too.
- **Dolby Digital 5.1 (AC3):** everything the computer plays (games, desktop) reaches the receiver as Dolby Digital 5.1. It is encoded by the **computer's CPU** with the ALSA a52 plugin (`libasound2-plugins` package), not by the card: the Linux driver does not have Creative's Dolby Digital Live or DTS Connect.

While the optical output is on, PipeWire only uses the card's digital output, so the analog jacks, such as the headphone jack, are silent. Real-time DTS is not included: the only free encoder for Linux (dcaenc) has been abandoned since 2019.

### First-run fixes

On a fresh Ubuntu install the AE-5 Plus sometimes starts in the wrong mode or with no sound on the rear jack. The assistant checks the system and only proposes the fixes that are needed, all of them reversible from Diagnostics: force the AE-5 model (`options snd-hda-intel model=ae5` in `/etc/modprobe.d/ae5-plus.conf`, needs password and reboot), unmute the main output (the driver calls it «Front», but it is the card's rear jack, not the case's front panel), use the PipeWire output «Line Out / Speaker» (the «Headphones» outputs mute that main output), stop Ubuntu from restoring the cards' saved settings at startup (see below), and start with the session to keep the output settings that PipeWire resets.

### AE-5 whistling

If **"Enable InFX"** (the main switch of the microphone effects) is changed while the AE-5 is not playing anything, the card's processor gets stuck: the whole output whistles (fixed high-pitched tones) or goes silent until you restart the computer. While sound is playing it can be changed safely. We confirmed this on 21-12-2026 on the test PC; we don't know the exact cause inside the driver.

At startup Ubuntu restores the settings it saved at shutdown, while nothing is playing, so if that switch was on the card starts up whistling. Therefore AE-5 Control plays a moment of silence on the AE-5 while it changes that switch if the output is stopped (and does not change it if it cannot start the output), and the assistant offers to turn off Ubuntu's restore (`sudo systemctl unmask alsa-restore.service alsa-state.service` undoes it). If it is already happening, restart the computer.

### Metallic voice with the voice effects

With the Linux driver, turning on "Enable InFX" makes the card's processor switch the microphone to 16 kHz and stop and restart two internal streams (`ca0132_alt_set_vipsource` in `ca0132.c`). We found on 21-12-2026 that if that switch is changed while the microphone is stopped, or a voice effect is turned on or off while it is on, the voice comes out metallic and distorted, even though the output sounds fine. Turning the switch off and on with the microphone open fixes it. So AE-5 Control opens the microphone and the output (without saving anything) while it changes the switch or a voice effect, and after a voice effect it turns the switch off and on. Each change takes about a second.

**Why they are still experimental.** Later that day we saw the voice also turn metallic (sometimes sped up as well) at other moments: when `/proc/asound/card0/codec#0` is read (the app no longer reads it; it finds the card in `/sys/bus/hdaudio/devices`), when the app window opens and when a profile is loaded. The app restarts the switch in those cases, but that is not always enough. What has always worked is doing it by hand: if your voice sounds metallic, turn "Input effects on" off and on again on the Microphone page and check it with "Test".

**One cause found (0.8.15).** On 21-12-2026 we saw on the test PC that having "Record what you hear" (What U Hear) on leaves the voice metallic; with it off, it has not happened again so far. In the driver that switch only opens or closes the input of a separate recording of the card, so we do not know why it affects the voice. The app never turns it on by itself and shows a warning next to the switch. If your voice sounds metallic, turn it off first.

### Not supported (yet)

- **LED lighting:** kernel 7.0 has no controls for it.
- **Front panel of the case:** does not work with the current driver.
- Creative's Dolby Digital Live, DTS Connect and Scout Mode: not in the Linux driver. Dolby Digital 5.1 is done in software (see "Optical output").

### Install

Download a package from the [latest release](https://github.com/lordgault/AE5Control/releases/latest).

- **.deb:** `sudo apt install ./ae5-control_0.8.15-beta_all.deb` — remove with `sudo apt remove ae5-control`.
- **AppImage:** `chmod +x AE-5_Control-0.8.15-beta-x86_64.AppImage` and run it. It is a light AppImage: it uses the system's Python 3, GTK 4 and libadwaita (on Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).
- **Flatpak:** built by GitHub and added to each release a few minutes after it is published. **Not tested installed.** It needs the GNOME 51 runtime from Flathub: `flatpak install --user flathub org.gnome.Platform//51`, then `flatpak install --user ./AE-5_Control-0.8.15-beta-x86_64.flatpak`.

Requirements: Python 3.10+, PyGObject, GTK 4, libadwaita 1.5+, alsa-lib, PipeWire and WirePlumber.

If something does not work, open an issue and paste the report from the Diagnostics page.

The look of the interface is inspired by [Project Atlas](https://github.com/1985a/project-atlas). The code is original.

### License

Copyright © 2026 Patrick.

GPL-3.0-or-later. See [LICENSE](LICENSE).
