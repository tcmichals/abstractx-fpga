---
name: host-tests
runs_on: host
verifies: "The host API, transports and simulator: the real RTL under Verilator, driven from Python over SPI and AXI."
description: "Check skill. The host API, transports and simulator: the real RTL under Verilator, driven from Python over SPI and AXI. Run when a requirement names this skill in its Verified by line or a change touches what it checks."
---

# Skill: host-tests

**What it verifies**: The host API, transports and simulator: the real RTL under Verilator, driven from Python over SPI and AXI.

## How to run

```bash
uv run pytest
```

## Pass criteria

Every test passes. A test that cannot fail is not evidence: each new check is shown to fail on broken code.

## Evidence

pytest summary line in the commit message.
