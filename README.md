# Wristsmith: Wear OS watch face maker

Make your own watch faces for Galaxy Watch, Pixel Watch and other Wear OS watches. Pick a picture, a background, the light, the hands
and the numerals, watch the result move on screen, and put it on your wrist.

![Eight watch faces made with the program](docs/images/cover.webp)

The light is not a canned animation: it follows the tilt of your wrist. With `soft`,
a pool of light runs across the artwork while the background lights up on the opposite
side. With `holo`, the colors turn like those of a holographic sticker.

![The light following the wrist](docs/images/light.webp)

## Getting started

You need [Python 3.11 or newer](https://www.python.org/downloads/). Download this
project (**Code** button, then **Download ZIP**), open a terminal in its folder and run:

```
pip install -r requirements.txt
python -m wristsmith editor
```

The editor opens in your browser. Move the mouse to tilt the wrist.

![The visual editor](docs/images/editor.webp)

The editor speaks **English, Brazilian Portuguese, Spanish and Russian**. It starts in
your browser's language, and the menu at the top right changes it.

### Widgets

Heart rate, steps, battery, date, moon phase, weather and more: 30 kinds, drawn as rings,
dials with a needle, bars, text or date windows. Some are spaces that apps on the watch fill in.

![Analog calendar, Health and Captain, three watch faces with widgets](docs/images/widgets.webp)

Drag them from the panel to the screen, move them around and pull the corner to resize.
The artwork, the time and the numerals move the same way, and Ctrl+Z undoes.

![Dragging a widget in the editor](docs/images/editor-widgets.webp)

The widgets have not been tried on a real watch yet, and the weather ones need Wear OS 5.
Every option is in [docs/options.md](docs/options.md).

### Effects and layers

24 effects, up to five at once. Some follow your wrist, such as a glare on the glass, polished
metal, an oil film or glitter. Others move by themselves: snow, rain, lightning, fog, embers,
bubbles, aurora, radar, falling code. Each one can cover everything, only the artwork or only the background.

![Six watch faces with effects](docs/images/effects.webp)

Layers are pictures stacked at different depths: when you tilt your wrist, the one in front
separates from the ones behind. They can also spin, swing, pulse or hover. To lift your artwork
off its background, open **Layers** and click **Make the artwork float**.

![Layers moving with the wrist, and gears turning](docs/images/layers.webp)

These have not been tried on a real watch yet either. The more things move, the more battery
the watch uses; effects rest while the always-on screen is showing.

That is all you need to play around and save your ideas. The next two parts are for
putting them on a watch.

## Which watches work

Round watches with **Wear OS 4 or newer**. Faces are drawn at 480x480 and the system
scales them to other screens.

| Watch | Screen | Status |
|---|---|---|
| Galaxy Watch 7, 44 mm | 480x480 | Tested with an earlier version of this code |
| Galaxy Watch Ultra | 480x480 | Compatible, not tested yet |
| Galaxy Watch 8 and 6, 44 mm | 480x480 | Compatible, not tested yet |
| Galaxy Watch 7 and 6, 40 mm | 432x432 | Compatible, not tested yet |
| Galaxy Watch 5 and 4, updated | up to 450x450 | Compatible, not tested yet |
| Pixel Watch, all of them | varies | Compatible, not tested yet |

It does not work on Apple Watch, on Galaxy watches with Tizen (Watch 3, Active and
older), or on Amazfit, Garmin, Huawei and fitness bands.

Tried one from the list? Open an issue with the model and how it went, and the table
gets updated.

## Preparing the computer

Only once. Install Java, a [JDK 17 or newer](https://adoptium.net), and run:

```
python -m wristsmith setup
```

It downloads the official Android tools (about 130 MB) to a `.wristsmith` folder inside
your user folder. If you already use Android Studio and have `ANDROID_HOME` set, you can
skip this.

## Putting it on the watch

**On the watch** (names may vary a little between brands):

1. Go to **Settings › About watch › Software information** and tap **Software version** seven times.
2. Go back and open **Developer options**. Turn on **ADB debugging** and **Wireless debugging**.
3. Inside **Wireless debugging**, tap **Pair new device**. An address and a code show up.

**On the computer**, on the same Wi-Fi, with the watch screen on:

```
python -m wristsmith pair 192.168.0.10:41234
```

Go back one screen on the watch. The address shown there has **a different port**, and
that is the one to connect to:

```
python -m wristsmith connect 192.168.0.10:37123
python -m wristsmith install examples/original/pilot.toml
```

The **Put on watch** button in the editor does the same. When you are done, turn wireless
debugging off: it drains the battery and leaves a door open on your network.

## Tutorial: your first watch face

Each watch face is a text file. Create one:

```
python -m wristsmith new my_faces/wolf.toml
```

Put a picture in the same folder and edit the file:

```toml
[general]
name = "Wolf"
id = "wolf"

[art]
file = "wolf.png"
size = 360
remove_background = true    # plain backdrop? it goes away

[background]
style = "guilloche"
color = "#9fb4c8"

[light]
effect = "soft"
strength = 1.6
on_background = "opposite"  # the background lights up on the other side

[hands]
style = "sword"
accent = "#3fa7ff"          # color of the second hand

[numerals]
show = "roman"              # or "arabic", or "none"
which = "quarters"          # or "all"
font = "cinzel"
finish = "metal"
color = "#cfd8e3"

[info]
gap = 80                    # makes room for the VI
```

Look at it before installing:

```
python -m wristsmith preview my_faces/wolf.toml
```

Whatever you leave out keeps its default. If you misspell an option, the program tells
you which one you probably meant.

### Several versions in one file

Write only what changes in each. The FalleN examples do this:

```toml
[variants.digital]
name = "Digital"
time.type = "digital"

[variants.roman]
name = "XII-III-VI-IX"
numerals.show = "roman"
```

All of them are built unless you ask for one with `-v roman`.

### Common problems

| What happens | What to do |
|---|---|
| The light moves the wrong way | `invert_x = true` or `invert_y = true` in `[light]` |
| The movement looks jerky | Raise `smoothing` in `[light]`. The watch only reads the sensor about 15 times a second |
| A numeral covers the artwork | Move it with `positions = { 3 = [443, 236] }`, or put it on a disc with `disc = "dark"` |
| A pale name gets lost in pale artwork | `darken_neutrals` in `[art]` darkens the grays and spares the colors |
| "Signed with another key" | That face came from another computer. Uninstall it on the watch and install again |
| It does not connect | Wake the watch screen and check the port: it changes every time debugging is turned on |

## What you can change

There are 123 options, all listed in **[docs/options.md](docs/options.md)**. The main ones:

**Hands** (`style` and `seconds` in `[hands]`), with any color, length and width:

![32 hand styles and nine second hands](docs/images/hands.webp)

**Fonts** (`font`, in `[time]` and `[numerals]`). The path of your own `.ttf` works too:

![Sixteen fonts](docs/images/fonts.webp)

**Finishes** (`finish`):

![Eight finishes](docs/images/finishes.webp)

**Backgrounds** (`style` in `[background]`), or a picture of yours:

![19 backgrounds](docs/images/backgrounds.webp)

## Examples

`examples/original` has four faces drawn by the program alone, with no pictures.
`examples/widgets` has three with live data and `examples/effects` has five with effects and layers.
`examples/fallen` has ten stickers of FalleN, the Counter-Strike player, each as digital,
analog, numbers and roman: 40 watch faces. `fallen_card.toml` turns one of them into a holographic card.

![FalleN stickers](docs/images/fallen.webp)

```
python -m wristsmith preview examples/fallen/cologne2026_holo.toml
```

## Commands

| Command | What it does |
|---|---|
| `editor [folder]` | Opens the editor. Saves to `my_faces/` unless you name another folder |
| `new file.toml` | Creates a file to start from |
| `preview files` | Makes a page that opens in the browser, no internet needed |
| `image files` | Saves a picture of each face |
| `build files` | Builds the APKs into `output/` |
| `install files` | Builds, installs and activates the last one |
| `pair`, `connect` | Talk to the watch |
| `setup` | Downloads the Android tools |

They all start with `python -m wristsmith`. Add `-h` for details.

## Before you distribute

- Change `package` in `[general]` to a name of your own, such as `com.yourname`.
- Keep a copy of the `.wristsmith` folder. Your signing key lives there, created on your
  computer; without it you cannot update a face that is already installed. Never publish it.
- Only publish artwork that is yours or that you have permission to use.

## How it works

Faces use version 1 of the [Watch Face Format](https://developer.android.com/training/wearables/wff):
the APK holds only images and an XML file, no code.

```
config.py     reads the TOML and works out the variants
options.py    every option, with limits and help
engine.py     layers artwork, background, light, numerals and hands
wff.py        writes the XML
apk.py        validates, packages and signs
editor.py     local server for the editor
i18n.py       translations, kept in locales/
```

To add a hand style, write a function in `hands.py` with `@style` and put its name in
`options.HANDS`. The editor and the documentation pick it up.

To add a language, copy a file in `locales/`, translate the right-hand side and add it to
`LANGUAGES` in `i18n.py`. The tests point out any text you missed.

```
python -m unittest discover -s tests
python docs/generate.py     # rebuilds docs/options.md and the pictures
```

## Status

All 44 examples pass Google's validator. The `holo` effect and the smoothing were tried
on a Galaxy Watch 7, with an earlier version of this code. The `soft` light and the step
counter have not been checked on a real watch yet.

## License

Copyright (C) 2026 [rodolford1112](https://github.com/rodolford1112)

Wristsmith is free software under the [GNU General Public License, version 3](LICENSE).
You can use it, change it and share it. If you distribute it, changed or not, keep this
copyright notice and make your source code available under the same license.
It comes with no warranty.

The fonts in `wristsmith/fonts` use the free OFL license, with
its text next to each one. The artwork in `examples/fallen/art` belongs to Valve and other
owners, is **not** covered by the GPL and is here only as an example:
[details](examples/fallen/README.md).
