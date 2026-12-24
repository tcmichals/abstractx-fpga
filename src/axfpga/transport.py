# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Transports carry 64-byte TLPs. Everything above them is the same on SPI, AXI and, later, a board."""
import struct
import zlib

CMD_STATUS, CMD_WRITE, CMD_READ = 0xA0, 0xA1, 0xA2


# @impl [SPEC-FAB-06] docs/SPECIFICATION.md
class SpiTransport:
    """Dual-SPI at the pins of asp_top, bit by bit, with the wire CRC32 ([SPEC-TLP-CRC-01])."""
    name = "spi"

    def __init__(self, sim):
        self.s = sim
        self.dummy = sim.design.params.get("DUAL_TURNAROUND", 0) // 4
        for n, v in (("spi_cs_n", 1), ("spi_sclk", 0), ("spi_io0", 0), ("spi_io1", 0), ("i_uart_rx", 1)):
            sim.set(n, v)
        sim.step(4)

    def _pulse(self):
        self.s.step(2)
        self.s.set("spi_sclk", 1)
        self.s.step(4)
        self.s.set("spi_sclk", 0)
        self.s.step(2)

    def _command(self, cmd):
        self.s.set("spi_cs_n", 0)
        self.s.step(10)
        for b in range(7, -1, -1):
            self.s.set("spi_io0", (cmd >> b) & 1)
            self.s.set("spi_io1", 0)
            self._pulse()

    def _end(self):
        self.s.step(10)
        self.s.set("spi_cs_n", 1)
        self.s.step(20)

    def write_raw(self, frame):
        self._command(CMD_WRITE)
        for byte in frame:
            for pair in range(3, -1, -1):
                v = (byte >> (pair * 2)) & 3
                self.s.set("spi_io0", v & 1)
                self.s.set("spi_io1", v >> 1)
                self._pulse()
        self._end()

    def write(self, tlp):
        body = tlp[:60]
        self.write_raw(body + zlib.crc32(body).to_bytes(4, "little"))

    def pending(self):
        return bool(self.s.get("o_int_req"))

    def _receive(self, cmd, n):
        self._command(cmd)
        rx = bytearray()
        for _ in range(self.dummy + n):
            v = 0
            for _ in range(4):
                self.s.step(2)
                self.s.set("spi_sclk", 1)
                self.s.step(4)
                self.s.set("spi_sclk", 0)
                self.s.step(1)
                v = (v << 2) | (self.s.get("spi_io1_o") << 1) | self.s.get("spi_io0_o")
                self.s.step(1)
            rx.append(v)
        self._end()
        return bytes(rx[self.dummy:])

    def status(self):
        """4 bytes: 0x64, flags (0x80 overflow, 0x40 CRC error, 0x20 ready), packets waiting, 0x08."""
        return self._receive(CMD_STATUS, 4)

    def read(self):
        frame = self._receive(CMD_READ, 64)
        if frame == bytes(64):
            return None
        if zlib.crc32(frame[:60]) != int.from_bytes(frame[60:], "little"):
            raise ValueError("bad CRC on an egress frame")
        return frame[:60] + bytes(4)


class AxiTransport:
    """AXI-Lite at the bridge of the Zynq top: 16 writes send a TLP, 16 reads receive one ([SPEC-ZYNQ-01]).
    The bridge's first word is the low end of the 512-bit vector, so DW15 goes first and DW0 last ([SPEC-FAB-09])."""
    name = "axi"
    IN, OUT_, COUNT = 0x10, 0x14, 0x18
    LIMIT = 200

    def __init__(self, sim):
        self.s = sim
        sim.set("s_axi_bready", 1)
        sim.set("s_axi_rready", 1)
        sim.set("s_axi_wstrb", 0xF)
        sim.set("i_uart_rx", 1)
        sim.step(4)

    def _wait(self, port):
        for _ in range(self.LIMIT):
            if self.s.get(port):
                return
            self.s.step()
        raise TimeoutError(f"{port} never rose")

    def reg_write(self, addr, value):
        s = self.s
        s.set("s_axi_awaddr", addr)
        s.set("s_axi_wdata", value)
        s.set("s_axi_awvalid", 1)
        s.set("s_axi_wvalid", 1)
        self._wait("s_axi_awready")
        s.step()
        s.set("s_axi_awvalid", 0)
        s.set("s_axi_wvalid", 0)
        self._wait("s_axi_bvalid")
        s.step()

    def reg_read(self, addr):
        s = self.s
        s.set("s_axi_araddr", addr)
        s.set("s_axi_arvalid", 1)
        self._wait("s_axi_arready")
        s.step()
        s.set("s_axi_arvalid", 0)
        self._wait("s_axi_rvalid")
        v = s.get("s_axi_rdata")
        s.step()
        return v

    def write(self, tlp):
        for w in reversed(struct.unpack(">16I", tlp)):
            self.reg_write(self.IN, w)

    def pending(self):
        return self.reg_read(self.COUNT) != 0

    def read(self):
        if not self.pending():
            return None
        return struct.pack(">16I", *reversed([self.reg_read(self.OUT_) for _ in range(16)]))
