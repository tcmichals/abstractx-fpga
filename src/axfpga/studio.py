# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""AbstractX FPGA Studio: lights, RC inputs and registers of a live FPGA. Never writes a motor register.

  abstractx-fpga-studio -- ssh root@a7z     the board behind a Cubie A7Z
  abstractx-fpga-studio --sim               the simulated RTL
"""
import argparse
import colorsys
import threading
import time

from imgui_bundle import hello_imgui, imgui, immapp

from .board import connect
from .host import FpgaHost
from .lights import MAX_LEVEL, MAX_PIXELS, Lights

COLORS = {"Red": (1, 0, 0), "Green": (0, 1, 0), "Blue": (0, 0, 1), "White": (1, 1, 1), "Orange": (1, .4, 0), "Purple": (.6, 0, 1)}
EFFECTS = ["Off", "Solid", "Running light", "Rainbow"]
RC_ERRORS = {0xC000: "no signal", 0x8000: "stuck high", 0x4000: "pulse too short"}
BLUE, GOOD, BAD, DIM = (imgui.ImVec4(*c, 1) for c in ((.486, .675, .973), (.2, .85, .45), (.95, .35, .3), (.6, .65, .72)))


# @impl [SPEC-FAB-07] docs/SPECIFICATION.md
class Model:
    """The window sets what it wants; one thread owns the host and talks to the FPGA."""

    def __init__(self, open_host, pixels=9):
        self.open_host = open_host
        self.leds, self.pixels, self.level = 1, pixels, 8
        self.color, self.effect = [0.0, 1.0, 0.0], 0
        self.regs, self.rc = {}, [None] * 6
        self.id = self.motor_enable = self.error = None
        self.read_all = True
        self.run = True
        self.rate = 0.0
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _colors(self, t):
        n = self.pixels
        if self.effect == 1:
            return [tuple(self.color)] * n
        if self.effect == 2:
            return [tuple(self.color) if i == int(t * 8) % n else (0, 0, 0) for i in range(n)]
        if self.effect == 3:
            return [colorsys.hsv_to_rgb((i / n + t * 0.2) % 1, 1, 1) for i in range(n)]
        return [(0, 0, 0)] * n

    def _loop(self):
        while self.run:
            host = None
            try:
                host = self.open_host()
                self._talk(host)
            except Exception as e:  # shown in the window; then connect again
                self.error, self.id = f"{type(e).__name__}: {e}", None
                time.sleep(1)
            finally:
                if host is not None:
                    try:
                        host.close()
                    except Exception:  # the link is already gone
                        pass

    def _talk(self, h):
        self.id = h.read("sys_regs.id_rev")
        self.error = None
        leds = shown = lit = None
        while self.run:
            t0 = time.monotonic()
            if self.leds != leds:
                leds = self.leds
                Lights(h, 1, 0).leds(leds)
            want = (self.pixels, self.level, self._colors(t0))
            if want != shown:
                shown = want
                if lit is not None and lit > want[0]:       # a shorter strip: darken the rest first
                    Lights(h, lit, 0).pixels([(0, 0, 0)] * lit)
                lit = want[0]
                Lights(h, want[0], want[1]).pixels(want[2])
            self.rc = [h.read(f"pwm_decoder.ch{i}") for i in range(1, 7)]
            self.motor_enable = h.read("dshot.enable")
            if self.read_all:
                self.read_all = False
                self.regs = {f"{b}.{r['name']}": (c["base"] + r["offset"], h.read(f"{b}.{r['name']}"))
                             for b, c in h.design.blocks.items() for r in c["regs"] if r["access"].startswith("r") and r["name"] != "rx_data"}
            h.log.clear()
            time.sleep(max(0.0, 0.05 - (time.monotonic() - t0)))
            self.rate = 1 / (time.monotonic() - t0)
        Lights(h, lit or 1, 0).pixels([(0, 0, 0)] * (lit or 1))
        Lights(h, 1, 0).leds(1)

    def start(self):
        self.thread.start()

    def stop(self):
        self.run = False
        self.thread.join(5)


def _lights(m):
    imgui.separator_text("Board LEDs (debug)")
    for i in range(6):
        if i:
            imgui.same_line()
        on = bool(m.leds >> i & 1)
        if on:
            imgui.push_style_color(imgui.Col_.button, imgui.ImVec4(.1, .6, .3, 1))
        if imgui.button(f"{i}##led{i}", (46, 40)):
            m.leds ^= 1 << i
        if on:
            imgui.pop_style_color()
    if imgui.button("All on"):
        m.leds = 0x3F
    imgui.same_line()
    if imgui.button("All off"):
        m.leds = 0

    imgui.separator_text("NeoPixels (INAV)")
    for i, name in enumerate(EFFECTS):
        if i:
            imgui.same_line()
        if imgui.radio_button(name, m.effect == i):
            m.effect = i
    for i, (name, c) in enumerate(COLORS.items()):
        if i:
            imgui.same_line()
        if imgui.button(name):
            m.color, m.effect = list(c), m.effect if m.effect in (1, 2) else 1
    changed, c = imgui.color_edit3("Colour", m.color)
    if changed:
        m.color, m.effect = list(c), m.effect if m.effect in (1, 2) else 1
    m.level = imgui.slider_int("Brightness", m.level, 1, MAX_LEVEL, flags=imgui.SliderFlags_.always_clamp)[1]
    m.pixels = imgui.slider_int("Pixels", m.pixels, 1, MAX_PIXELS, flags=imgui.SliderFlags_.always_clamp)[1]


def _inputs(m):
    imgui.separator_text("RC inputs")
    for i, v in enumerate(m.rc):
        us, err = (0, None) if v is None else (v & 0xFFFF, v >> 16)
        text = "-" if v is None else RC_ERRORS.get(err, f"error {err:#x}") if err else f"{us} us"
        imgui.text(f"CH{i + 1}")
        imgui.same_line(60)
        imgui.progress_bar(0 if err or not us else min(max((us - 1000) / 1000, 0), 1), (-1, 0), text)
    imgui.separator_text("Motors (read only)")
    on = m.motor_enable
    imgui.text_colored(DIM if on is None else BAD if on else GOOD, "unknown" if on is None else f"enable {on:#x}" if on else "disabled")


def _registers(m):
    imgui.separator_text("Registers")
    if imgui.button("Read all"):
        m.read_all = True
    if imgui.begin_table("regs", 3, imgui.TableFlags_.row_bg | imgui.TableFlags_.scroll_y):
        for name in ("Register", "Address", "Value"):
            imgui.table_setup_column(name)
        imgui.table_headers_row()
        for name, (addr, v) in m.regs.items():
            for text in (name, f"{addr:08X}", f"{v:08X}"):
                imgui.table_next_column()
                imgui.text(text)
        imgui.end_table()


def draw(m):
    if m.error:
        imgui.text_colored(BAD, f"Not connected: {m.error}")
    elif m.id is None:
        imgui.text_colored(DIM, "Connecting...")
    else:
        imgui.text_colored(GOOD, f"Connected, FPGA {m.id:08X}, {m.rate:.0f} updates/s")
    if imgui.begin_table("main", 2, imgui.TableFlags_.resizable):
        imgui.table_next_column()
        _lights(m)
        imgui.table_next_column()
        _inputs(m)
        _registers(m)
        imgui.end_table()


def _style():
    s = imgui.get_style()
    s.frame_rounding, s.frame_padding, s.item_spacing = 6, imgui.ImVec2(10, 6), imgui.ImVec2(8, 8)
    s.set_color_(imgui.Col_.window_bg, imgui.ImVec4(.071, .075, .086, 1))
    s.set_color_(imgui.Col_.slider_grab, BLUE)
    s.set_color_(imgui.Col_.check_mark, BLUE)


def runner(m):
    p = hello_imgui.RunnerParams()
    p.app_window_params.window_title = "AbstractX FPGA Studio"
    p.app_window_params.window_geometry.size = (1100, 640)
    p.callbacks.show_gui = lambda: draw(m)
    p.callbacks.setup_imgui_style = _style
    p.fps_idling.enable_idling = False
    p.ini_disable = True
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sim", action="store_true", help="the simulated RTL instead of a board")
    ap.add_argument("--pixels", type=int, default=9, choices=range(1, MAX_PIXELS + 1), metavar="N")
    ap.add_argument("ssh", nargs="*", help="after --: the ssh command to the A7Z")
    a = ap.parse_args()
    if a.sim == bool(a.ssh):
        ap.error("give --sim, or -- and the ssh command")
    m = Model((lambda: FpgaHost.simulated("spi_fabric")) if a.sim else (lambda: connect(a.ssh)), a.pixels)
    m.start()
    try:
        immapp.run(runner(m))
    finally:
        m.stop()


if __name__ == "__main__":
    main()
