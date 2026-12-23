# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Motors stop when commands stop. Built with two channels and a short TIMEOUT_MS.
# @verifies [SPEC-FAB-11] docs/SPECIFICATION.md

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge

from wb_util import reset, start_clock_at_param, wb_write

ENABLE, TIMED_OUT, THROTTLE0, THROTTLE1 = 0x04, 0x08, 0x10, 0x14


async def wb_read(dut, addr):
    dut.wb_addr.value = addr
    dut.wb_we.value = 0
    dut.wb_cyc.value = 1
    dut.wb_stb.value = 1
    for _ in range(20):
        await RisingEdge(dut.clk)
        if int(dut.wb_ack.value) == 1:
            break
    else:
        raise TimeoutError(f"no ack for read of 0x{addr:02X}")
    value = int(dut.wb_data_o.value)
    dut.wb_cyc.value = 0
    dut.wb_stb.value = 0
    await RisingEdge(dut.clk)
    return value


class Frames:
    """Decodes every frame on one pin: list of (clock cycle it started, throttle)."""

    def __init__(self, dut, ch, hz):
        self.got, self.cycle = [], 0
        cocotb.start_soon(self._run(dut, ch, hz))

    async def _run(self, dut, ch, hz):
        one = hz * 0.9375e-6                    # between the 0.625 us and 1.25 us pulses
        last, rise, start, bits = 0, 0, 0, []
        while True:
            await RisingEdge(dut.clk)
            self.cycle += 1
            v = (int(dut.o_motor_pins.value) >> ch) & 1
            if v and not last:
                rise = self.cycle
                if not bits:
                    start = rise
            elif last and not v:
                bits.append(int(self.cycle - rise > one))
                if len(bits) == 16:
                    word = int("".join(map(str, bits)), 2)
                    d = word >> 4
                    assert (d ^ (d >> 4) ^ (d >> 8)) & 0xF == word & 0xF, f"bad CRC {word:04x}"
                    self.got.append((start, d >> 1))
                    bits = []
            last = v


async def setup(dut):
    hz, _ = start_clock_at_param(dut)
    await reset(dut)
    return hz // 1000, int(dut.TIMEOUT_MS.value), Frames(dut, 0, hz), Frames(dut, 1, hz)


@cocotb.test()
async def test_a_silent_channel_stops_and_the_other_runs_on(dut):
    ms, timeout, f0, f1 = await setup(dut)
    assert await wb_read(dut, TIMED_OUT) == 0b11, "no command yet"
    await wb_write(dut, THROTTLE1, 700)
    await wb_write(dut, THROTTLE0, 1046)
    last_write = f0.cycle
    await wb_write(dut, ENABLE, 0b11)
    assert await wb_read(dut, TIMED_OUT) == 0
    for _ in range(3 * timeout):                # channel 1 commanded every ms; channel 0 only read
        await ClockCycles(dut.clk, ms)
        await wb_write(dut, THROTTLE1, 700)
        await wb_read(dut, THROTTLE0)
    running = [c for c, t in f0.got if t == 1046]
    assert len(running) >= timeout - 1, "stopped too early"
    assert running[-1] - last_write <= timeout * ms + 10, "ran past the timeout"
    after = [t for c, t in f0.got if c > running[-1]]
    assert len(after) >= timeout and set(after) == {0}, after   # the ESC still gets frames
    assert {t for _, t in f1.got} == {700}
    assert await wb_read(dut, TIMED_OUT) == 0b01
    assert await wb_read(dut, THROTTLE0) == 0


@cocotb.test()
async def test_a_new_command_starts_only_its_channel_again(dut):
    ms, timeout, f0, f1 = await setup(dut)
    await wb_write(dut, THROTTLE0, 900)
    await wb_write(dut, THROTTLE1, 900)
    await wb_write(dut, ENABLE, 0b11)
    await ClockCycles(dut.clk, (timeout + 2) * ms)
    assert await wb_read(dut, TIMED_OUT) == 0b11
    await wb_write(dut, TIMED_OUT, 0)           # read only: a write does not clear it
    assert await wb_read(dut, TIMED_OUT) == 0b11
    n0, n1 = len(f0.got), len(f1.got)
    await wb_write(dut, THROTTLE0, 300)
    assert await wb_read(dut, TIMED_OUT) == 0b10
    await ClockCycles(dut.clk, 2 * ms)
    assert f0.got[n0:] and f0.got[-1][1] == 300
    assert {t for _, t in f1.got[n1:]} == {0}, "a stopped channel came back by itself"
