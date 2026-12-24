# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""Clicks the real studio window, without a display, on the simulated RTL.

@verifies [SPEC-FAB-07] docs/SPECIFICATION.md
@verifies [SPEC-FAB-13] docs/SPECIFICATION.md (Lights)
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
            ctx.item_click("**/Per pixel")
            ctx.item_click("**/Blue")
            ctx.item_click("**/##px1")
            ctx.item_click("**/Green")
            ctx.item_click("**/##px2")
            want = [(0x40000604, 0), (0x40000608, 0x000008), (0x4000060C, 0x080000), (0x40000600, 3)]
            wait(lambda: any(writes[i:i + 4] == want for i in range(len(writes))), "pixels 1 blue and 2 green did not arrive")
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
