#!/usr/bin/env python3
"""Backend + CLI for the Glorious Model O 2 Wireless (dongle, VID 093a PID 822d)."""
import argparse, fcntl, glob, os, struct, time
from dataclasses import dataclass, field

VID_PID = "0000093A:0000822D"
# vendor collection with report ID 3 and a 63-byte Feature item (seen in the dongle's descriptor)
CONFIG_SIG = bytes.fromhex("953f85030901b102")

# ---------- transport ----------

def _ioc(d, t, nr, size): return (d << 30) | (size << 16) | (ord(t) << 8) | nr
HIDIOCSFEATURE = _ioc(3, "H", 0x06, 64)

def find_node():
    for d in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            if VID_PID not in open(f"{d}/device/uevent").read().upper():
                continue
            if CONFIG_SIG in open(f"{d}/device/report_descriptor", "rb").read():
                return "/dev/" + os.path.basename(d)
        except OSError:
            continue
    raise RuntimeError("Model O 2 Wireless dongle not found "
                       "(plugged in? VM detached? udev rule installed?)")

def send(packets):
    fd = os.open(find_node(), os.O_RDWR)
    try:
        for p in packets:
            assert len(p) == 64 and p[0] == 0x03
            fcntl.ioctl(fd, HIDIOCSFEATURE, bytes(p))
            time.sleep(0.065)          # Core waits ~65 ms between packets
    finally:
        os.close(fd)

def pad(b): return bytes(b).ljust(64, b"\0")

# ---------- lighting ----------

RAINBOW = [(0xff, 0x00, 0x00), (0xff, 0xa5, 0x00), (0xff, 0xff, 0x00), (0x00, 0xff, 0x00),
           (0x00, 0x7f, 0xff), (0x00, 0x00, 0xff), (0x8b, 0x00, 0xff)]

# mode bytes captured from Core
SINGLE = {"seamless": 0x02, "steady": 0x04, "breathing": 0x05,
          "tail": 0x06, "rave": 0x07, "wave": 0x08}
MULTI = {"rainbow": 0x01, "breathing-multi": 0x03}
EFFECTS = ["off"] + list(SINGLE) + list(MULTI)
USES_COLOR = ("steady", "breathing")   # the others only ever had ff0000 / no color in captures

def lighting(effect, r=0xff, g=0xff, b=0xff, speed=50, brightness=50):
    """speed: 1 or a multiple of 5 (to 100). brightness: multiple of 5 (0-100)."""
    assert effect in EFFECTS
    assert all(0 <= v <= 255 for v in (r, g, b))
    assert speed == 1 or (speed % 5 == 0 and 5 <= speed <= 100)
    assert brightness % 5 == 0 and 0 <= brightness <= 100
    sp, br = max(1, speed // 5), brightness // 5
    if effect == "off":
        return [pad([3, 2, 0xfb, 0, 1, 0, 0x0a, 0x0c, 1, 0x0a, 0x0c, r, g, b]),
                pad([3, 2, 0xfb, 1, 1, 0]), pad([3, 2, 0xfb, 2, 1, 0])]
    if effect in MULTI:
        mode = MULTI[effect]
        c = [v for col in RAINBOW for v in col]
        return [pad([3, 2, 0xfb, 0, 1, mode, sp, br, 7, sp, br] + c[0:3]),
                pad([3, 2, 0xfb, 1, 1, mode] + c[3:12]),
                pad([3, 2, 0xfb, 2, 1, mode] + c[12:21])]
    mode = SINGLE[effect]
    if effect == "steady":
        sp = 0x04                       # constant in all captures
    if effect not in USES_COLOR:
        r, g, b = 0xff, 0x00, 0x00      # exactly what Core sent
    return [pad([3, 2, 0xfb, 0, 1, mode, sp, br, 2, sp, br, r, g, b]),
            pad([3, 2, 0xfb, 1, 1, mode, 0, 0, 0xff]),
            pad([3, 2, 0xfb, 2, 1, mode])]

# ---------- DPI / mouse settings ----------

BASE = [pad(bytes.fromhex(h)) for h in (
    "0304fb00010304010204000800ffa40d",
    "0304fb0101100026b4ff1400ff2626",
    "0304fb0201080218b30a",
    "0304fb0301",
)]
SLOTS = [(0, 11), (1, 5), (1, 10), (2, 5)]
POLL = {125: 1, 250: 2, 500: 3, 1000: 4}

@dataclass
class Settings:
    dpis: list = field(default_factory=lambda: [400, 800, 1000, 26000])
    active: int = 0
    polling: int = 1000
    lod: int = 1          # mm
    debounce: int = 2     # ms, even, 0-16
    standby: int = 7      # minutes, 0 = never

def profile(s: Settings):
    assert len(s.dpis) == 4 and 0 <= s.active < 4
    assert s.polling in POLL and s.lod in (1, 2)
    assert s.debounce in range(0, 17, 2) and 0 <= s.standby <= 15
    ch = [bytearray(c) for c in BASE]
    ch[0][5], ch[0][7], ch[0][8], ch[0][9] = s.active, s.lod, s.debounce, POLL[s.polling]
    for (c, i), dpi in zip(SLOTS, s.dpis):
        assert 100 <= dpi <= 26000 and dpi % 50 == 0
        ch[c][i:i+2] = struct.pack("<H", dpi // 50)
    last = pad([3, 6, 0xfb, 0xff if s.standby == 0 else s.standby])
    return [bytes(c) for c in ch] + [last]

# ---------- CLI ----------

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("light")
    c.add_argument("effect", choices=EFFECTS)
    c.add_argument("hex", nargs="?", default="ffffff")
    c.add_argument("--speed", type=int, default=50)
    c.add_argument("--brightness", type=int, default=50)
    d = sub.add_parser("set")
    d.add_argument("--dpis", type=int, nargs=4, default=[400, 800, 1000, 26000])
    d.add_argument("--active", type=int, default=0)
    d.add_argument("--polling", type=int, default=1000, choices=sorted(POLL))
    d.add_argument("--lod", type=int, default=1, choices=(1, 2))
    d.add_argument("--debounce", type=int, default=2)
    d.add_argument("--standby", type=int, default=7)
    a = ap.parse_args()
    if a.cmd == "light":
        r, g, b = bytes.fromhex(a.hex.lstrip("#"))
        send(lighting(a.effect, r, g, b, a.speed, a.brightness))
    else:
        send(profile(Settings(a.dpis, a.active, a.polling, a.lod, a.debounce, a.standby)))
