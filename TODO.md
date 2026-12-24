# abstractx-fpga TODO

Order is the current plan. Nothing here has run on a board yet.

## Next: tools
- [ ] **Studio** `[SPEC-FAB-07]`: `abstractx-fpga-studio` on `FpgaHost` over SPI or AXI/AXIS. Design picker from the JSON files; run, pause and step; register view from the core JSON files; TLP log; pin timeline; a test that drives the real GUI headless.
- [ ] AXI-Stream path in the Python host: `AxiTransport` uses the bridge's packet ports, not an AXIS DMA path yet.
- [ ] IMU auto-DMA through the Python host, with a simulated ICM-42688-P: watch the interrupt pin, run the SPI commands, check the TLP stream.

## Next: blocks
- [ ] DShot / serial pin mux at `0x400`, from `rt-fc-offloader` (`wb_serial_dshot_mux`), with two-way motor pins.
- [ ] Half-duplex serial for ESC passthrough: `asp_uart_core` or `wb_esc_uart`, not yet chosen.
- [ ] PWM decoder at 6 inputs on the boards that need it.
- [ ] 9K build option without IMU auto-DMA. It stays on for QMTECH.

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
