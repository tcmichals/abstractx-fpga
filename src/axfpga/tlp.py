# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 64-byte TLP ([SPEC-TLP-01], include/asp_tlp64.h): header 20 bytes, payload 40, footer 4. Little-endian ([SPEC-TLP-ORDER-01])."""
import struct
from dataclasses import dataclass

MEM_RD, MEM_WR, CPL_D, CPL, DMA_STREAM, DMA_CFG = 0x01, 0x02, 0x03, 0x04, 0x10, 0x11
CH_CONTROL, CH_TELEMETRY, CH_ESC_SERIAL = 0x01, 0x02, 0x05
SIZE = 64


# @impl [SPEC-FAB-06] docs/SPECIFICATION.md
@dataclass
class Tlp:
    type: int
    channel: int = CH_CONTROL
    addr: int = 0
    len_dw: int = 1
    tag: int = 0
    flags: int = 0
    seq: int = 0
    ts: int = 0
    payload: bytes = b""

    def pack(self) -> bytes:
        return struct.pack("<BBBBIHHQ40s4x", self.type, self.flags, self.tag, self.channel, self.addr, self.len_dw,
                           self.seq, self.ts, self.payload[:40].ljust(40, b"\0"))

    @classmethod
    def unpack(cls, data: bytes) -> "Tlp":
        t, f, tag, ch, addr, ln, seq, ts, payload = struct.unpack("<BBBBIHHQ40s4x", data)
        return cls(t, ch, addr, ln, tag, f, seq, ts, payload)

    def dword(self, i=0) -> int:
        return struct.unpack_from("<I", self.payload, 4 * i)[0]
