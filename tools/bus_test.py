#!/usr/bin/env python3
# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Is the clock of a loaded FPGA design too fast? Run it on the board after every new bitstream.

A read right after an access to another address is the hardest case for the register bus: the address has one
clock to select the answer. Too fast a clock shows as extra or missing bits, always the same ones. No simulation
shows this, and nextpnr's "Max frequency" did not either (engineering_log.md, 2026-12-25).

  PYTHONPATH=src python3 tools/bus_test.py ssh root@a7z

@verifies [SPEC-TN20K-05] hw/tang_nano20k/SPECIFICATION.md (top_tang_nano20k_link)
"""
import random
import sys

from axfpga.board import connect
from axfpga.lights import NEO

SCRATCH, LED, IDENT = 0x40000008, 0x4000000C, 0x40000000


def main():
    h = connect(sys.argv[1:])
    rng, bad, total, shared = random.Random(1), 0, 0, 0
    led = h.read_reg(LED)
    # Harmless accesses only: never a motor register.
    others = [("nothing", None)] + [(f"pixel {i}", NEO + 4 + 4 * i) for i in (0, 1, 2, 3, 7, 15, 31)] + [("board LEDs", LED), ("read of the ID", IDENT)]
    for name, addr in others:
        for v in [0, 0xFFFFFFFF, 0x55555555, 0xAAAAAAAA] + [rng.getrandbits(32) for _ in range(12)]:
            for attempt in range(3):
                h.write_reg(SCRATCH, v)
                if addr == IDENT:
                    h.read_reg(addr)
                elif addr is not None:
                    h.write_reg(addr, led if addr == LED else 0)
                first, second = h.read_reg(SCRATCH), h.read_reg(SCRATCH)
                # The E902's own test writes this register too. Then it really holds another value: a third read agrees.
                if second != v and h.read_reg(SCRATCH) == second:
                    shared += 1
                    continue
                break
            total += 1
            if (first, second) != (v, v):
                bad += 1
                print(f"wrong after {name}: wrote {v:08x}, read {first:08x} then {second:08x}")
    h.close()
    print(f"{total} register checks, {bad} wrong ({shared} repeated: the E902 used the register too)")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
