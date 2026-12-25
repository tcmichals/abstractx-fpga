# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Clicks the real studio window, without a display, on the simulated RTL.

@verifies [SPEC-FAB-07] docs/SPECIFICATION.md
@verifies [SPEC-FAB-13] docs/SPECIFICATION.md (Lights)
@verifies [SPEC-FAB-15] docs/SPECIFICATION.md (host side)
"""
import time

import pytest

pytest.importorskip("imgui_bundle")
from imgui_bundle import hello_imgui, imgui, immapp  # noqa: E402

from axfpga import studio  # noqa: E402
from axfpga.host import FpgaHost  # noqa: E402

te = imgui.test_engine


def test_clicks_reach_the_fpga():
    writes = []

    def open_host():
        h = FpgaHost.simulated("spi_fabric")
        real = h.write_reg
        h.write_reg = lambda a, v: (writes.append((a, v)), real(a, v))[1]
        return h

    m = studio.Model(open_host, pixels=3)
    p = studio.runner(m)
    p.platform_backend_type = hello_imgui.PlatformBackendType.null
    p.renderer_backend_type = hello_imgui.RendererBackendType.null
    p.callbacks.post_init = lambda: imgui.get_io().__setattr__(
        "backend_flags", imgui.get_io().backend_flags | imgui.BackendFlags_.renderer_has_textures)
    p.use_imgui_test_engine = True
    out = []

    def body(ctx):
        def wait(cond, what):
            end = time.monotonic() + 30
            while not cond():
                assert time.monotonic() < end, f"{what}; {m.error}"
                ctx.yield_()
                time.sleep(0.005)      # let the FPGA thread run
        try:
            wait(lambda: m.id == 0xABF10164 and m.regs, "never connected")
            ctx.set_ref("Main window (title bar invisible)")
            ctx.item_click("**/3##led3")
            wait(lambda: (0x4000000C, 0x36) in writes, "LED 3 was not lit")
            ctx.item_click("**/Red")
            wait(lambda: (0x40000604, 0x000800) in writes, "red, level 8, did not arrive as G R B")
            wait(lambda: (0x40000600, 3) in writes, "the strip was not started")
            R, G, B, OFF = 0x000800, 0x080000, 0x000008, 0      # wire order G R B, level 8

            def strip(*c):
                want = [(0x40000604 + 4 * i, v) for i, v in enumerate(c)] + [(0x40000600, 3)]
                wait(lambda: writes[-4:] == want and [tuple(round(8 * x) for x in s) for s in m.shown()]
                     == [(v >> 8 & 255, v >> 16, v & 255) for v in c], f"the strip and the squares did not become {want}, last {writes[-4:]}")
            strip(R, R, R)
            for click, want in [("Per pixel", (R, R, R)),       # keeps what is lit
                                ("Blue", (B, B, B)),            # no pixel clicked: all
                                ("Red", (R, R, R)),
                                ("##px1", (R, OFF, R)),         # already red: off, the others stay
                                ("##px1", (R, R, R)),           # and on again
                                ("Blue", (R, B, R)),            # the pixel clicked last
                                ("##px2", (R, B, B)),
                                ("Green", (R, B, G)),
                                ("Paint all", (G, G, G)),
                                ("Red", (R, R, R)),             # all again
                                ("Off", (OFF, OFF, OFF)),
                                ("##px0", (R, OFF, OFF)),       # from off, one pixel
                                ("Clear all", (OFF, OFF, OFF)),
                                ("Blue", (B, B, B))]:
                ctx.item_click("**/" + click)
                strip(*want)
            ctx.item_click("**/RGBW strip (32 bits per pixel)")
            wait(lambda: writes[-1] == (0x40000600, 0x103), "RGBW was not selected")
            ctx.item_click("**/White")
            wait(lambda: writes[-4:] == [(0x40000604 + 4 * i, 0x08000000) for i in range(3)] + [(0x40000600, 0x103)],
                 "white did not go to the white LED")
            out.append("ok")
        except Exception as e:  # must not vanish in the engine
            out.append(f"{type(e).__name__}: {e}")

    def register():
        te.register_test(hello_imgui.get_imgui_test_engine(), "studio", "clicks").test_func = body
    p.callbacks.register_tests = register
    st = {"n": 0}

    def before():
        eng = hello_imgui.get_imgui_test_engine()
        st["n"] += 1
        if st["n"] == 4:
            te.get_io(eng).config_run_speed = te.TestRunSpeed.fast
            te.queue_tests(eng, te.TestGroup.tests)
        elif st["n"] > 4 and out:
            hello_imgui.get_runner_params().app_shall_exit = True
    p.callbacks.before_imgui_render = before
    m.start()
    try:
        immapp.run(p)
    except RuntimeError as e:      # imgui-bundle 1.92.9 without a display closes in the wrong order
        assert "DestroyContext" in str(e)
    finally:
        m.stop()
    assert out == ["ok"]
    assert writes[-1] == (0x4000000C, 0x3E)                              # closing leaves only LED 0 on
    assert not [a for a, _ in writes if 0x40000200 <= a < 0x40000300]    # no motor register
