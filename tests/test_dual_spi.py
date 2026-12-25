"""The dual SPI link at its pins, on the RTL with the Nano 20K's settings. One step is one FPGA clock (T).

@verifies [SPEC-TLP-DSPI-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
@verifies [SPEC-TLP-TIME-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
@verifies [SPEC-TLP-INT-01] docs/tier2_contracts/TLP_BUS_SPECIFICATION.md
"""
import zlib

import pytest

from axfpga.host import FpgaHost
from axfpga.tlp import MEM_RD, MEM_WR, Tlp

SLOW = dict(lo=5, hi=5, setup=22, gap=4, hold=6, high=30, delay=2)


def request(tag, addr=0x40000000):
    b = Tlp(MEM_RD, addr=addr, tag=tag).pack()[:60]
    return b + zlib.crc32(b).to_bytes(4, "little")


def intact(r):
    return len(r) == 64 and zlib.crc32(r[:60]).to_bytes(4, "little") == r[60:]


class Pins:
    def __init__(self, sim, **times):
        self.s = sim
        self.t = SLOW | times

    def step(self, n):
        if n:
            self.s.step(n)

    def irq(self):
        return self.s.get("o_int_req")

    def driven(self):
        return self.s.get("spi_io0_oe") or self.s.get("spi_io1_oe")

    def clock(self, io0=0, io1=0):
        """One SCLK period; returns what the host samples, `delay` clocks after it left the FPGA."""
        t = self.t
        self.s.set("spi_io0", io0)
        self.s.set("spi_io1", io1)
        self.step(t["lo"] - t["delay"])
        v = self.s.get("spi_io1_o") << 1 | self.s.get("spi_io0_o")
        self.step(t["delay"])
        self.s.set("spi_sclk", 1)
        self.step(t["hi"])
        self.s.set("spi_sclk", 0)
        return v

    def begin(self):
        self.s.set("spi_cs_n", 0)
        self.step(self.t["setup"])

    def end(self):
        self.step(self.t["hold"])
        self.s.set("spi_cs_n", 1)
        self.step(self.t["high"])

    def single(self, byte):
        for k in range(7, -1, -1):
            self.clock(byte >> k & 1)

    def write(self, data):
        self.begin()
        self.single(0xA1)
        self.step(self.t["gap"])
        for x in data:
            for k in (6, 4, 2, 0):
                self.clock(x >> k & 1, x >> k + 1 & 1)
        self.end()

    def read(self, cmd, n):
        self.begin()
        self.single(cmd)
        self.step(self.t["gap"])
        v = [self.clock() for _ in range(4 + 4 * n)][4:]
        self.end()
        return bytes(v[i] << 6 | v[i + 1] << 4 | v[i + 2] << 2 | v[i + 3] for i in range(0, len(v), 4))

    def ask(self, tag):
        self.write(request(tag))
        self.step(60)


@pytest.fixture
def host():
    h = FpgaHost.simulated("tang_nano20k_link")
    yield h
    h.close()


@pytest.fixture
def pins(host):
    return Pins(host.sim)


LIMITS = {
    "period 4 T, no delay": dict(lo=2, hi=2, delay=0),
    "period 5 T, 2 T of delay": dict(lo=3, hi=2, delay=2),
    "SCLK low 2 T": dict(lo=2, hi=5, delay=2),
    "SCLK high 2 T": dict(hi=2),
    "CS low 5 T before the first edge": dict(setup=0, lo=5),
    "CS high 1 T after the last edge": dict(hold=1),
    "CS high for CS_FILTER + 2 T": dict(high=8),
    "long pause after the command": dict(gap=5000),
    "all at once": dict(lo=5, hi=2, setup=0, gap=0, hold=1, high=8, delay=4),
}


# @rule TIME-2
@pytest.mark.parametrize("name", LIMITS)
def test_each_time_at_its_limit(host, name):
    p = Pins(host.sim, **LIMITS[name])
    for tag in range(3):
        p.ask(tag)
        assert p.read(0xA0, 4)[::2] == b"\x64\x01"
        r = p.read(0xA2, 64)
        assert intact(r) and r[2] == tag


# @rule TIME-2
def test_too_fast_fails(host):
    """The limit is real: 1 T less and the read is wrong."""
    p = Pins(host.sim, lo=2, hi=2, delay=2)
    Pins(host.sim).ask(1)
    assert not intact(p.read(0xA2, 64))


