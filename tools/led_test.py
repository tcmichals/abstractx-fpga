#!/usr/bin/env python3
# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board LEDs and NeoPixels of the Tang Nano 20K, through the Cubie A7Z. Writes no motor register.

  python3 tools/led_test.py --pixels 8 -- ssh root@a7z
"""
# @impl [SPEC-FAB-13] docs/SPECIFICATION.md
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from axfpga.board import connect  # noqa: E402
from axfpga.lights import MAX_LEVEL, MAX_PIXELS, Lights  # noqa: E402

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pixels", type=int, default=9, help="1 to 31")
    ap.add_argument("--level", type=int, default=8, help="brightness of one colour, 1 to 64 of 255")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--rgbw", action="store_true", help="the strip has a white LED in each pixel (SK6812 RGBW)")
    ap.add_argument("ssh", nargs="+")
    a = ap.parse_args()
    if not (1 <= a.pixels <= MAX_PIXELS and 1 <= a.level <= MAX_LEVEL):
        ap.error("pixels 1..31, level 1..64")
    h = connect(a.ssh)
    print(f"FPGA id {h.read('sys_regs.id_rev'):#010x}, motor enable {h.read('dshot.enable'):#x}", flush=True)
    x = Lights(h, a.pixels, a.level, a.rgbw)
    colors = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1), "white": (1, 1, 1)}
    for _ in range(a.rounds):
        for n in range(6):
            print(f"board LED {n}", flush=True)
            x.leds(1 << n)
            time.sleep(0.7)
        x.leds(0x3F)
        for name, c in colors.items():
            print(f"NeoPixels {name}", flush=True)
            x.pixels([c] * a.pixels)
            time.sleep(1.5)
        print("NeoPixels one by one", flush=True)
        for i in range(a.pixels):
            x.pixels([(0, 1, 0) if k == i else (0, 0, 0) for k in range(a.pixels)])
            time.sleep(0.25)
    x.pixels([(0, 0, 0)] * a.pixels)
    x.leds(1)
    print("done", flush=True)
    h.close()


if __name__ == "__main__":
    main()
