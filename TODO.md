# abstractx-fpga TODO

Order is the current plan. The Tang Nano 20K design runs on a board (2026-12-25); the others have not.

## Next: a real bus (owner, 2026-12-25)
Why: decode, answer selection and acknowledge are wired together in `asp_top`, and an access has one clock for all of it. That path gave wrong reads at 108 MHz.
Packets also move as 512 parallel bits. The packets on the wire and the register addresses stay as they are. Rules first, then failing tests, then RTL.
Owner's choice: packets travel inside the FPGA as a true 32-bit AXI-Stream (`tdata`, `tvalid`, `tready`, `tlast`); registers stay on Wishbone; the bus controller is the bridge between the two.
- [ ] Save the working 81 MHz design first: commit and push (needs the owner's OK).
- [ ] Specification: bus rules and timing diagrams. Address, block selection and answer each get their own clock; an address nobody has ends in an error.
- [ ] Bus tests: every access of every block checked against those rules, in simulation.
- [ ] `asp_bus`: address decode, registered answer, time limit and error, out of `asp_top`.
- [ ] Bus controller, AXI-Stream to Wishbone: the only bus master. Packet stream in, reads and writes, answer stream out. Replaces `asp_wishbone_master`.
- [ ] Same bus port names on every block, moved over one at a time (changes `[SPEC-FAB-03]`: existing blocks keep their names today).
- [ ] SPI link split up: wires to a 32-bit AXI-Stream and the CRC, apart from the packet logic. `asp_spi_frontend` is 469 lines now.
- [ ] Packet queues and router on the same AXI-Stream, 32 bits wide (16 words, `tlast` on the last), queues in block memory; only packets with a good CRC go on.
- [ ] Reclocking: a register stage that can stall (`asp_axis_reg`, a skid buffer: data, valid and ready all registered) between link, queues, router and bus controller, and registered
  requests and answers on Wishbone, so no wire crosses the chip and back in one clock.
- [ ] Reclocking between clocks: a queue with two clocks (`asp_axis_async_fifo`), so the link and the blocks can each have their own clock. Only if measuring shows that it is needed.
- [ ] UART and IMU streams on the same AXI-Stream, joined by an arbiter that never mixes two packets.
- [ ] Register bus as a choice (owner): only the bridge knows which bus is behind it, so AXI-Stream to Wishbone can be exchanged for AXI-Stream to AXI-Lite without touching the link or the queues.
- [ ] Library of reusable parts (owner), `rtl/lib/`: register stage, queue, queue with two clocks, arbiter, router, CRC, bridge, bus. Each knows nothing about AbstractX packets
  unless its name says so, has its own test, its own page with a diagram, and an entry in the block table.
- [ ] Diagrams (owner): one of the whole design, one of the path of a packet, one of the clocks and register stages, and one small one for each library part with its handshake timing. As SVG from a source file in git.
- [ ] Zynq: the same stream goes straight to its AXI DMA, so both kinds of board share everything behind the link (`[SPEC-FAB-01]`).
- [ ] NeoPixel colours in memory instead of 1,024 flip-flops, and readable by the host.
- [ ] `[SPEC-FAB-17]`: RC inputs send a packet for each receiver frame, instead of being asked.
- [ ] `[SPEC-FAB-18]`: profiling. Trace block with a test, in the design, on channel `0x04`; events on one time line in the studio.
- [ ] RC pulse decoder: it holds the slowest path since the IMU block is gone.
- [ ] Measure the real speed limit on the board with `tools/bus_test.py` at several clocks. Goal of the owner: about 150 MHz.
- [ ] Find out why nextpnr reports 25 to 30 % too much (`[SPEC-TN20K-05]`).

## Next: Nano 20K on the quad
- [ ] Bidirectional DShot with a real ESC (Bluejay), without propellers. In simulation only so far. Measure the motor pins at power-on first.
- [ ] RC inputs with a real receiver.
- [ ] `[SPEC-TN20K-06]`: SPI link state as text over the Nano's USB serial port.
- [ ] Load the design into the Nano's flash (temporary memory only today; needs the owner's OK).

## Next: repository
- [ ] CI: there is none here. Host tests, cocotb and lint on each push.
- [ ] Skills in the layout of AbstractX (12 skills with named checks), with a link in the README.

- [ ] Zynq specification: four automatically drawn charts to SVG.

