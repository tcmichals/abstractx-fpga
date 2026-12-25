# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board LEDs and NeoPixels through any FpgaHost."""

NEO = 0x40000600
RGBW = 1 << 8        # control register: 32 bits per pixel
MAX_PIXELS = 32
MAX_LEVEL = 64      # of 255: a strip on USB power, looked at from close by


# @impl [SPEC-FAB-13] [SPEC-FAB-15] docs/SPECIFICATION.md
class Lights:
    def __init__(self, host, pixels, level, rgbw=False):
        self.h, self.n, self.level, self.rgbw = host, pixels, level, rgbw

    def leds(self, on):
        """on: bit n = board LED n lit (the pins are active low)."""
        self.h.write("sys_regs.led", ~on & 0x3F)
        got = self.h.read("sys_regs.led")
        if got != (~on & 0x3F):
            raise OSError(f"the LED register reads {got:#x}")

    def pixels(self, colors):
        """colors: (r, g, b) from 0 to 1 for each pixel. RGBW: what the three share goes to the white LED."""
        level = min(self.level, MAX_LEVEL)
        for i, (r, g, b) in enumerate(colors[: min(self.n, MAX_PIXELS)]):
            w = min(r, g, b) if self.rgbw else 0
            v = [round(x * level) for x in (w, g - w, r - w, b - w)]
            self.h.write_reg(NEO + 4 + 4 * i, v[0] << 24 | v[1] << 16 | v[2] << 8 | v[3])
        self.h.write_reg(NEO, self.n | (RGBW if self.rgbw else 0))
