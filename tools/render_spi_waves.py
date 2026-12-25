#!/usr/bin/env python3
# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Waveform pictures for the dual SPI chapter. The read is recorded from the simulated RTL, not drawn by hand.

  PYTHONPATH=src python3 tools/render_spi_waves.py            # write docs/tier2_contracts/assets/dual-spi-*.svg
  PYTHONPATH=src python3 tools/render_spi_waves.py --check    # exit 1 if one is out of date
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
OUT = ROOT / "docs/tier2_contracts/assets"
BG, TEXT, SUB, GRID = "#0f1a30", "#f2f6ff", "#aebcda", "#24324f"
HOST, FPGA, NOBODY, IRQ = "#42d8f5", "#f5b942", "#64748b", "#f87171"
T_NS = 1000 / 108


class Svg:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.title, self.desc, self.e = w, h, title, desc, []
        self.text(24, 34, title, 19, TEXT, weight=600)

    def text(self, x, y, s, px=13, fill=SUB, anchor="start", weight=400):
        self.e.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{px}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')

    def line(self, x1, y1, x2, y2, c=SUB, w=1.0, dash="", arrows=""):
        a = "".join(f' marker-{k}="url(#a)"' for k in arrows.split())
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.e.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}"{d}{a}/>')

    def path(self, pts, c, w=2.0, dash=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.e.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{c}" stroke-width="{w}"{d}/>')

    def box(self, x, y, w, h, c, s="", px=12):
        self.e.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="4" fill="{c}" fill-opacity="0.16" stroke="{c}"/>')
        if s:
            self.text(x + w / 2, y + h / 2 + px * 0.36, s, px, TEXT, "middle")

    def legend(self, x, y, items):
        for c, s in items:
            self.line(x, y - 4, x + 26, y - 4, c, 3)
            self.text(x + 34, y, s)
            x += 60 + 7.2 * len(s)

    def out(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" '
                f'aria-labelledby="t d" font-family="Inter, \'Segoe UI\', Helvetica, Arial, sans-serif">\n<title id="t">{self.title}</title>\n'
                f'<desc id="d">{self.desc}</desc>\n<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="{SUB}"/></marker></defs>\n'
                f'<rect width="{self.w}" height="{self.h}" rx="12" fill="{BG}"/>\n' + "\n".join(self.e) + "\n</svg>\n")


def record():
    """One status read with one packet waiting. One entry per FPGA clock: cs, sclk, io0, io1, who drives each."""
    from axfpga.host import FpgaHost
    from test_dual_spi import Pins
    h = FpgaHost.simulated("tang_nano20k_link")
    p = Pins(h.sim, setup=10, gap=5)
    p.ask(1)
    trace, host = [], {"io0": False}
    pin = {"cs": 1, "sclk": 0, "io0": 0}
    plain_set, plain_step = h.sim.set, h.sim.step

    def set_(name, v):
        key = {"spi_cs_n": "cs", "spi_sclk": "sclk", "spi_io0": "io0"}.get(name)
        if key:
            pin[key] = v
        plain_set(name, v)

    def step(n):
        for _ in range(n):
            plain_step(1)
            g = h.sim.get
            f0, f1 = g("spi_io0_oe"), g("spi_io1_oe")
            assert not (f0 and host["io0"]), "both ends drive IO0"
            trace.append((pin["cs"], pin["sclk"], g("spi_io0_o") if f0 else pin["io0"], g("spi_io1_o"),
                          "fpga" if f0 else "host" if host["io0"] else "", "fpga" if f1 else ""))

    h.sim.set, h.sim.step = set_, step
    step(6)
    marks = {}
    host["io0"] = True
    p.begin()
    marks["cmd"] = len(trace)
    p.single(0xA0)
    marks["cmd_end"] = len(trace)
    step(5)
    host["io0"] = False
    marks["dummy"] = len(trace)
    v = []
    for i in range(20):
        if i % 4 == 0:
            marks[f"b{i // 4}"] = len(trace)
        v.append(p.clock())
    marks["end"] = len(trace)
    p.end()
    h.close()
    data = bytes(v[i] << 6 | v[i + 1] << 4 | v[i + 2] << 2 | v[i + 3] for i in range(4, 20, 4))
    assert data == bytes([0x64, 0x30, 1, 0x08])
    return trace[:marks["end"] + 16], marks, data


def read_picture():
    trace, m, data = record()
    k, x0 = 3.2, 84
    s = Svg(int(x0 + k * len(trace) + 24), 330, "A status read on the wires (0xA0)",
            "CS goes low. The host sends the command byte on IO0 in 8 clocks. For one dummy byte of 4 clocks nobody drives the wires. Then the FPGA "
            "drives IO0 and IO1 for 4 bytes, 4 clocks each: 64, 30, 01, 08. It releases both wires after the last sampling edge, then CS goes high.")
    X = lambda i: x0 + k * i
    bands = [("cmd", "cmd_end", "command 0xA0: 8 clocks, IO0 only", HOST), ("b0", "b1", "dummy", NOBODY)]
    names = ("version", "flags", "waiting", "end mark")
    bands += [(f"b{i + 1}", f"b{i + 2}" if i < 3 else "end", f"0x{data[i]:02X}", FPGA) for i in range(4)]
    for a, b, name, c in bands:
        s.box(X(m[a]), 58, X(m[b]) - X(m[a]), 26, c, name)
    for i, n in enumerate(names):
        s.text((X(m[f"b{i + 1}"]) + X(m[f"b{i + 2}"] if i < 3 else m["end"])) / 2, 100, n, 12, SUB, "middle")
    for b in ("cmd", "cmd_end", "b0", "b1", "b2", "b3", "b4", "end"):
        s.line(X(m[b]), 106, X(m[b]), 286, GRID)
    for row, (name, idx, who) in enumerate((("CS", 0, None), ("SCLK", 1, None), ("IO0", 2, 4), ("IO1", 3, 5))):
        top = 116 + 44 * row
        s.text(24, top + 20, name, 14, TEXT, weight=600)
        run, last = [], None
        for i, t in enumerate(trace):
            d = "host" if who is None else t[who]
            if d != last and run:
                s.path(run, {"host": HOST, "fpga": FPGA, "": NOBODY}[last], 2 if last else 1.4, "" if last else "4 4")
                run = []
            last = d
            y = top + (14 if d == "" else 28 - 28 * t[idx])
            run += [(X(i), y), (X(i + 1), y)]
        s.path(run, {"host": HOST, "fpga": FPGA, "": NOBODY}[last], 2 if last else 1.4, "" if last else "4 4")
    s.legend(84, 312, ((HOST, "host drives"), (FPGA, "FPGA drives"), (NOBODY, "nobody drives")))
    s.text(s.w - 24, 312, "recorded from the RTL, SCLK 10.8 MHz", 12, SUB, "end")
    return s.out()


def timing_picture():
    s = Svg(1000, 372, "What limits the speed: one bit pair of a read at 10 MHz",
            "SCLK rises and the host samples the bit pair before. The FPGA needs up to 3 clocks of 9.26 ns, 27.8 ns, to see the edge and change the data. "
            "Wire delay takes about 15 ns. About 57 ns remain before the host samples at the next rising edge, 100 ns after the first.")
    x0, k = 150, 6.6                                # px per ns, from 10 ns before the edge
    X = lambda ns: x0 + k * (ns + 10)
    change, arrive = 3 * T_NS, 3 * T_NS + 15
    rows = {"SCLK": 84, "FPGA clock": 138, "IO0/IO1 at FPGA": 192, "IO0/IO1 at host": 246}
    for n, y in rows.items():
        s.text(24, y + 20, n, 13, TEXT, weight=600)
    for ns, c in ((0, SUB), (change, FPGA), (arrive, FPGA), (100, HOST)):
        s.line(X(ns), 70, X(ns), 326, c, 1, "3 4")
    s.path([(X(-10), 112), (X(0), 112), (X(0), 84), (X(50), 84), (X(50), 112), (X(100), 112), (X(100), 84), (X(112), 84)], HOST)
    pts, y = [], 138
    n = -1
    while n * T_NS < 111:
        for frac, lvl in ((0, 138), (0.5, 166)):
            a, b = max(-10, (n + frac) * T_NS), min(112, (n + frac + 0.5) * T_NS)
            if b > a:
                pts += [(X(a), lvl), (X(b), lvl)]
        n += 1
    s.path(pts, FPGA, 1.4)
    for y, at in ((192, change), (246, arrive)):
        s.box(X(-10), y, X(at) - X(-10), 28, NOBODY, "bit pair before")
        s.box(X(at), y, X(112) - X(at), 28, FPGA, "this bit pair")
    for a, b, t in ((0, change, f"tV: up to 3 T = {change:.1f} ns"), (change, arrive, "tPD: ~15 ns")):
        s.line(X(a), 298, X(b), 298, SUB, 1.2, arrows="start end")
        s.text((X(a) + X(b)) / 2, 317, t, 12, TEXT, "middle")
    s.line(X(arrive), 298, X(100), 298, SUB, 1.2, arrows="start end")
    s.text((X(arrive) + X(100)) / 2, 317, f"tSU: about {100 - arrive:.0f} ns left for the host", 12, TEXT, "middle")
    s.text(X(0), 64, "host samples the pair before", 12, SUB, "middle")
    s.text(X(100), 64, "host samples this pair", 12, SUB, "middle")
    s.text(24, 354, "T = 9.26 ns (108 MHz). At 20 MHz the period is 50 ns, and about 7 ns are left.", 12)
    return s.out()


def drain_picture():
    s = Svg(1100, 372, "INT_REQ and draining: two packets, then one more",
            "INT_REQ rises when the first packet waits; the edge wakes the task. A second packet comes and gives no edge. The task reads the status, one packet, "
            "the status, the second packet, and a status with 0 waiting, then sleeps. INT_REQ fell with the last bits. A third packet gives a new edge.")
    frames = [(190, 86, "status: 1", HOST), (286, 150, "read packet 1", FPGA), (446, 86, "status: 1", HOST), (542, 150, "read packet 2", FPGA),
              (702, 86, "status: 0", HOST), (930, 86, "status: 1", HOST), (1026, 60, "read 3", FPGA)]
    for y, n in ((92, "Packets"), (92 + 58, "INT_REQ"), (92 + 116, "SPI frames"), (92 + 174, "Link")):
        s.text(24, y + 20, n, 13, TEXT, weight=600)
    for x, n in ((130, "1"), (340, "2"), (870, "3")):
        s.box(x, 92, 24, 28, FPGA, n, 13)
    top, low = 150, 178
    s.path([(110, low), (142, low), (142, top), (688, top), (688, low), (882, low), (882, top), (1086, top)], IRQ)
    for x, w, n, c in frames:
        s.box(x, 208, w, 28, c, n)
    s.path([(110, 294), (176, 294), (176, 266), (792, 266), (792, 294), (916, 294), (916, 266), (1086, 266)], HOST)
    s.text(480, 284, "awake", 12, SUB, "middle")
    s.text(854, 288, "asleep", 12, SUB, "middle")
    for x, a, b, t, an in ((142, 150, 334, "edge: wakes the task", "start"), (352, 122, 334, "no edge: already high", "start"),
                           (688, 180, 334, "falls with the last bits", "middle"), (882, 180, 334, "low before, so a new edge", "start")):
        s.line(x, a, x, b - 14, IRQ, 1, "3 4")
        s.text(x, b, t, 12, TEXT, an)
    s.text(24, 358, "The link stops only after a status with 0 waiting. Not to scale: a status takes 2.8 µs, a packet 26.8 µs at 10 MHz.", 12)
    return s.out()


PICTURES = {"dual-spi-read.svg": read_picture, "dual-spi-timing.svg": timing_picture, "dual-spi-drain.svg": drain_picture}


def stale():
    return [n for n, f in PICTURES.items() if not (OUT / n).exists() or (OUT / n).read_text() != f()]


if __name__ == "__main__":
    if "--check" in sys.argv:
        old = stale()
        print("out of date: " + ", ".join(old) if old else "OK")
        sys.exit(bool(old))
    for n, f in PICTURES.items():
        (OUT / n).write_text(f())
        print("wrote", OUT / n)
