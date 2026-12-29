Make your own watch faces for Wear OS 4 or newer: Galaxy Watch, Pixel Watch and others.

### New in 1.1.0

- **Drag and drop.** Move the artwork, the time, the numerals and everything else right on the screen. Drag the corner to resize, use the arrow keys for fine steps, and undo with Ctrl+Z. Drop a picture on the screen to use it as the artwork.
- **Widgets.** 30 kinds: heart rate, steps, step goal, battery, notifications, weekday, date, month, year, week, moon phase, 24 hours, time zone, weather, rain, UV index and more, drawn as rings, dials with a needle, bars, pills, text or date windows.
- **Analog calendar.** One needle each for the weekday, the month and the day, plus the moon. It is a ready-made set in the editor, next to Health and Weather.
- **Spaces for apps.** Up to 8 places that show the next event, sunrise and sunset, a world clock, a shortcut or any other app on the watch.
- Three new examples in `examples/widgets`. Every option is in `docs/options.md`.

The widgets pass Google's format validator but have not been tried on a real watch yet. The weather ones need Wear OS 5, and the heart rate ones may ask for permission on the watch.

### Downloads

- `Wristsmith.exe`: portable program for Windows 10 and 11, no Python needed. Put it in a folder of its own and double-click it: the editor opens in your browser, and your watch faces are saved next to it in `my_faces`.
- `Wristsmith-Source.zip`: the source code with the examples, for Windows, macOS and Linux.

### Good to know

- The editor speaks English, Brazilian Portuguese, Spanish and Russian.
- It comes with 47 watch faces to start from.
- To put a face on the watch you also need Java (JDK 17 or newer) and the Android tools. Run `Wristsmith.exe setup` once in a terminal to download them.
- The program is not signed, so Windows may show a SmartScreen warning the first time.
- Where the README says `python -m wristsmith`, the portable program uses `Wristsmith.exe`.
