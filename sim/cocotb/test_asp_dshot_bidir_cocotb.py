# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Bidirectional DShot600 against a model of an ESC on the same wire. Built with two channels.
# @verifies [SPEC-FAB-16] docs/SPECIFICATION.md

import cocotb
from cocotb.triggers import ClockCycles, First, ReadWrite, Timer
from cocotb.utils import get_sim_time

from test_asp_dshot_timeout_cocotb import wb_read
from wb_util import reset, start_clock_at_param, wb_write

CTRL, ENABLE, THROTTLE0, REPLY0 = 0x00, 0x04, 0x10, 0x30
BIDIR = 1 << 8
GOOD, BAD, NONE = 1 << 16, 1 << 17, 1 << 18
GCR = [0x19, 0x1B, 0x12, 0x13, 0x1D, 0x15, 0x16, 0x17, 0x1A, 0x09, 0x0A, 0x0B, 0x1E, 0x0D, 0x0E, 0x0F]
REPLY_BIT_NS = 1e9 / 750_000
WIRES = [1, 1]


def answer_levels(value, spoil=False):
    """The 21 line levels of an answer: 4 bits become 5, and a 1 is a change of level."""
    check = ~(value ^ (value >> 4) ^ (value >> 8)) & 0xF
    word = value << 4 | (check ^ 1 if spoil else check)
    code = 0
    for shift in (12, 8, 4, 0):
        code = code << 5 | GCR[word >> shift & 0xF]
    levels = [0]
    for i in range(19, -1, -1):
        levels.append(levels[-1] ^ (code >> i & 1))
    return levels


class Esc:
    """Reads commands on one channel's wire and answers. `answer` is None (silent) or (value, spoil).

    Works on changes of the wire, not on clocks: a millisecond has 27,000 clocks and about 60 changes."""

    def __init__(self, dut, ch, answer, clock_error=0.0):
        self.dut, self.ch, self.answer, self.err = dut, ch, answer, clock_error
        self.commands, self.bits = [], []
        self.level, self.now, self.fell = None, 1, 0      # level None: the ESC is not driving
        cocotb.start_soon(self._listen())

    def _bit(self, sig):
        return int(sig.value) >> self.ch & 1

    def _wire(self):
        """The wire: FPGA, ESC or pull-up. Both driving at once is a fault."""
        fpga = self._bit(self.dut.o_motor_oe)
        assert not (fpga and self.level is not None), "FPGA and ESC drive the wire together"
        now = self._bit(self.dut.o_motor_pins) if fpga else 1 if self.level is None else self.level
        changed, self.now = now != self.now, now
        if changed:
            WIRES[self.ch] = now
            self.dut.i_motor_pins.value = WIRES[0] | WIRES[1] << 1
        return changed and bool(fpga)

    async def _listen(self):
        while True:
            await First(self.dut.o_motor_pins.value_change, self.dut.o_motor_oe.value_change)
            await ReadWrite()
            if not self._wire():
                continue
            t = get_sim_time("ns")
            if self.now == 0:
                self.fell = t
                continue
            self.bits.append(int(t - self.fell > 937.5))
            if len(self.bits) == 16:
                self.commands.append(int("".join(map(str, self.bits)), 2))
                self.bits = []
                cocotb.start_soon(self._reply())

    async def _reply(self):
        await Timer(30, unit="us")
        if self.answer is None:
            return
        for level in [*answer_levels(*self.answer), None]:
            self.level = level
            self._wire()
            await Timer(round(REPLY_BIT_NS * (1 + self.err)), unit="ns")


async def start(dut, throttle=1046):
    hz, _ = start_clock_at_param(dut)
    WIRES[:] = [1, 1]
    dut.i_motor_pins.value = 3
    await reset(dut)
    await wb_write(dut, CTRL, BIDIR)
    await wb_write(dut, THROTTLE0, throttle)
    return hz


async def frames(dut, n):
    """n commands and their answers; the throttle does not time out in this time."""
    await Timer(1000 * n + 150, unit="us")