## Done on 2026-12-25
- [x] README and specification say what this is; diagrams as SVG; `docs/DEBUGGING.md`.
- [x] NeoPixel: 32 bits per pixel; the owner confirmed the strip works.
- [x] Studio: colour buttons, single pixels and "all".
- [x] Clock 81 MHz, and `tools/bus_test.py` finds a clock that is too fast on the board.
- [x] RC channel 3 moved to pin 74; the pin file is checked against the board's pull-ups.
- [x] Bidirectional DShot, in simulation only.
- [x] IMU block left out of the Nano design (`IMU_ENABLE = 0`).
- [x] The simulated Nano design is checked against the one on the board.

## Next: tools
- [ ] **Studio** `[SPEC-FAB-07]`: `abstractx-fpga-studio` on `FpgaHost` over SPI or AXI/AXIS. Design picker from the JSON files; run, pause and step; register view from the core JSON files; TLP log; pin timeline; a test that drives the real GUI headless.
- [ ] AXI-Stream path in the Python host: `AxiTransport` uses the bridge's packet ports, not an AXIS DMA path yet.
- [ ] IMU auto-DMA through the Python host, with a simulated ICM-42688-P: watch the interrupt pin, run the SPI commands, check the TLP stream.

## Next: blocks
- [ ] DShot / serial pin mux at `0x400`, from `rt-fc-offloader` (`wb_serial_dshot_mux`), with two-way motor pins.
- [ ] Half-duplex serial for ESC passthrough: `asp_uart_core` or `wb_esc_uart`, not yet chosen.
- [ ] PWM decoder at 6 inputs on the boards that need it.
- [ ] 9K without IMU auto-DMA: the option exists (`IMU_ENABLE = 0`, used by the Nano 20K); set it in the 9K top. It stays on for QMTECH.

## Next: test gaps
- [ ] `asp_uart_core`: no cocotb test of its own.
- [ ] `asp_axi_dma`: no test.
- [ ] `asp_ila_trace`: no test.
- [ ] NeoPixel, UART and PWM through the Python host, over both transports.
- [ ] Inherited `@verifies [SPEC-FPGA-CLK-01]` tags (3) name none of its `@impl` sites.

## Next: fit and boards
- [ ] Primer 25K (`[SPEC-TP25K-02]`): check pin 1 of each PMOD on the dock, then load the bitstream and read the ID register `0xABF10164` over SPI from the A7Z.
- [ ] Primer 25K: measure the motor pins before and while the bitstream loads. No ESC until then.
- [ ] `[SPEC-FAB-11]`: owner to confirm the 20 ms motor timeout.
- [ ] `[SPEC-FAB-12]`: owner to confirm 50 ms for a lost RC signal. Fit the changed decoder on the Primer 25K.
- [ ] `hw/tang9k/tang9k.cst`: Gowin refuses it, because bank 3 is 1.8 V but `i_reset_n` asks for `LVCMOS33`. No real 9K bitstream until this is fixed.
- [ ] Rerun Gowin fit on the 9K after the Wishbone master fix; the recorded runs predate it and had the pin settings stripped.
- [ ] Fit on every other board (20K, Primer 20K, CYC1000, QMTECH).
- [ ] `board-bringup` on a real board.

## Open
- [ ] AbstractX side, for its owner: the Zynq driver must send DW15 first (`[SPEC-FAB-09]`, not checked there), and it still has the double-completion bug fixed here (`[SPEC-FAB-10]`).
- [ ] `top_qmtech_zynq7020.sv` does not connect the router's `s_pio_stream_*` inputs (read, not built). Tie them off.
- [ ] Rename the router's spare `s_pio_stream_*` port.
- [ ] Two tops have drifted: PWM is only in `asp_top`. Merging them is a separate decision.
- [ ] TLP spec, QMTECH diagram and `asp_tlp64.h` disagree with the RTL in places; see `[SPEC-FAB-04]` and the TLP spec notes.
- [ ] Debug trace channel 0x04 is required by `[SPEC-ZYNQ-03]` and has no router path.
- [ ] QMTECH spec: `[SPEC-ZYNQ-07]` is marked superseded, but its PIO text and targets are still there. Rewrite it once the QMTECH design is settled.
- [ ] AbstractX to use this repo as a submodule, when its owner says so. It has its own copy until then.
