# AE-5 Control

![Icono de AE-5 Control](data/io.github.lordgault.AE5Control.svg)

**Español** · [English](#english)

Centro de control para la tarjeta de sonido **Creative Sound BlasterX AE-5 Plus** en Linux. Creative solo da su programa para Windows; AE-5 Control maneja desde una ventana lo que el driver de Linux (`snd_hda_codec_ca0132`) sí permite: salidas, ganancia de auriculares, filtro del DAC, efectos, ecualizador, micrófono y perfiles. Desde la versión 0.5 también pone efectos y ecualizador por software a las demás tarjetas del equipo (USB, HDMI…), y desde la 0.8 maneja la salida óptica con Dolby Digital 5.1 y paso directo de AC3 y DTS.

![Página de inicio de AE-5 Control](docs/capturas/inicio.png)

> ⚠️ **Hecho con IA.** El código, el icono y la documentación de AE-5 Control los ha escrito Claude, una IA de Anthropic, siguiendo las indicaciones de Patrick, autor del proyecto, que lo ha dirigido y probado en su PC. Revísalo antes de usarlo, como con cualquier programa.

> ✅ **Versión 1.0.0, la primera estable.** Probada en un PC con Ubuntu 26.04, GNOME, PipeWire 1.6 y kernel 7.0 con una AE-5 Plus y unos auriculares Razer Kraken X Lite conectados a la tarjeta con sus dos minijacks (salida y micrófono). También se usaron unos auriculares USB Razer Barracuda X, para comprobar los efectos por software en otra tarjeta. Comprobado en ese equipo: arranque y lectura de la tarjeta, asistente, icono y menú de la bandeja, inicio con la sesión, efectos de la AE-5, ecualizador banda a banda, efectos por software con los auriculares USB, perfiles de la AE-5 y por tarjeta, cambio de tarjeta con música sonando, que la salida óptica se activa y se apaga sin dejar mudos los auriculares, y que cambiar los efectos del micrófono sin que suene nada, o cargar «Lo último que dejé» al iniciar sesión, ya no hace silbar la tarjeta, que con el ahorro de energía del audio apagado no vuelve el sonido metálico (también tras reiniciar), que la ganancia del micrófono se mantiene al cambiar de perfil, que la barra de volumen sigue a la bandeja, los efectos de voz del micrófono (reducción de ruido, enfoque de voz, volumen inteligente y cambio de voz) con el botón «Probar», que de momento son **experimentales**, el aviso de programas que usan la AE-5 por ALSA, la marca del perfil en el menú de la bandeja, los perfiles predeterminados, que el sonido y el micrófono vuelven solos al desenchufar y enchufar, y las tomas traseras de auriculares y de altavoces (esta, con los Kraken X Lite enchufados en ella; con altavoces de verdad no se ha probado, pero se da por buena así). En la 0.9 se han comprobado además encender la tarjeta de la placa madre desde el Mezclador, que la barra de volumen de Spotify sigue al Mezclador y que el contenido se adapta al ancho de la ventana. En la 1.0, además, que los efectos y el ecualizador siguen igual tras suspender el ordenador, que los efectos por software vuelven al desenchufar y enchufar los auriculares USB, y que cambiar de perfil no corta el sonido, salvo en Juegos y Cine (ver «Lo que no hace»). **Sin probar todavía:** las luces LED, la salida óptica con un receptor (ver más abajo) y el Flatpak con una tarjeta de verdad (instalado y abierto solo con una simulada).

## Qué hace

| Página | Contenido |
|---|---|
| Inicio | Estado de la tarjeta (modelo del driver, firmware, salida principal «Front», ajustes de salida), volumen de salida y entrada, perfiles rápidos de la AE-5 y de cada tarjeta |
| Mezclador | Volumen y silencio de cada programa, salida y entrada de sonido, y cuál se usa por defecto. Las tarjetas apagadas por no tener nada enchufado salen aparte, con un botón para encenderlas |
| Salidas | Auriculares o altavoces, detección automática, ganancia de auriculares, filtro del DAC, canales y graves de los altavoces, y salida óptica (estéreo digital, Dolby Digital 5.1 y paso directo de AC3 y DTS) |
| Efectos | Surround, Crystalizer, Dialog Plus, Smart Volume y X-Bass (los procesa el DSP de la tarjeta) |
| Ecualizador | 10 bandas del DSP (−24 a +24 dB), con la curva dibujada. «Preset» marca la curva del perfil puesto y deja elegir la de otro perfil o una de las de la tarjeta |
| Efectos por software | Para las demás tarjetas: graves, voces, claridad, amplitud estéreo, volumen igualado y ecualizador de 10 bandas, con perfiles propios de cada tarjeta |
| Iluminación | Luces LED de la tarjeta y de la tira: encender, color y brillo. Solo sale si el kernel las controla (ver «Luces LED») |
| Micrófono | Fuente, ganancia (Mic Boost), «What U Hear», efectos de voz y botón «Probar» (graba 5 s y lo reproduce) |
| Perfiles | Diez predeterminados por temas (videojuegos, música, cine y noche) y los tuyos: guardar, activar, exportar e importar. Los efectos de voz y la ganancia del micrófono no se guardan en ellos: siguen como los dejes |
| Otras tarjetas | Controles de cualquier otra tarjeta de sonido del equipo (interruptores, volúmenes y listas) |
| Diagnóstico | Qué hay enchufado en cada toma, estado detallado, informe para copiar, cambios hechos por el programa, con «Deshacer», y aviso de los programas que usan la AE-5 por ALSA saltándose PipeWire |
| Primer arranque | Asistente que revisa el sistema y propone los arreglos |
| Ajustes | Inicio con la sesión e idioma del programa |

- **Elegir tarjeta:** el botón de arriba, junto a la barra lateral, despliega las salidas y entradas de sonido y deja elegir por separado cuál se usa para el sonido y cuál para el micrófono. Si eliges otra tarjeta con los efectos por software activados, el sonido pasa por ellos; el reproductor no se detiene al cambiar.
- **Perfiles predeterminados:** Juegos, Disparos, Rock, Pop, Jazz, Clásica, Electrónica, Voz, Cine y Noche. Los de música parten de los presets de la tarjeta, con el doble de contraste para que se distingan. Puedes cambiarlos o borrarlos. Si mueves algo a mano, el perfil sale como «modificado».
- **Tomas de la tarjeta:** detrás, los auriculares van en la toma que está junto a la del micrófono, y los altavoces en la siguiente. Diagnóstico enseña dónde detecta algo la tarjeta.
- **Efectos por software:** se hacen con filtros de PipeWire (`filter-chain`), así que gastan algo de CPU. Se parecen a los de la AE-5, pero no son los algoritmos de Creative. Cada tarjeta tiene su perfil «Plano» y los que guardes; el que está en uso sale en rojo.
- **Idiomas:** español e inglés. Por defecto, el del sistema; se cambia en Ajustes.
- **Bandeja del sistema:** con «Iniciar con el sistema» activado, al iniciar sesión aparece un icono con: Abrir AE-5 Control, Salida de sonido, Entrada (micrófono), Perfiles, Auriculares/Altavoces, Efectos activados y Salir. En GNOME el icono lo muestra la extensión «Ubuntu AppIndicators», que Ubuntu trae activada.
- **Al iniciar sesión** carga lo que elijas: nada, lo último que dejaste o un perfil, y muestra solo el icono o también la ventana.
- La ventana recuerda su tamaño, y el contenido se adapta a su ancho.
- **OBS Studio y otros programas:** usa en ellos la AE-5 por PulseAudio o PipeWire, no por ALSA. Una fuente «Dispositivo de captura de audio (ALSA)» de OBS sobre la AE-5 se pelea con PipeWire por la tarjeta y puede hacer que OBS se cuelgue al cerrar; Diagnóstico → «Otros programas» lo avisa. En OBS, cámbiala por «Captura de entrada de audio (PulseAudio)».

### Salida óptica: Dolby Digital y DTS (sin probar con receptor)

> 🙋 **Se buscan pruebas.** Si tienes la AE-5 conectada por cable óptico a un receptor o una barra de sonido con Dolby/DTS, cuéntanos cómo te va en el [aviso n.º 1](https://github.com/lordgault/AE5Control/issues/1). Sobre todo nos falta saber si funciona el **paso directo de DTS**.

En Salidas → Salida óptica hay tres modos:

- **Apagada:** las tomas analógicas de siempre (auriculares, altavoces).
- **Estéreo digital:** sonido normal en estéreo por la óptica. Con «Paso directo de AC3 y DTS» activado, el reproductor (VLC, Kodi, mpv) puede mandar al receptor la pista Dolby Digital o DTS de una película tal cual; hay que activar también el paso directo en el reproductor.
- **Dolby Digital 5.1 (AC3):** todo lo que suena en el equipo (juegos, escritorio) llega al receptor como Dolby Digital 5.1. Lo codifica el **procesador del PC** con el complemento a52 de ALSA (paquete `libasound2-plugins`), no la tarjeta: el driver de Linux no tiene el Dolby Digital Live ni el DTS Connect de Creative.

Mientras la salida óptica está activa, PipeWire solo usa la salida digital de la tarjeta y las tomas analógicas, como la de auriculares, no suenan. DTS en tiempo real no está: el único codificador libre para Linux (dcaenc) está abandonado desde 2019.

![Salida óptica](docs/capturas/salida-optica.png)

![Perfiles](docs/capturas/perfiles.png)

![Mezclador](docs/capturas/mezclador.png)

![Ecualizador](docs/capturas/eq.png)

![Efectos por software](docs/capturas/efectos-software.png)

### Arreglos del asistente

En una instalación nueva de Ubuntu, la AE-5 Plus a veces arranca mal o sin sonido por la toma trasera. El asistente revisa el sistema y propone, marcados, solo los arreglos que hacen falta. Todos se pueden deshacer desde Diagnóstico.

1. **Forzar el modelo AE-5** (`/etc/modprobe.d/ae5-plus.conf` con `options snd-hda-intel model=ae5`). Sin él, la tarjeta a veces se identifica como Sound Blaster Z y faltan la ganancia de auriculares y el filtro. Pide la contraseña y hay que reiniciar.
2. **Activar la salida principal** (el driver la llama «Front», pero es la toma trasera de la tarjeta, no el panel frontal de la caja): si está silenciada, la toma trasera no suena.
3. **Usar la salida «Línea de salida / Altavoz»** de PipeWire. Se elige a mano en Configuración → Sonido: las salidas «Auriculares / …» silencian esa salida principal («Front»).
4. **Iniciar con el sistema**: el proceso en segundo plano (`ae5-control --keeper`) pone el icono de la bandeja, carga tus ajustes y vuelve a poner «Output Select» y la detección de auriculares cuando PipeWire los restablece. También devuelve el sonido si PipeWire elige una salida «Auriculares / …» al desenchufar y enchufar.
5. **Que Ubuntu no reponga los ajustes al arrancar** (enmascara `alsa-restore.service` y `alsa-state.service` y aparta `/var/lib/alsa/asound.state` sin borrarlo; a mano se deshace con `sudo systemctl unmask alsa-restore.service alsa-state.service`). Pide la contraseña.
6. **Apagar el ahorro de energía del audio** (`/etc/modprobe.d/ae5-ahorro.conf` con `options snd-hda-intel power_save=0`). Es la causa del sonido metálico y del silbido; ver más abajo. Pide la contraseña y vale sin reiniciar.
7. Ajustes recomendados, desmarcados: Mic Boost a 30 dB; Center, LFE y Surround a 90.

### Sonido metálico y silbido: la causa

**La causa es el ahorro de energía del audio de Linux.** Ubuntu viene configurado para dormir las tarjetas de sonido tras un segundo sin uso (`power_save=1` en el driver `snd_hda_intel`). En la AE-5, si después cambia algún ajuste interno, el procesador de la tarjeta puede quedarse mal, y pasa una de estas cosas:

- La voz del micrófono, y a veces todo el sonido, suena metálica, distorsionada o acelerada.
- Toda la salida silba o se queda muda hasta reiniciar el ordenador.

Lo encontró Patrick probando en su equipo. El 21-12-2026 bastaba con cambiar «Enable InFX» (el interruptor general de los efectos del micrófono) sin que sonara nada para estropear la tarjeta. El 22-12-2026, con el ahorro de energía apagado, los mismos cambios no la estropearon, tampoco con «Grabar lo que suena» encendido ni después de reiniciar. Qué falla exactamente dentro del driver al despertar la tarjeta no lo sabemos.

**Cómo se arregla.** En Primer arranque, aplica «Apagar el ahorro de energía del audio». Pide la contraseña una vez, vale sin reiniciar y se mantiene en cada arranque. Si la tarjeta ya silba, reinicia después. Para hacerlo a mano, sin el programa:

```
echo 'options snd-hda-intel power_save=0' | sudo tee /etc/modprobe.d/ae5-ahorro.conf
echo 0 | sudo tee /sys/module/snd_hda_intel/parameters/power_save
```

El ajuste afecta a todas las tarjetas que usan ese driver, como la integrada en la placa y la de la gráfica: tampoco se duermen y gastan algo más. Se deshace desde Diagnóstico, o borrando ese archivo y reiniciando.

**Si prefieres dejar el ahorro encendido,** AE-5 Control solo mantiene una precaución: reproduce silencio mientras cambia el interruptor general de los efectos del micrófono, para que la tarjeta no se quede silbando. La voz metálica no la evita. Hasta la 0.8.20 había más precauciones, pero no siempre bastaban; se quitaron en la 0.8.25. En las versiones 0.8.10 y 0.8.15 dábamos otras causas, como «Grabar lo que suena»; con el ahorro apagado, ese interruptor no dio problemas.

### Luces LED (sin probar en una tarjeta)

La página «Iluminación» depende del kernel. Desde el 7.4, el driver controla la tira de LED conectada a la tarjeta. Las cinco luces de la propia tarjeta están en el código del 7.5, que sigue en desarrollo (consultado el 27-12-2026). Con un kernel anterior, como el 7.0 de Ubuntu 26.04, la página no aparece.

El driver solo pone colores fijos, sin animaciones. Hemos hecho la página con el código del driver y una tarjeta simulada: si tienes un kernel que controle las luces, cuéntanos en [un aviso](https://github.com/lordgault/AE5Control/issues) si te funcionan.

![Página Iluminación, con una tarjeta simulada](docs/capturas/iluminacion.png)

### Lo que no hace (todavía)

- **Panel frontal de la caja:** no funciona con el driver actual.
- **Un corte de unos 0,03 segundos** al entrar o salir de los perfiles Juegos y Cine: lo hace la tarjeta al encender o apagar X-Bass.
- Dolby Digital Live, DTS Connect y Scout Mode de Creative: no existen en el driver de Linux. El Dolby Digital 5.1 se hace por software (ver «Salida óptica»).

## Instalar

Descarga el paquete de la [última versión](https://github.com/lordgault/AE5Control/releases/latest).

### .deb (Ubuntu, Debian y derivadas)

```
sudo apt install ./ae5-control_1.0.0_all.deb
```

Después abre «AE-5 Control» desde el menú de aplicaciones. Para desinstalarlo: `sudo apt remove ae5-control`. Si actualizas desde la 0.1 y el guardián sigue en marcha, ciérralo antes con `pkill -f "ae5-control --keeper"` o reinicia la sesión.

### AppImage

```
chmod +x AE-5_Control-1.0.0-x86_64.AppImage
./AE-5_Control-1.0.0-x86_64.AppImage
```

Es una AppImage ligera: usa el Python 3, GTK 4 y libadwaita del sistema, que tienen que estar instalados (en Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).

### Flatpak

GitHub lo construye y lo añade a cada versión unos minutos después de publicarla. Instalado y abierto con una tarjeta simulada; **sin probar con una de verdad.** Necesita el runtime GNOME 51 de Flathub:

```
flatpak install --user flathub org.gnome.Platform//51
flatpak install --user ./AE-5_Control-1.0.0-x86_64.flatpak
```

Dentro de Flatpak, los arreglos que piden contraseña se lanzan en el sistema con `flatpak-spawn --host`.

## Requisitos

Python 3.10 o posterior, PyGObject, GTK 4, libadwaita 1.5 o posterior, alsa-lib, PipeWire y WirePlumber (`wpctl`, `pw-dump`, `pw-cli`). En Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 libasound2t64 pipewire-bin wireplumber pkexec`.

## Construir

```
sh packaging/deb/build-deb.sh                                   # → dist/ae5-control_1.0.0_all.deb
sh packaging/appimage/build-appimage.sh /ruta/a/appimagetool    # → dist/AE-5_Control-1.0.0-x86_64.AppImage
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

> ✅ **Version 1.0.0, the first stable one.** Tested on a PC with Ubuntu 26.04, GNOME, PipeWire 1.6 and kernel 7.0 with an AE-5 Plus and a Razer Kraken X Lite headset plugged into the card with its two mini jacks (output and microphone). Razer Barracuda X USB headphones were also used, to check the software effects on another card. Checked on that PC: startup and card reading, the assistant, tray icon and menu, start with the session, the AE-5 effects, the equalizer band by band, software effects on the USB headphones, AE-5 and per-card profiles, switching cards while music plays, turning the optical output on and off without leaving the headphones silent, and that changing the microphone effects while nothing plays, or loading "The last settings I used" at login, no longer makes the card whistle, that with audio power saving off the metallic sound does not come back (also after a restart), that the microphone gain stays the same when switching profiles, that the volume slider follows the tray, the microphone voice effects (noise reduction, voice focus, smart volume and voice change) with the "Test" button, which are **experimental** for now, the warning about programs that use the AE-5 through ALSA, the profile mark in the tray menu, the built-in profiles, that sound and microphone come back on their own after unplugging and plugging in, and the rear headphone and speaker jacks (the latter with the Kraken X Lite plugged into it; not tried with real speakers, but taken as working). Also checked in 0.9: turning on the motherboard's sound card from the Mixer, Spotify's own volume bar following the Mixer, and the content adapting to the window width. In 1.0, also that the effects and the equalizer stay the same after suspending the computer, that the software effects come back after unplugging and plugging in the USB headphones, and that switching profiles does not cut the sound, except in Games and Movies (see "Not supported (yet)"). **Not tested yet:** the LED lights, the optical output with a receiver (see below) and the Flatpak with a real card (installed and opened only with a simulated one).

The interface is in **English and Spanish** (system language by default; change it in Settings).

### What it does

- **Pages:** Home (card status, volume, quick profiles), Mixer (volume and mute of each program, output and input, and which one is the default; cards that are off because nothing is plugged in are listed apart, with a button to turn them on), Outputs (headphones or speakers, auto-detect, headphone gain, DAC filter, speaker channels), Effects (Surround, Crystalizer, Dialog Plus, Smart Volume, X-Bass, processed by the card's DSP), Equalizer (10 DSP bands, −24 to +24 dB, with the curve drawn; "Preset" shows the curve of the current profile and lets you pick another profile's or one of the card's own), Software effects (for other cards: bass, voices, clarity, stereo width, volume leveling and a 10-band equalizer, made with PipeWire filters; similar to the AE-5's but not Creative's algorithms, and they use some CPU), Lighting (LED lights; only shown if the kernel controls them, see "LED lights"), Microphone (with a "Test" button that records 5 s and plays it back), Profiles (ten built-in ones by theme, plus your own; the voice effects and the microphone gain are not stored in them: they stay as you leave them), Other cards (controls of any other sound card), Diagnostics (what is plugged into each jack, report, undo of every change, and a warning about programs that use the AE-5 through ALSA bypassing PipeWire), a first-run assistant and Settings (start with the session, language).
- **Device choice:** the top button, next to the sidebar, lets you pick the output and the input device separately. With software effects on, choosing another card sends the sound through them; the player does not stop when you switch.
- **Built-in profiles:** Games, Shooters, Rock, Pop, Jazz, Classical, Electronic, Vocal, Movies and Night. The music ones start from the card's presets, with twice the contrast so you can tell them apart. You can change or delete them. If you move something by hand, the profile shows as "modified".
- **Card jacks:** on the back, headphones go into the jack next to the microphone one, and speakers into the next one. Diagnostics shows where the card detects something.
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

On a fresh Ubuntu install the AE-5 Plus sometimes starts in the wrong mode or with no sound on the rear jack. The assistant checks the system and only proposes the fixes that are needed, all of them reversible from Diagnostics: force the AE-5 model (`options snd-hda-intel model=ae5` in `/etc/modprobe.d/ae5-plus.conf`, needs password and reboot), unmute the main output (the driver calls it «Front», but it is the card's rear jack, not the case's front panel), use the PipeWire output «Line Out / Speaker» (the «Headphones» outputs mute that main output), stop Ubuntu from restoring the cards' saved settings at startup (undo by hand: `sudo systemctl unmask alsa-restore.service alsa-state.service`), turn off audio power saving, which causes the metallic sound and the whistling (see below), and start with the session to keep the output settings that PipeWire resets, and to bring the sound back if PipeWire picks a «Headphones» output after unplugging and plugging in.

### Metallic sound and whistling: the cause

**The cause is Linux audio power saving.** Ubuntu is set up to put sound cards to sleep after one second without use (`power_save=1` in the `snd_hda_intel` driver). On the AE-5, if an internal setting changes after that, the card's processor can get stuck, and one of these things happens:

- The microphone voice, and sometimes all sound, comes out metallic, distorted or sped up.
- The whole output whistles or goes silent until you restart the computer.

Patrick found it while testing on his PC. On 21-12-2026, changing "Enable InFX" (the main switch of the microphone effects) while nothing was playing was enough to break the card. On 22-12-2026, with power saving off, the same changes did not break it, not even with "Record what you hear" on or after a restart. We don't know exactly what fails inside the driver when the card wakes up.

**How to fix it.** On the First run page, apply "Turn off audio power saving". It asks for your password once, works without a restart and is kept at every startup. If the card is already whistling, restart afterwards. To do it by hand, without the app:

```
echo 'options snd-hda-intel power_save=0' | sudo tee /etc/modprobe.d/ae5-ahorro.conf
echo 0 | sudo tee /sys/module/snd_hda_intel/parameters/power_save
```

The setting affects every card that uses that driver, such as the one built into the motherboard and the graphics card's: they do not sleep either and use a little more power. Undo it from Diagnostics, or delete that file and restart.

**If you prefer to keep power saving on,** AE-5 Control keeps only one precaution: it plays silence while it changes the main switch of the microphone effects, so the card is not left whistling. It does not prevent the metallic voice. Up to 0.8.20 there were more precautions, but they were not always enough; they were removed in 0.8.25. In versions 0.8.10 and 0.8.15 we gave other causes, such as "Record what you hear"; with power saving off, that switch caused no trouble.

### LED lights (not tested on a card)

The "Lighting" page depends on the kernel. Since 7.4, the driver controls the LED strip connected to the card. The five lights on the card itself are in the code of 7.5, still in development (checked on 2026-12-27). With an older kernel, such as Ubuntu 26.04's 7.0, the page is not shown.

The driver only sets fixed colors, with no animations. We built the page from the driver's code and a simulated card: if your kernel controls the lights, tell us in [an issue](https://github.com/lordgault/AE5Control/issues) whether they work for you.

![Lighting page, with a simulated card](docs/capturas/iluminacion.png)

### Not supported (yet)

- **Front panel of the case:** does not work with the current driver.
- **A cut of about 0.03 seconds** when entering or leaving the Games and Movies profiles: the card does it when X-Bass is turned on or off.
- Creative's Dolby Digital Live, DTS Connect and Scout Mode: not in the Linux driver. Dolby Digital 5.1 is done in software (see "Optical output").

### Install

Download a package from the [latest release](https://github.com/lordgault/AE5Control/releases/latest).

- **.deb:** `sudo apt install ./ae5-control_1.0.0_all.deb` — remove with `sudo apt remove ae5-control`.
- **AppImage:** `chmod +x AE-5_Control-1.0.0-x86_64.AppImage` and run it. It is a light AppImage: it uses the system's Python 3, GTK 4 and libadwaita (on Ubuntu: `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`).
- **Flatpak:** built by GitHub and added to each release a few minutes after it is published. Installed and opened with a simulated card; **not tested with a real one.** It needs the GNOME 51 runtime from Flathub: `flatpak install --user flathub org.gnome.Platform//51`, then `flatpak install --user ./AE-5_Control-1.0.0-x86_64.flatpak`.

Requirements: Python 3.10+, PyGObject, GTK 4, libadwaita 1.5+, alsa-lib, PipeWire and WirePlumber.

If something does not work, open an issue and paste the report from the Diagnostics page.

The look of the interface is inspired by [Project Atlas](https://github.com/1985a/project-atlas). The code is original.

### License

Copyright © 2026 Patrick.

GPL-3.0-or-later. See [LICENSE](LICENSE).
