# @verifies [SPEC-FAB-08] docs/SPECIFICATION.md
import re

import pytest

from axfpga.design import ROOT, Design, designs, load_design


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
    assert set(bases) == {SEL[c] for c in d.blocks}, f"{name}: the RTL has a block the JSON does not"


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