# @rule TURN-4
def test_read_data_stays_2t_after_the_edge_that_samples_it(pins):
    """The host's hold time: whatever it sees at the rising edge is still there 2 T later."""
    pins.ask(0x55)
    pins.begin()
    pins.single(0xA2)
    s = pins.s
    seen = []
    for _ in range(4 * 65):
        pins.step(5)
        at_edge = s.get("spi_io1_o"), s.get("spi_io0_o"), pins.driven()
        s.set("spi_sclk", 1)
        pins.step(2)
        assert (s.get("spi_io1_o"), s.get("spi_io0_o"), pins.driven()) == at_edge
        pins.step(3)
        s.set("spi_sclk", 0)
        seen.append(at_edge)
    pins.end()
    assert not any(d for *_, d in seen[:4]) and all(d for *_, d in seen[4:])
    v = [a << 1 | b for a, b, _ in seen[4:]]
    assert intact(bytes(v[i] << 6 | v[i + 1] << 4 | v[i + 2] << 2 | v[i + 3] for i in range(0, 256, 4)))


# @rule INT-1 DSPI-1 DSPI-2 DSPI-3
def test_status_and_int_req_follow_the_queue(pins):
    assert pins.read(0xA0, 4) == bytes([0x64, 0x20, 0, 0x08]) and not pins.irq()
    for n in range(1, 4):
        pins.ask(n)
        assert pins.read(0xA0, 4) == bytes([0x64, 0x30, n, 0x08]) and pins.irq()
    for n in range(1, 4):
        assert pins.irq()
        assert pins.read(0xA2, 64)[2] == n
    assert not pins.irq()
    assert pins.read(0xA0, 4) == bytes([0x64, 0x20, 0, 0x08])


def test_int_req_rises_11_clocks_after_a_register_read_request(pins):
    pins.begin()
    pins.single(0xA1)
    bits = [(x >> k & 1, x >> k + 1 & 1) for x in request(1) for k in (6, 4, 2, 0)]
    for b in bits[:-1]:
        pins.clock(*b)
    pins.s.set("spi_io0", bits[-1][0])
    pins.s.set("spi_io1", bits[-1][1])
    pins.step(5)
    pins.s.set("spi_sclk", 1)
    n = 0
    while not pins.irq():
        pins.step(1)
        n += 1
        assert n <= 11


# @rule DSPI-5
def test_nothing_waiting_reads_as_zeros(pins):
    r = pins.read(0xA2, 64)
    assert not any(r) and not intact(r)


# @rule DSPI-6 LINK-4
@pytest.mark.parametrize("n", [1, 30, 63])
def test_a_read_cut_short_is_sent_again(pins, n):
    pins.ask(9)
    pins.read(0xA2, n)
    assert pins.irq()
    r = pins.read(0xA2, 64)
    assert intact(r) and r[2] == 9


# @rule DSPI-6
def test_a_short_write_does_nothing(pins):
    pins.write(request(1)[:63])
    pins.step(60)
    assert pins.read(0xA0, 4) == bytes([0x64, 0x20, 0, 0x08])
    pins.ask(2)
    assert pins.read(0xA2, 64)[2] == 2


# @rule DSPI-4
@pytest.mark.parametrize("cmd", [0x00, 0x55, 0xFF, 0xA3])
def test_bytes_after_an_unknown_command_are_not_commands(pins, cmd):
    pins.ask(5)
    for offset in range(8):                     # 0xA2 at every bit position after it
        pins.begin()
        pins.single(cmd)
        for b in (0xA2 << 24 >> offset).to_bytes(4, "big") + bytes(4):
            pins.single(b)
            assert not pins.driven(), f"the FPGA answers a command inside the data of {cmd:#x}"
        pins.end()
    assert pins.read(0xA2, 64)[2] == 5


# @rule LINK-3
def test_sixteen_packets_wait_and_keep_their_order(pins):
    """Without fetching: 16 answers wait, more requests wait behind them, then the FPGA says not ready."""
    sent = 0
    while pins.read(0xA0, 4)[1] & 0x20:
        pins.ask(sent)
        sent += 1
        assert sent < 60
    assert pins.read(0xA0, 4)[2] == 16 and sent >= 32
    for tag in range(sent):
        r = pins.read(0xA2, 64)
        assert intact(r) and r[2] == tag
        pins.step(60)
    assert pins.read(0xA0, 4) == bytes([0x64, 0x20, 0, 0x08])


# @rule LINK-7
def test_a_write_to_an_address_nobody_has_does_nothing(host):
    host.write("sys_regs.scratch", 0x12345678)
    host.send(Tlp(MEM_WR, addr=0x40000C08, tag=3, payload=(0xDEADBEEF).to_bytes(4, "little")))
    assert host.read("sys_regs.scratch") == 0x12345678
    assert Pins(host.sim).read(0xA0, 4) == bytes([0x64, 0x20, 0, 0x08])


def test_the_pictures_in_the_spec_match_the_rtl():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import render_spi_waves
    assert render_spi_waves.stale() == []
