# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""designs/*.json and cores/*.json: what is in a design and where."""
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


# @impl [SPEC-FAB-08] docs/SPECIFICATION.md
@dataclass
class Design:
    name: str
    path: Path
    top: str
    transport: str
    clock: str
    reset: str
    clk_hz: int
    files: list
    blocks: dict
    params: dict = field(default_factory=dict)     # of the top module

    def addr(self, name):
        block, _, reg = name.partition(".")
        b = self.blocks[block]
        for r in b["regs"]:
            if r["name"] == reg:
                return b["base"] + r["offset"]
        raise KeyError(f"{block} has no register {reg}")


def load_design(name):
    path = ROOT / "designs" / f"{name}.json"
    d = json.loads(path.read_text())
    files, blocks = list(d["files"]), {}
    for b in d["blocks"]:
        core = json.loads((ROOT / "cores" / f"{b['core']}.json").read_text())
        blocks[b["core"]] = {**core, "base": int(b["base"], 0)}
        files += [f for f in core["files"] if f not in files]
    return Design(name, path, d["top"], d["transport"], d["clock"], d["reset"], d["clk_hz"], files, blocks, d.get("params", {}))


def designs():
    return sorted(p.stem for p in (ROOT / "designs").glob("*.json"))
