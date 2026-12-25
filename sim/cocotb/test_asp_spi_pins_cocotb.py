# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Dual-SPI reads as the wires see them: who drives, and are the bits there when the host samples.
# Clock from CLK_PS (81 and 108 MHz), SCLK 10 MHz mode 0, 15 ns of pin and wire delay (the Tang Nano 20K link).
# @verifies [SPEC-TLP-TURN-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
# @verifies [SPEC-TLP-CS-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
import os
import random
import zlib

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

from test_asp_spi_frontend_cocotb import reset

HALF_PS = 50_000
DELAY_PS = 15_000
CLK_PS = int(os.environ.get("CLK_PS", 9_260))


def driven(dut):
    return int(dut.io_sdio0_oe.value), int(dut.io_sdio1_oe.value)


async def spike(dut, width_ps):
    dut.i_cs_n.value = 1
    await Timer(width_ps, unit="ps")
    dut.i_cs_n.value = 0


async def read(dut, cmd, nbytes, phase_ps, spike_ps=0):
    turn = int(dut.DUAL_TURNAROUND.value)
    dut.i_cs_n.value = 0
    await Timer(200_000 + phase_ps, unit="ps")
    for b in range(7, -1, -1):                      # command: the host drives IO0
        dut.io_sdio0.value = (cmd >> b) & 1
        await Timer(HALF_PS, unit="ps")
        assert driven(dut) == (0, 0), "FPGA drives during the command"
        dut.i_sclk.value = 1
        await Timer(HALF_PS, unit="ps")
        dut.i_sclk.value = 0
    for _ in range(20):                             # gap: the host still drives IO0
        await Timer(HALF_PS, unit="ps")
        assert driven(dut) == (0, 0), "FPGA drives IO0 before the host has released it"
    bits = 0
    for i in range(turn + nbytes * 4):
        await Timer(HALF_PS - DELAY_PS, unit="ps")
        if i >= turn:                               # what reaches the host at its rising edge
            assert driven(dut) == (1, 1), f"pair {i - turn} is not driven"
            bits = (bits << 2) | (int(dut.io_sdio1_o.value) << 1) | int(dut.io_sdio0_o.value)
        await Timer(DELAY_PS, unit="ps")
        dut.i_sclk.value = 1
        await Timer(HALF_PS, unit="ps")
        dut.i_sclk.value = 0
        if spike_ps and i >= turn:                  # as seen on the bench when IO0 and IO1 rise together
            cocotb.start_soon(spike(dut, spike_ps))
    assert driven(dut) == (0, 0), "FPGA still drives when the host's clock has stopped"
    await Timer(HALF_PS, unit="ps")
    dut.i_cs_n.value = 1
    await Timer(200_000, unit="ps")
    assert driven(dut) == (0, 0), "pins not released after CS"
    return bits.to_bytes(nbytes, "big")


@cocotb.test()
# @rule DSPI-7 TURN-1 TURN-2
async def test_reads_at_the_pins(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    await reset(dut)
    rng = random.Random(7)
    for n in range(12):
        phase = n * CLK_PS // 12                # SCLK against the FPGA clock
        dut.i_egress_count.value = 5
        status = await read(dut, 0xA0, 4, phase)
        assert (status[0], status[2], status[3]) == (0x64, 5, 0x08), status.hex()
        tx = bytes(rng.randrange(256) for _ in range(60))
        dut.i_tlp_tx_data.value = int.from_bytes(tx + bytes(4), "big")
        dut.i_tlp_tx_valid.value = 1
        await ClockCycles(dut.clk, 3)
        assert await read(dut, 0xA2, 64, phase) == tx + zlib.crc32(tx).to_bytes(4, "little")


@cocotb.test()
# @rule CS-1
async def test_cs_spikes_do_not_end_a_read(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    await reset(dut)
    tx = bytes([0x03, 0xFF, 0xD5, 0x55]) * 15
    dut.i_tlp_tx_data.value = int.from_bytes(tx + bytes(4), "big")
    dut.i_tlp_tx_valid.value = 1
    for n in range(12):
        await ClockCycles(dut.clk, 3)
        got = await read(dut, 0xA2, 64, n * CLK_PS // 12, spike_ps=5_000 + 3_000 * n)   # 5 to 38 ns
        assert got == tx + zlib.crc32(tx).to_bytes(4, "little")
