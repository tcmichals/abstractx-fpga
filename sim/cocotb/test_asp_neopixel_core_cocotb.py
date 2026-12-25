# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
#
# WS2812 pin timing at the clock the core was built for.
# Run per clock: SIM_PARAMS=-GCLK_FREQ_HZ=27000000 (and default 50 MHz).
# @verifies [SPEC-FPGA-CLK-01] hw/tang_nano20k/SPECIFICATION.md
# @verifies [SPEC-FAB-15] docs/SPECIFICATION.md

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb.utils import get_sim_time

from wb_util import reset, start_clock_at_param, wb_write

REG_CTRL, REG_LED0 = 0x00, 0x04
RGBW = 1 << 8

# WS2812 nominal timing (ns); datasheet tolerance is +-150 ns
BIT_NS, T0H_NS, T1H_NS, RESET_MIN_NS = 1250.0, 350.0, 700.0, 50_000.0
TOL_NS = 150.0


async def read_frame(dut, hz, bits):
    """The next whole frame on the pin: its bits as a number. The timing of every bit is checked."""
    pin = dut.o_neopixel_pin
    # Synchronise to the start of a frame: the first rise after a >= 50 us low
    await FallingEdge(pin)
    while True:
        low_start = get_sim_time("ns")
        await RisingEdge(pin)
        if get_sim_time("ns") - low_start >= RESET_MIN_NS:
            break
        await FallingEdge(pin)

    rise = get_sim_time("ns")
    decoded = 0
    periods = []
    for i in range(bits):
        await FallingEdge(pin)
        high = get_sim_time("ns") - rise
        one = high > (T0H_NS + T1H_NS) / 2
        assert abs(high - (T1H_NS if one else T0H_NS)) <= TOL_NS, f"{hz} Hz bit {i}: high {high:.1f} ns"
        decoded = (decoded << 1) | int(one)
        await RisingEdge(pin)
        now = get_sim_time("ns")
        periods.append(now - rise)
        rise = now
    # After the last bit the line stays low for the reset latch, then repeats
    for i, p in enumerate(periods[:-1]):
        assert abs(p - BIT_NS) <= TOL_NS, f"{hz} Hz: bit {i} period {p:.1f} ns"
    assert periods[-1] >= RESET_MIN_NS, f"{hz} Hz: no reset latch after {bits} bits: {periods[-1]:.0f} ns"
    dut._log.info(f"{hz} Hz: bit {periods[0]:.1f} ns, latch {periods[-1]/1e3:.1f} us")
    return decoded


@cocotb.test()
async def test_rgb_one_pixel_after_reset(dut):
    hz, _ = start_clock_at_param(dut)
    await reset(dut)
    await wb_write(dut, REG_LED0, 0xA5C33C)
    assert await read_frame(dut, hz, 24) == 0xA5C33C


@cocotb.test()
async def test_rgb_two_pixels_never_send_white(dut):
    hz, _ = start_clock_at_param(dut)
    await reset(dut)
    await wb_write(dut, REG_LED0, 0xFFA5C33C)
    await wb_write(dut, REG_LED0 + 4, 0xFF112233)
    await wb_write(dut, REG_CTRL, 2)
    await read_frame(dut, hz, 48)          # the change may fall into a frame
    assert await read_frame(dut, hz, 48) == 0xA5C33C_112233


@cocotb.test()
async def test_rgbw_two_pixels_send_white_last(dut):
    hz, _ = start_clock_at_param(dut)
    await reset(dut)
    await wb_write(dut, REG_LED0, 0x81A5C33C)
    await wb_write(dut, REG_LED0 + 4, 0x7E112233)
    await wb_write(dut, REG_CTRL, RGBW | 2)
    await read_frame(dut, hz, 64)
    assert await read_frame(dut, hz, 64) == 0xA5C33C81_1122337E
