# Adding a Block

[All documents](../README.md#documents)

The rules are `[SPEC-FAB-03]` in [SPECIFICATION.md](SPECIFICATION.md). In order:

1. **Spec first.** Add a `[SPEC-*]` requirement: registers, pins, behaviour and a LUT and flip-flop budget.
2. **Write the block** in `rtl/<area>/asp_<name>.sv` with the standard port names, tagged `// @impl`.
3. **Write its test**, `sim/cocotb/test_asp_<name>_cocotb.py`, tagged `@verifies`, and register it in `sim/CMakeLists.txt`. Check it fails on a deliberately broken block.
4. **Connect it:** one address decode entry and one instance in each top that uses it, and add the file to `hw/common/gowin_synth.tcl` and the `asp_top` list in `sim/cocotb/Makefile`. Describe it in `cores/<name>.json` and list it with its base address in each `designs/*.json` that builds it (`[SPEC-FAB-08]`).
5. **Check it:** `cocotb-regression`, `rtl-lint`, `rtl-synth-check`, then `fpga-fit` on every board that builds it.
6. **Record** the size and Fmax, naming the tool, in the commit message. Anything that drives a real device needs `board-bringup` before it is called working.
