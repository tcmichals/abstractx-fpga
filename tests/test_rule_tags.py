"""Every numbered rule of the bus specification is tagged in the code that keeps it and in a test that checks it.

A rule is a line `* **INT-3** ...` in the specification. Code and tests name it with `@rule INT-3`. Host rules are kept in AbstractX.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT.parent / "AbstractX"
SPEC = ROOT / "docs/tier2_contracts/TLP_BUS_SPECIFICATION.md"
CODE = [ROOT / "rtl", ROOT / "src", HOST / "targets/allwinner_e902", HOST / "targets/allwinner_e906/src/gpio_irq.cpp"]
TESTS = [ROOT / "tests", ROOT / "sim/cocotb", HOST / "sim/test_e902_fpga_cosim.cpp"]
NO_TEST = {"TIME-1", "INT-5"}       # section 3.7 says why


def rules():
    return re.findall(r"^\* \*\*([A-Z]+-\d+)\*\* ", SPEC.read_text(), flags=re.M)


def tagged(places):
    out = {}
    for place in places:
        for f in [place] if place.is_file() else place.rglob("*"):
            if f.suffix in {".sv", ".py", ".hpp", ".cpp"} and f != Path(__file__).resolve():
                for n, line in enumerate(f.read_text().splitlines(), 1):
                    if "@rule" in line:
                        for r in re.findall(r"[A-Z]+-\d+", line.split("@rule", 1)[1]):
                            out.setdefault(r, []).append(f"{f.name}:{n}")
    return out


def test_rules_have_unique_numbers():
    assert len(rules()) == len(set(rules())) > 20


def test_no_tag_names_a_rule_that_does_not_exist():
    known = set(rules())
    assert {r: at for part in (CODE, TESTS) for r, at in tagged(part).items() if r not in known} == {}


@pytest.mark.skipif(not HOST.is_dir(), reason="the host's rules are kept in AbstractX, which is not next to this repository")
@pytest.mark.parametrize("places,exempt", [(CODE, set()), (TESTS, NO_TEST)], ids=["in the code", "in a test"])
def test_every_rule_is_tagged(places, exempt):
    assert [r for r in rules() if r not in tagged(places) and r not in exempt] == []


def test_exempt_rules_are_explained():
    table = SPEC.read_text().split("### 3.7 Verification")[1]
    for r in NO_TEST:
        assert re.search(rf"^\| {r} \| (Not verified|Inspection)", table, flags=re.M), r
