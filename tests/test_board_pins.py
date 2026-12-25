# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""The pin file of the Nano 20K agrees with the resistors on the board and with the specification.

@verifies [SPEC-TN20K-04] hw/tang_nano20k/SPECIFICATION.md (top_tang_nano20k_link)
"""
import json
import re
from pathlib import Path

HW = Path(__file__).resolve().parent.parent / "hw" / "tang_nano20k"


def pins(text):
    loc = dict(re.findall(r'^IO_LOC\s+"([^"]+)"\s+(\d+);', text, re.M))
    pull = dict(re.findall(r'^IO_PORT\s+"([^"]+)".*PULL_MODE=(\w+)', text, re.M))
    return {name: (pin, pull.get(name)) for name, pin in loc.items()}


def fights(text, pull_ups):
    """Pins whose pull-down loses against a pull-up on the board: open, they read high."""
    return [f"{n}: pin {p} has {pull_ups[p]}" for n, (p, mode) in pins(text).items() if mode == "DOWN" and p in pull_ups]


CST = (HW / "tang_nano20k_link.cst").read_text()
BOARD = json.loads((HW / "board.json").read_text())


def test_no_pull_down_against_a_pull_up_on_the_board():
    assert fights(CST, BOARD["pull_ups"]) == []
    old = CST.replace('"i_pwm_pins[2]" 74;', '"i_pwm_pins[2]" 85;')      # the fault of 2026-12-25
    assert old != CST and len(fights(old, BOARD["pull_ups"])) == 1


def test_no_pin_is_used_twice():
    used = [p for p, _ in pins(CST).values()]
    assert len(used) == len(set(used))


def test_motor_lines_rest_high():
    motor = [mode for n, (_, mode) in pins(CST).items() if "motor" in n]
    assert motor == ["UP"] * 4


def test_the_specification_names_the_same_pins():
    spec = (HW / "SPECIFICATION.md").read_text()
    p = pins(CST)
    for row, name in (("RC channels 1 to 6", "i_pwm_pins"), ("Motors 1 to 4", "io_motor_pins")):
        listed = re.search(rf"^\s*\| {row} \| ([\d, ]+) \|", spec, re.M).group(1).split(", ")
        assert listed == [p[f"{name}[{i}]"][0] for i in range(len(listed))], row
