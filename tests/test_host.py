# @verifies [SPEC-FAB-06] [SPEC-FAB-09] docs/SPECIFICATION.md
import struct

import pytest

from axfpga.host import FpgaHost
from axfpga.tlp import CPL_D, MEM_RD, MEM_WR, Tlp


@pytest.fixture(params=["spi_fabric", "axi_fabric"])
def host(request):
    h = FpgaHost.simulated(request.param)
    yield h
    h.close()


def test_scratch_register_round_trip(host):
    for v in (0x12345678, 0xFFFFFFFF, 0, 0xA5A55A5A):
        host.write("sys_regs.scratch", v)
        assert host.read("sys_regs.scratch") == v, f"{host.t.name}: wrote {v:#x}"


def test_id_is_the_documented_value_on_both(host):
    assert host.read("sys_regs.id_rev") == 0xABF10164
    assert host.read("sys_regs.vendor") == 0x19981ACC


def test_completion_header_is_right_and_tagged(host):
    host.send(Tlp(MEM_RD, addr=host.design.addr("sys_regs.id_rev"), tag=0x5A))
    for _ in range(500):
        host.sim.step()
        if host.t.pending():
            got = host.receive()
            if got is not None:
                break
    assert got.type == CPL_D and got.tag == 0x5A and got.channel == 1 and got.dword(0) == 0xABF10164


def test_dshot_frame_at_the_motor_pin(host):
    sim = host.sim
    throttle = 1046
    edges, last = [], [0]

    def watch(s):
        v = s.get("o_motor_pins") & 1
        if v != last[0]:
            edges.append((s.cycle, v))
            last[0] = v
    sim.on_clock.append(watch)
    host.write("dshot.throttle0", throttle)
    host.write("dshot.enable", 1)
    sim.step(sim.clk_hz // 1000 * 3)
    sim.on_clock.clear()
    ns = [(edges[i + 1][0] - edges[i][0]) * 1e9 / sim.clk_hz for i in range(len(edges) - 1) if edges[i][1] == 1]
    assert len(ns) >= 16, f"{len(ns)} pulses"
    frame = 0
    for w in ns[:16]:
        assert 500 < w < 1400, f"pulse {w} ns"
        frame = (frame << 1) | int(w > 900)
    v12 = (throttle & 0x7FF) << 1
    assert frame == (v12 << 4) | ((v12 ^ (v12 >> 4) ^ (v12 >> 8)) & 0xF), f"{frame:#06x}"


def test_motors_stop_20_ms_after_the_last_command(host):
    """@verifies [SPEC-FAB-11] docs/SPECIFICATION.md: the default timeout, in the whole design."""
    ms = host.sim.clk_hz // 1000
    host.write("dshot.throttle0", 1046)
    host.write("dshot.enable", 1)
    host.sim.step(18 * ms)
    assert host.read("dshot.throttle0") == 1046 and not host.read("dshot.timed_out") & 1
    host.sim.step(3 * ms)
    assert host.read("dshot.throttle0") == 0 and host.read("dshot.timed_out") & 1
    host.write("dshot.throttle0", 500)
    assert host.read("dshot.throttle0") == 500 and not host.read("dshot.timed_out") & 1


def test_steady_state_1000_register_round_trips(host):
    for i in range(1000):
        v = (i * 0x9E3779B1) & 0xFFFFFFFF
        host.write("sys_regs.scratch", v)
        assert host.read("sys_regs.scratch") == v, f"round trip {i}"
    host.sim.step(300)
    assert not host.t.pending(), "a stray packet is waiting"
    assert not host.streams, "a read gave a second completion"


def test_axi_with_the_words_in_the_natural_order_is_silently_dropped():
    h = FpgaHost.simulated("axi_fabric")
    for w in struct.unpack(">16I", Tlp(MEM_RD, addr=h.design.addr("sys_regs.id_rev"), tag=1).pack()):
        h.t.reg_write(0x10, w)
    h.sim.step(300)
    assert not h.t.pending(), "if this changes, [SPEC-FAB-09] is out of date"
    h.close()


# @rule LINK-5
def test_spi_rejects_a_bad_crc():
    h = FpgaHost.simulated("spi_fabric")
    h.write("sys_regs.scratch", 0x11111111)
    frame = bytearray(Tlp(MEM_WR, addr=h.design.addr("sys_regs.scratch"), payload=struct.pack("<I", 0x22222222)).pack())
    frame[60:64] = b"\xde\xad\xbe\xef"
    h.t.write_raw(bytes(frame))
    h.sim.step(100)
    assert h.read("sys_regs.scratch") == 0x11111111, "a frame with a bad CRC changed a register"
    h.close()


# @rule LINK-8
def test_tags_leave_room_for_the_firmware():
    """0xFF belongs to the E902 firmware and 0xFE to BoardTransport: a reply to either never reaches FpgaHost.

    @verifies [SPEC-FAB-13] docs/SPECIFICATION.md
    """
    h = FpgaHost.simulated("spi_fabric")
    for _ in range(300):
        h.read("sys_regs.id_rev")
    assert {t.tag for d, t in h.log if d == "tx"} == set(range(0xFE))
    h.close()
