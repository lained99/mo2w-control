# MO2W-control

A small, unofficial Linux app for the **Glorious Model O 2 Wireless** mouse: change DPI stages, polling rate,
lift-off distance, debounce, standby time and lighting without Windows. It is a bare-bones replacement for the
parts of Glorious Core that matter most.

> **Unofficial.** This project is not affiliated with, endorsed by or supported by Glorious. "Glorious" and
> "Model O 2 Wireless" are trademarks of their owners and are used here only to say which mouse the tool works with.
> No code or files from Glorious Core are included; the protocol was worked out by observing USB traffic.

![MO2W-control](mo2w-settings.png)
![MO2W-control](mo2w-lighting.png)

## Features

- 4 DPI stages (100-26000, steps of 50) and a selectable active stage
- Polling rate (125 / 250 / 500 / 1000 Hz), lift-off distance (1 / 2 mm), debounce (0-16 ms), standby time (0-15 min, 0 = never)
- Lighting: Off, Steady, Breathing, Seamless, Tail, Rave, Wave, Rainbow, Breathing Multi, with color, speed and brightness
- Tray icon with quick DPI stage switching
- Command-line interface for scripting
- Settings are saved and re-sent when the app starts

## Supported hardware

| Device | USB ID | Status |
|---|---|---|
| Model O 2 Wireless, **via the wireless dongle** | `093a:822d` | Works (tested on firmware 0265) |
| Model O 2 Wireless over the USB cable | unknown | Untested, probably a different USB ID |
| Other Glorious mice | - | Not supported |

Tested on CachyOS (Arch Linux). Other distributions should work if they provide Python 3.9+ and PySide6.

## Install

```bash
# dependencies (Arch / CachyOS)
sudo pacman -S pyside6

# let your user access the dongle without root
sudo cp 70-mo2w.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger
# then unplug and replug the dongle
```

On other distributions, install PySide6 from your package manager or with `pip install PySide6`. The command-line
part (`led.py`) needs only the Python standard library.

## Use

```bash
python3 gui.py             # open the window; closing it quits the app
python3 gui.py --hidden    # start in the tray; closing the window hides it
```

Command line:

```bash
python3 led.py light steady 123456 --brightness 20
python3 led.py light breathing ff0000 --speed 50 --brightness 100
python3 led.py light rainbow --speed 20
python3 led.py light off
python3 led.py set --dpis 400 800 1600 3200 --active 1 --polling 1000 --lod 1 --debounce 2 --standby 7
```

`set` always sends the complete profile, so options you leave out fall back to their defaults.

Autostart in the tray: create `~/.config/autostart/mo2w-control.desktop`:

```
[Desktop Entry]
Type=Application
Name=MO2W-control
Exec=python3 /path/to/MO2W-control/gui.py --hidden
```

Settings are stored in `~/.config/mo2w-control/config.json`.

## Limitations

- Dongle only; wired mode is untested.
- Exactly four DPI stages. Core allows more, but the packet layout for 5+ stages has not been captured.
- Key binding, macros and firmware update are not supported.
- Battery level is not shown.
- Wave, Tail, Rave, Rainbow and Breathing Multi were captured only at 50 % speed and brightness, so which slider controls which byte is assumed from the other effects.
- The mouse is never read back. The app sends its own saved profile, so it cannot show settings made by another program.

## Troubleshooting

- **"dongle not found":** check `lsusb | grep 093a`, replug the dongle, and make sure no virtual machine has it attached.
- **Permission denied:** the udev rule is missing or was not reloaded. Replug the dongle after installing it.
- **Nothing happens:** wake the mouse by moving it. A sleeping mouse can ignore commands.

## Protocol

The packet format is documented in [PROTOCOL.md](PROTOCOL.md). If you have another Glorious mouse and want it
supported, open an issue with your `lsusb` output and the captured packets.

## Disclaimer

This tool writes configuration directly to the mouse. It only sends packets that Glorious Core was observed to send,
but use it at your own risk.

## License

This project is licensed under the terms of the MIT license.
