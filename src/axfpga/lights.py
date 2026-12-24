# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board LEDs and NeoPixels through any FpgaHost."""

NEO = 0x40000600
MAX_PIXELS = 31
MAX_LEVEL = 64      # of 255: a strip on USB power, looked at from close by


# @impl [SPEC-FAB-13] docs/SPECIFICATION.md
class Lights:
    def __init__(self, host, pixels, level):
        self.h, self.n, self.level = host, pixels, level

    def leds(self, on):
        """on: bit n = board LED n lit (the pins are active low)."""
        self.h.write("sys_regs.led", ~on & 0x3F)
        got = self.h.read("sys_regs.led")
        if got != (~on & 0x3F):
            raise OSError(f"the LED register reads {got:#x}")

    def pixels(self, colors):
        """colors: (r, g, b) from 0 to 1 for each pixel; the wire order is G, R, B."""
        level = min(self.level, MAX_LEVEL)
        for i, (r, g, b) in enumerate(colors[: min(self.n, MAX_PIXELS)]):
            v = [round(x * level) for x in (g, r, b)]
            self.h.write_reg(NEO + 4 + 4 * i, v[0] << 16 | v[1] << 8 | v[2])
        self.h.write_reg(NEO, self.n | 1)     # bit 0 is also the enable: the core only takes odd counts
