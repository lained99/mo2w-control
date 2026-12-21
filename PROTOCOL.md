# Model O 2 Wireless protocol notes

Notes on the configuration protocol of the Model O 2 Wireless **dongle** (`093a:822d`), worked out by capturing the
USB traffic of the vendor's Windows app with `usbmon` and comparing packets after changing one setting at a time.
Everything below was observed on firmware 0265. Anything marked *unverified* is a guess from limited captures.

## Transport

- The dongle exposes several HID interfaces. One has a vendor-defined collection with **report ID 3** and a
  63-byte **Feature** report. That is the configuration interface.
- Each packet is **64 bytes**: the report ID (`03`) followed by 63 data bytes, zero padded.
- Packets are sent as a HID `SET_REPORT` control transfer:
  `bmRequestType 0x21, bRequest 9, wValue 0x0303, wIndex <interface>, wLength 64`.
- On Linux that is `ioctl(fd, HIDIOCSFEATURE(64), packet)` on the matching `/dev/hidrawN`.
- The interface (and hidraw) numbering is not stable between plugs, so find the node by its report descriptor, which
  contains `95 3f 85 03 09 01 b1 02` (report count 63, report ID 3, feature item).
- The vendor app waits about 65 ms between packets. The mouse never answered with an input packet, and the app never
  reads the profile back: it keeps the settings on the PC and pushes them.
- No checksum or CRC was found. Changing a setting changes only the bytes documented below.

## Packet framing

```
idx 0   report ID, always 03
idx 1   command category: 02 lighting, 04 profile, 06 standby, 08 heartbeat
idx 2   constant fb
idx 3   chunk index (02 and 04 categories) or the value (06 and 08)
idx 4   01 in the chunked categories
idx 5+  data
```

A save is a sequence of packets. Send them in order:

| Save | Packets |
|---|---|
| Lighting | 3 chunks (category `02`, chunk index 0-2) |
| DPI / mouse settings | 4 chunks (category `04`, chunk index 0-3), then one standby packet (category `06`) |

### Heartbeat

`03 08 fb 14 00 ...` is sent by the vendor app about every 15 seconds while it is open. It was not needed for any setting to
take effect, and nothing was ever sent back. Its purpose is unknown.

## Profile (category 04)

Example: stages 400 / 800 / 1000 / 26000 DPI, stage 4 active, 1000 Hz polling, 1 mm lift-off, debounce 2 ms, standby 7 min:

```
03 04 fb 00 01 03 04 01 02 04 00 08 00 ff a4 0d  00 ...
03 04 fb 01 01 10 00 26 b4 ff 14 00 ff 26 26     00 ...
03 04 fb 02 01 08 02 18 b3 0a                    00 ...
03 04 fb 03 01                                   00 ...
03 06 fb 07                                      00 ...
```

### Chunk 0 header

| idx | Meaning | Values |
|---|---|---|
| 5 | active DPI stage | 0-3 |
| 6 | number of stages | `04` |
| 7 | lift-off distance | `01` = 1 mm, `02` = 2 mm |
| 8 | debounce, milliseconds | `00`-`10` (0-16, Core uses steps of 2) |
| 9 | polling rate | `01` 125, `02` 250, `03` 500, `04` 1000 Hz |
| 10 | unknown | always `00` |

### Stage records

Each stage is 5 bytes: **DPI / 50** as a little-endian 16-bit number, then an RGB color (the LED color that indicates
the stage). The vendor app does not let the user change the colors, so the captured ones are sent back unchanged.

| Stage | Location | Captured color |
|---|---|---|
| 0 | chunk 0, idx 11-15 | `ff a4 0d` |
| 1 | chunk 1, idx 5-9 | `26 b4 ff` |
| 2 | chunk 1, idx 10-14 | `ff 26 26` |
| 3 | chunk 2, idx 5-9 | `18 b3 0a` |

DPI examples: 400 = `08 00`, 800 = `10 00`, 1000 = `14 00`, 12000 = `f0 00`, 26000 = `08 02`. Chunk 3 holds only the
header bytes. A fifth stage is possible in the vendor app, but its layout was not captured.

### Standby (category 06)

`03 06 fb <minutes>`: `01`-`0f` for 1-15 minutes, `ff` for "never".

## Lighting (category 02)

### Chunk 0

```
idx:  5     6      7           8      9      10          11 12 13
      mode  speed  brightness  count  speed  brightness  R  G  B
```

- speed and brightness are **percent / 5** (0-100 % becomes `00`-`14`), stored twice. Speed 1 % is sent as `01`.
- `count` is `02` for single-color effects and `07` for the two multi-color effects.
- Chunk 1 and 2 begin with `03 02 fb 01 01 <mode>` and `03 02 fb 02 01 <mode>`.

### Modes

| Mode | Effect | Notes |
|---|---|---|
| `00` | Off | color and `0a 0c 01 0a 0c` bytes are left over from the previous state |
| `01` | Rainbow | multi-color, 7 fixed colors |
| `02` | Seamless | no color |
| `03` | Breathing Multi | multi-color, 7 fixed colors |
| `04` | Steady | speed byte is a constant `04` in all captures |
| `05` | Breathing | single color |
| `06` | Tail | captured with color `ff 00 00` |
| `07` | Rave | captured with color `ff 00 00` |
| `08` | Wave | captured with color `ff 00 00` |

### Single-color effects

```
chunk 0: 03 02 fb 00 01 <mode> <speed> <bri> 02 <speed> <bri> R G B
chunk 1: 03 02 fb 01 01 <mode> 00 00 ff
chunk 2: 03 02 fb 02 01 <mode>
```

### Multi-color effects

Seven RGB colors, 3 bytes each: red in chunk 0 (idx 11-13), then orange, yellow and green in chunk 1 (idx 6-14), then
azure, blue and violet in chunk 2 (idx 6-14).

```
ff0000  ffa500  ffff00  00ff00  007fff  0000ff  8b00ff
```

## Unknown or unverified

- Chunk 0 idx 10 of the profile (always `00` so far).
- Which of the two speed/brightness bytes goes where for Rainbow, Breathing Multi, Wave, Tail and Rave. They were captured
  only at 50 % / 50 %. Breathing and Steady were captured at several different values, so those are verified.
- Whether Tail, Rave and Wave use their color bytes.
- Lighting modes above `08`, if any.
- Layouts for more than four DPI stages.
- Wired (USB cable) mode, which probably uses a different USB ID.
- Key binding and macros, which the vendor app has but were not captured.
- The meaning of the heartbeat, and a battery report. The configuration interface also declares input reports with IDs
  1, 4, 5 and 6 (the last one 7 bytes long); their contents were not examined.

## How to capture more

1. Run the vendor app in a Windows virtual machine with the dongle passed through (USB host device).
2. On the host: `sudo modprobe usbmon`, open Wireshark on the matching `usbmonN` interface and filter with
   `usb.device_address == N && usb.data_len == 64`.
3. Change exactly one setting, save, and copy every outgoing packet in order. Compare with a baseline save.
4. Do not replay unknown packets on a real mouse, and never send anything that looks like a firmware or flash command.