@cocotb.test()
async def test_command_is_inverted_and_answer_is_read(dut):
    await start(dut)
    assert int(dut.o_motor_oe.value) & 1 == 0, "a disabled channel must not be driven"
    esc = Esc(dut, 0, (0x5A3, False))
    await wb_write(dut, ENABLE, 1)
    await frames(dut, 2)
    data = 1046 << 1
    assert esc.commands[0] == data << 4 | (~(data ^ data >> 4 ^ data >> 8) & 0xF), f"{esc.commands[0]:04x}"
    got = await wb_read(dut, REPLY0)
    assert got & 0xFFF == 0x5A3 and got & GOOD and not got & (BAD | NONE), f"{got:08x}"
    assert got >> 24 == len(esc.commands), f"{got >> 24} good answers, {len(esc.commands)} commands"


@cocotb.test()
async def test_every_code_and_a_wrong_esc_clock(dut):
    await start(dut)
    esc = Esc(dut, 0, (0, False))
    await wb_write(dut, ENABLE, 1)
    for err in (-0.05, 0.05):
        for value in (0x012, 0x345, 0x678, 0x9AB, 0xCDE, 0xFFF, 0x000):
            esc.answer, esc.err = (value, False), err
            await wb_write(dut, THROTTLE0, 1046)
            await frames(dut, 2)
            got = await wb_read(dut, REPLY0)
            assert got & 0xFFF == value and got & GOOD, f"clock {err:+.0%}: {got:08x}, want {value:03x}"


@cocotb.test()
async def test_bad_and_missing_answers_keep_the_last_value(dut):
    await start(dut)
    esc = Esc(dut, 0, (0x2C7, False))
    await wb_write(dut, ENABLE, 1)
    await frames(dut, 2)
    count = await wb_read(dut, REPLY0) >> 24
    esc.answer = (0x111, True)
    await frames(dut, 2)
    got = await wb_read(dut, REPLY0)
    assert got & 0xFFF == 0x2C7 and got & BAD and not got & GOOD, f"wrong checksum: {got:08x}"
    esc.answer = None
    await frames(dut, 2)
    got = await wb_read(dut, REPLY0)
    assert got & 0xFFF == 0x2C7 and got & NONE and not got & (GOOD | BAD), f"no answer: {got:08x}"
    assert (got >> 24) - count <= 1, "bad answers were counted as good"
    esc.answer = (0x456, False)
    await frames(dut, 2)
    assert (await wb_read(dut, REPLY0)) & (GOOD | 0xFFF) == GOOD | 0x456, "good again after the errors"


@cocotb.test()
async def test_mode_is_fixed_while_a_channel_runs(dut):
    await start(dut)
    await wb_write(dut, ENABLE, 1)
    await wb_write(dut, CTRL, 0)
    assert await wb_read(dut, CTRL) & BIDIR, "the polarity changed under a running motor"
    await wb_write(dut, ENABLE, 0)
    await wb_write(dut, CTRL, 0)
    assert not await wb_read(dut, CTRL) & BIDIR
    await ClockCycles(dut.clk, 3)
    assert int(dut.o_motor_oe.value) & 1 and not int(dut.o_motor_pins.value) & 1, "normal DShot rests low, driven"


@cocotb.test()
async def test_channels_answer_at_the_same_time(dut):
    await start(dut)
    await wb_write(dut, THROTTLE0 + 4, 48)
    a, b = Esc(dut, 0, (0x321, False)), Esc(dut, 1, (0x765, False), 0.03)
    await wb_write(dut, ENABLE, 3)
    await frames(dut, 2)
    assert (await wb_read(dut, REPLY0)) & (GOOD | 0xFFF) == GOOD | 0x321
    assert (await wb_read(dut, REPLY0 + 4)) & (GOOD | 0xFFF) == GOOD | 0x765
    assert a.commands[0] >> 5 == 1046 and b.commands[0] >> 5 == 48
