# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""The SPI link treated as badly as the bench treats it: the real RTL at its pins.

@verifies [SPEC-FAB-14] docs/SPECIFICATION.md (asp_router asp_wishbone_master)
@verifies [SPEC-TLP-LINK-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
"""
import random
import struct

import pytest

from axfpga.host import FpgaHost
from axfpga.tlp import CPL_D, MEM_RD, MEM_WR, Tlp

SCRATCH, LEDS, ID = 0x40000008, 0x4000000C, 0x40000000
OVERFLOW, CRC_ERROR, READY = 0x80, 0x40, 0x20


@pytest.fixture(params=["spi_fabric", "tang_nano20k_link"])
def h(request):
    host = FpgaHost.simulated(request.param)
    yield host
    host.close()


def answers(h):
    out = []
    h.sim.step(200)
    while (frame := h.t.read()) is not None:
        out.append(Tlp.unpack(frame))
        h.sim.step(50)
    return out


# @rule LINK-7
def test_an_address_nobody_has_does_not_kill_the_link(h):
    for addr in (0x40000C00, 0x40000400, 0x50000000):
        h.t.write(Tlp(MEM_WR, addr=addr, len_dw=9, tag=1, payload=bytes(36)).pack())
        h.sim.step(3000)
        h.t.write(Tlp(MEM_RD, addr=addr, tag=2).pack())
        h.sim.step(3000)
        got = answers(h)
        assert [(t.type, t.tag, t.flags, t.dword(0)) for t in got] == [(CPL_D, 2, 1, 0xFFFFFFFF)], hex(addr)
        assert h.read_reg(ID) == 0xABF10164


# @rule LINK-3 (order)
def test_eight_reads_before_the_first_answer_is_fetched(h):
    for i in range(8):
        h.t.write(Tlp(MEM_WR, addr=SCRATCH, tag=99, payload=struct.pack("<I", i * 0x01010101)).pack())
        h.t.write(Tlp(MEM_RD, addr=SCRATCH, tag=i).pack())
    h.sim.step(200)
    s = h.t.status()
    assert (s[1] & (OVERFLOW | READY), s[2]) == (READY, 8), s.hex()
    assert [(t.tag, t.dword(0)) for t in answers(h)] == [(i, i * 0x01010101) for i in range(8)]


# @rule LINK-1 LINK-2
def test_a_host_that_looks_at_ready_never_loses_a_packet(h):
    rng = random.Random(3)
    want, got, sent = {}, [], 0
    while sent < 300 or want:
        s = h.t.status()
        assert not s[1] & (OVERFLOW | CRC_ERROR), s.hex()
        if s[2] and (rng.random() < 0.3 or not s[1] & READY or sent >= 300):   # fetch late, on purpose
            t = Tlp.unpack(h.t.read())
            assert t.dword(0) == want.pop(t.seq)
            got.append(t.seq)
        elif s[1] & READY and sent < 300:
            h.t.write(Tlp(MEM_RD, addr=ID, tag=sent & 0xFF, seq=sent).pack())
            want[sent] = 0xABF10164
            sent += 1
    assert got == list(range(300))


# @rule LINK-6 LINK-2 (overflow)
def test_error_flags_are_reported_once(h):
    bad = bytearray(Tlp(MEM_WR, addr=LEDS, payload=struct.pack("<I", 0)).pack())
    h.t.write_raw(bytes(bad[:60]) + b"\x12\x34\x56\x78")
    h.sim.step(100)
    assert h.t.status()[1] & CRC_ERROR
    assert not h.t.status()[1] & CRC_ERROR
    assert h.read_reg(LEDS) == 0x3E      # the damaged packet did nothing
