# @verifies [SPEC-FAB-08] docs/SPECIFICATION.md
import re

import pytest

from axfpga.design import ROOT, Design, designs, load_design
from axfpga.host import FpgaHost


def decoded_bases(top_file):
    text = (ROOT / top_file).read_text()
    return {m.group(1): int(m.group(2), 16) << 8 for m in re.finditer(r"assign\s+(\w+)_sel\s*=\s*\(wb_adr\[31:8\]\s*==\s*24'h(\w+)\)", text)}


SEL = {"sys_regs": "sys", "imu_auto_dma": "imu", "dshot": "dshot", "pwm_decoder": "pwm_dec", "uart": "serial", "neopixel": "neopixel"}


@pytest.mark.parametrize("name", designs())
def test_json_bases_match_the_rtl_decode(name):
    d = load_design(name)
    bases = decoded_bases(d.files[0])
    assert bases, "no address decode found"
    for core, b in d.blocks.items():
        assert bases[SEL[core]] == b["base"], f"{name}: {core}"
    left_out = {"imu"} if d.params.get("IMU_ENABLE") == 0 else set()
    assert set(bases) - left_out == {SEL[c] for c in d.blocks}, f"{name}: the RTL has a block the JSON does not"


@pytest.mark.parametrize("name", designs())
def test_every_file_exists_and_each_core_has_its_module(name):
    d = load_design(name)
    for f in d.files:
        assert (ROOT / f).exists(), f
    for core, b in d.blocks.items():
        assert any(re.search(rf"module\s+{b['module']}\b", (ROOT / f).read_text()) for f in b["files"]), core


def test_unknown_register_is_an_error():
    d = load_design("spi_fabric")
    assert isinstance(d, Design)
    assert d.addr("dshot.enable") == 0x40000204
    with pytest.raises(KeyError):
        d.addr("dshot.nope")


def test_the_simulated_nano_is_the_one_on_the_board():
    """The PC tests ran the Nano design with an old clock, filter and DShot mode (found 2026-12-25)."""
    top = (ROOT / "hw/tang_nano20k/top_tang_nano20k_link.sv").read_text()
    clk = int(re.search(r"CLK_HZ = ([\d_]+);", top).group(1).replace("_", ""))
    inst = top[top.index("asp_top #("):top.index(") u_asp_top")]
    board = {k: clk if v == "CLK_HZ" else int(v.split("'b")[-1]) for k, v in re.findall(r"\.(\w+)\s*\(([^)]*)\)", inst)}
    design = load_design("tang_nano20k_link")
    assert {"DUAL_SPI_ENABLE": 1, **design.params} == board
    assert design.clk_hz == clk
    fb, od = (int(re.search(rf"\.{n}\((\d+)\)", top).group(1)) for n in ("FBDIV_SEL", "ODIV_SEL"))
    assert clk == 27_000_000 * (fb + 1) and 500 <= clk * od / 1e6 <= 1250


def test_a_block_left_out_reads_zero():
    h = FpgaHost.simulated("tang_nano20k_link")
    try:
        assert "imu_auto_dma" not in h.design.blocks
        h.write_reg(0x40000104, 0xFFFFFFFF)
        assert [h.read_reg(a) for a in (0x40000100, 0x40000104, 0x400001FC)] == [0, 0, 0]
        assert h.read("sys_regs.id_rev") == 0xABF10164
        assert (h.sim.get("imu_cs_n"), h.sim.get("imu_sclk")) == (1, 0)
    finally:
        h.close()
