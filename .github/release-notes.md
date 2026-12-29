Make your own watch faces for Wear OS 4 or newer: Galaxy Watch, Pixel Watch and others.

### New in 1.2.1

- **New license: GPL-3.0.** You can still use, change and share the program for free. Whoever distributes it, changed or not, has to keep the copyright notice and make the source code available under the same license. Versions up to 1.2.0 came out under MIT.
- The program itself works the same as 1.2.0.

### New in 1.2.0

- **24 effects**, up to five at once. Some follow your wrist: a glare on the glass, a window on a domed crystal, polished metal, lens flare, rainbow, oil film, glitter. Others move by themselves: snow, rain, lightning, fog, embers, bubbles, aurora, radar, falling code, fireflies, an old television and more. Each one can cover everything, only the artwork or only the background, and there are ready-made combinations.
- **Picture layers.** Stack up to six pictures at different depths: when you tilt your wrist, the one in front separates from the ones behind. Layers can also spin, swing, pulse or hover, and the soft light falls on them. One click lifts the artwork off its background.
- **20 new hand styles**, 5 second hands, **10 new backgrounds** (brushed steel, Clous de Paris, Geneva stripes, Japanese waves, marble, nebula, contour map, stained glass, retro sunset, wood) and 5 kinds of minute marks.
- **Resizing is live.** Widgets, layers, the artwork and the digital time now grow and shrink along with the mouse.
- Six new examples: five in `examples/effects` and a holographic card in `examples/fallen`. Every option is in `docs/options.md`.

The new effects and layers pass Google's format validator but have not been tried on a real watch yet. The more things move, the more battery the watch uses; effects rest while the always-on screen is showing. The same goes for the widgets added in 1.1.0: they were not tried on a watch, the weather ones need Wear OS 5, and the heart rate ones may ask for permission.

### Downloads

- `Wristsmith.exe`: portable program for Windows 10 and 11, no Python needed. Put it in a folder of its own and double-click it: the editor opens in your browser, and your watch faces are saved next to it in `my_faces`.
- `Wristsmith-Source.zip`: the source code with the examples, for Windows, macOS and Linux.

### Good to know

- The editor speaks English, Brazilian Portuguese, Spanish and Russian.
- It comes with 53 watch faces to start from.
- To put a face on the watch you also need Java (JDK 17 or newer) and the Android tools. Run `Wristsmith.exe setup` once in a terminal to download them.
- The program is not signed, so Windows may show a SmartScreen warning the first time.
- Where the README says `python -m wristsmith`, the portable program uses `Wristsmith.exe`.
