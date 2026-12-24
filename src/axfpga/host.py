# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""The host side, the same on every transport."""
import struct

from .design import load_design
from .sim import Sim
from .tlp import CPL_D, MEM_RD, MEM_WR, Tlp
from .transport import AxiTransport, SpiTransport

TRANSPORTS = {"spi": SpiTransport, "axi": AxiTransport}


# @impl [SPEC-FAB-06] docs/SPECIFICATION.md
class FpgaHost:
    def __init__(self, transport):
        self.t = transport
        # @rule LINK-8
        self.tag = 0           # 0..0xFD: 0xFE is BoardTransport's, 0xFF the E902 firmware's
        self.log = []          # ("tx" | "rx", Tlp)
        self.streams = []      # TLPs that arrived while waiting for a completion

    @classmethod
    def simulated(cls, design_name):
        design = load_design(design_name)
        host = cls(TRANSPORTS[design.transport](Sim(design)))
        host.design = design
        return host

    def write(self, name, value):
        """By name from the JSON: write("dshot.enable", 1)."""
        self.write_reg(self.design.addr(name), value)

    def read(self, name):
        return self.read_reg(self.design.addr(name))

    @property
    def sim(self):
        return self.t.s

    def send(self, tlp):
        self.log.append(("tx", tlp))
        self.t.write(tlp.pack())

    def receive(self):
        frame = self.t.read()
        if frame is None:
            return None
        tlp = Tlp.unpack(frame)
        self.log.append(("rx", tlp))
        return tlp

    def write_reg(self, addr, value):
        self.tag = (self.tag + 1) % 0xFE
        self.send(Tlp(MEM_WR, addr=addr, tag=self.tag, payload=struct.pack("<I", value)))
        self.sim.step(50)

    def read_reg(self, addr, limit=2000):
        self.tag = (self.tag + 1) % 0xFE
        tag = self.tag
        self.send(Tlp(MEM_RD, addr=addr, tag=tag))
        for _ in range(limit):
            self.sim.step(1)
            if self.t.pending():
                got = self.receive()
                if got is None:
                    continue
                if got.type == CPL_D and got.tag == tag:
                    return got.dword(0)
                self.streams.append(got)
        raise TimeoutError(f"no completion for read of {addr:#x} on {self.t.name}")

    def read_many(self, names):
        """All requests first, then the answers: one trip instead of one for each."""
        tags = {}
        for name in names:
            self.tag = (self.tag + 1) % 0xFE
            tags[self.tag] = name
            self.send(Tlp(MEM_RD, addr=self.design.addr(name), tag=self.tag))
        out = {}
        for _ in range(2000):
            if not tags:
                return [out[n] for n in names]
            if not self.t.pending():
                self.sim.step(1)
            elif (got := self.receive()) is not None:
                if got.type == CPL_D and got.tag in tags:
                    out[tags.pop(got.tag)] = got.dword(0)
                else:
                    self.streams.append(got)
        raise TimeoutError(f"no completion for {sorted(tags.values())} on {self.t.name}")

    def close(self):
        self.sim.close()
