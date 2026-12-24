# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
#
# RC PWM decoder: every channel readable, and a dead signal never looks like a live one.
# Built with NUM_CHANNELS=6 and a 2 MHz clock, so tens of milliseconds simulate quickly.
# @verifies [SPEC-FAB-12] docs/SPECIFICATION.md

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge

from wb_util import start_clock_at_param

SHORT, HIGH, LOST = 0x4000, 0x8000, 0xC000


async def start(dut):
    hz, _ = start_clock_at_param(dut)
    dut.i_pwm_pins.value = 0
    for s in (dut.wb_cyc_i, dut.wb_stb_i, dut.wb_we_i, dut.wb_adr_i, dut.wb_dat_i):
        s.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    return hz // 1_000_000


async def read(dut, offset):
    dut.wb_adr_i.value = 0x40000300 + offset
    dut.wb_cyc_i.value = 1
    dut.wb_stb_i.value = 1
    for _ in range(10):
        await RisingEdge(dut.clk)
        if int(dut.wb_ack_o.value) == 1:
            break
    else:
        raise TimeoutError(f"no ack for read of 0x{offset:02X}")
    value = int(dut.wb_dat_o.value)
    dut.wb_cyc_i.value = 0
    dut.wb_stb_i.value = 0
    await RisingEdge(dut.clk)
    return value


async def channel(dut, ch):
    v = await read(dut, 4 * ch)
    return v >> 16, v & 0xFFFF


async def pulse_all(dut, us, widths):
    """One frame: all channels rise together, channel n falls after widths[n]."""
    pins, at = (1 << len(widths)) - 1, 0
    dut.i_pwm_pins.value = pins
    for width, i in sorted((w, i) for i, w in enumerate(widths)):
        if width > at:
            await ClockCycles(dut.clk, (width - at) * us)
            at = width
        pins &= ~(1 << i)
        dut.i_pwm_pins.value = pins
    await ClockCycles(dut.clk, 6)


async def expect_valid(dut, ch, width):
    flags, got = await channel(dut, ch)
    assert flags == 0 and abs(got - width) <= 1, f"channel {ch}: flags 0x{flags:04X}, {got} us, want {width}"


@cocotb.test()
async def test_all_channels_are_readable(dut):
    us = await start(dut)
    n = int(dut.NUM_CHANNELS.value)
    assert ((await read(dut, 0)) >> 8) & 0xFF == n
    widths = [1000 + 137 * i for i in range(n)]
    await pulse_all(dut, us, widths)
    for i, w in enumerate(widths):
        await expect_valid(dut, i + 1, w)
    assert await read(dut, 4 * (n + 1)) == 0, "past the last channel"


@cocotb.test()
async def test_no_signal_since_reset_is_lost(dut):
    await start(dut)
    for ch in range(1, int(dut.NUM_CHANNELS.value) + 1):
        assert await channel(dut, ch) == (LOST, 0)


@cocotb.test()
async def test_22_ms_frames_are_not_lost(dut):
    us = await start(dut)
    n = int(dut.NUM_CHANNELS.value)
    for _ in range(3):
        await pulse_all(dut, us, [1000] * n)
        await ClockCycles(dut.clk, 20_900 * us)
        await expect_valid(dut, 1, 1000)


@cocotb.test()
async def test_line_that_stays_low_is_lost_and_comes_back(dut):
    us = await start(dut)
    n = int(dut.NUM_CHANNELS.value)
    await pulse_all(dut, us, [1500] * n)
    await expect_valid(dut, 1, 1500)
    await ClockCycles(dut.clk, 52_000 * us)
    assert await channel(dut, 1) == (LOST, 0)
    await pulse_all(dut, us, [1200] * n)
    await expect_valid(dut, 1, 1200)


@cocotb.test()
async def test_line_that_stays_high_is_an_error(dut):
    us = await start(dut)
    n = int(dut.NUM_CHANNELS.value)
    await pulse_all(dut, us, [1500] * n)
    await ClockCycles(dut.clk, 5_000 * us)
    dut.i_pwm_pins.value = 1
    await ClockCycles(dut.clk, 2_700 * us)
    assert (await channel(dut, 1))[0] == HIGH, "the old value must not stay valid"
    # falls 65,536 + 1,500 us after it rose: the 16-bit time has wrapped and must not read as 1500
    await ClockCycles(dut.clk, (65_536 + 1_500 - 2_700) * us)
    dut.i_pwm_pins.value = 0
    await ClockCycles(dut.clk, 6)
    assert (await channel(dut, 1))[0] == HIGH
    await ClockCycles(dut.clk, 5_000 * us)
    await pulse_all(dut, us, [1300] * n)
    await expect_valid(dut, 1, 1300)


@cocotb.test()
async def test_short_and_long_pulses_are_errors(dut):
    us = await start(dut)
    n = int(dut.NUM_CHANNELS.value)
    await pulse_all(dut, us, [600] + [1500] * (n - 1))
    assert (await channel(dut, 1))[0] == SHORT
    await expect_valid(dut, 2, 1500)
    await ClockCycles(dut.clk, 5_000 * us)
    await pulse_all(dut, us, [2800] + [1500] * (n - 1))
    assert (await channel(dut, 1))[0] == HIGH
    await expect_valid(dut, 2, 1500)
