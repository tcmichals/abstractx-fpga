# abstractx-fpga Agent and Contributor Rules

These rules follow AbstractX's `AGENTS.md` and `docs/SPECTRACE.md`, narrowed to RTL. **They are not optional.**

## 0. The Operating Loop (every change)

1. **Retrieve before changing code.** Read the governing `[SPEC-*]` sections.
2. **Spec first.** Change the requirement (what and why) before the code. RTL is not changed until the spec reflects the decision.
3. **Check with skills, not memory.** Run the skills in `.agents/skills/` named in each requirement's `Verified by` line.
4. **Record everything, in git.** Commands and results go in the commit message. Every lesson goes in `engineering_log.md` with a
   category: `product-bug`, `tool-bug`, `false-alarm`, `process-gap` or `hardware-fact`.
5. **Record misses honestly.** What was missed, which check should have caught it, and why it did not. Fix the requirement, then add or
   fix a check and show it fails on the old code and passes on the new.
6. **Never claim done without evidence.** End every report with what was not checked (target, hardware, tool).
7. **Commit and push** `main` when a piece of work is done.

## 1. Specifications

* `docs/SPECIFICATION.md`: the framework and the block socket (`[SPEC-FAB-*]`)
* `docs/tier2_contracts/TLP_BUS_SPECIFICATION.md`: the TLP format (`[SPEC-TLP-*]`)
* `hw/*/SPECIFICATION.md`: each board

Requirements are `### \`[SPEC-AREA-NN]\` Title` blocks with `* **Requirement**:`, `* **Verified by**:` and `* **Implementation Target**:`.
Implementing code carries `// @impl [SPEC-*] <spec file>`; tests carry `@verifies [SPEC-*] <spec file>` and must exercise the code the tag names.

SpecTrace has its own copy in `tools/`; **nothing here runs from an AbstractX checkout or writes there**:
```bash
python3 -B tools/spectrace_matrix.py --root . --check-drift
python3 -B tools/spectrace_matrix.py --root . --check-skills
python3 -B tools/spectrace_matrix.py --root . --check-verifies
```
* **Rules between two chips are numbered** (`* **INT-3** ... shall ...`) and stand in one place. The code that keeps a rule and the test that checks it
  both carry `@rule INT-3`. Write the rule, then a test that fails, then the code. `tests/test_rule_tags.py` finds a missing tag; it cannot tell
  whether a test is good enough, so put the fault back once and see the test fail.

## 2. No Unverified Claims

Never write "passing", "verified", a cycle count, a LUT count or an Fmax into any Markdown unless the same change ran the command that
produced it. Name the tool, target and seed. If you did not run it, say "not verified". Tag presence is not correctness. A test that cannot fail is not evidence.

## 3. RTL Conventions

* **Naming**: files and top modules use the `asp_` prefix (`asp_foo.sv` contains `module asp_foo`).
* **Every `.sv` change has a cocotb testbench** in `sim/cocotb/test_<module>_cocotb.py`, registered in `sim/CMakeLists.txt`. Unregistered tests
  never run. AXI-Stream testbenches use randomised back-pressure and check `tlast` framing.
* **Interfaces**: physical logic stays in its front end; the data plane is AXI-Stream (`tdata/tvalid/tready/tlast`); the control plane is
  Wishbone (`cyc/stb/we/adr/dat/ack`). AXI appears only at a transport that requires it.
* **Drivers**: every `always_ff`-driven register has exactly one driver.
* **The framework is kept.** The router, Wishbone master, SPI frontend and AXI bridge are tested and change only for a recorded reason.
  New function arrives as a block ([SPEC-FAB-03]).
* **Comments**: short, and point to the requirement; architecture lives in the specs.

## 4. Sizes

A size is a guess until a named tool, target and seed produced it. Yosys and Gowin differ by about a third on this design, so a fit claim
names which one. Fit must be checked on each board a block is built for.

## 5. Git and Licensing

* Every commit uses `Tim Michals <tcmichals@gmail.com>` and carries no `Co-Authored-By` trailer or other AI metadata. Commits extracted from
  AbstractX that already carry one are left as they are.
* GPL-3.0-or-later for this repository.
