# abstractx-fpga TODO

## Next
- [ ] DShot / serial pin mux at `0x400` from `rt-fc-offloader` (`wb_serial_dshot_mux`), two-way motor pins; half-duplex serial: `asp_uart_core` or `wb_esc_uart`, not yet chosen.
- [ ] PWM decoder at 6 inputs on the boards that need it.
- [ ] 9K build option without IMU auto-DMA (it stays on QMTECH).
- [ ] `hw/tang9k/tang9k.cst`: Gowin refuses it: bank 3 is 1.8 V but `i_reset_n` asks for `LVCMOS33`.

## Open
- [ ] Tell the AbstractX side: the Zynq driver must send DW15 first ([SPEC-FAB-09]). Not checked there.
- [ ] `top_qmtech_zynq7020.sv` does not connect the router's `s_pio_stream_*` inputs (read, not built). Tie them off.
- [ ] Two tops, drifted: PWM is only in `asp_top`. Merging them is a separate decision.
- [ ] TLP spec, QMTECH diagram and `asp_tlp64.h` disagree with the RTL in places; see `[SPEC-FAB-04]` and the TLP spec notes.
- [ ] Debug trace channel 0x04 is required by `[SPEC-ZYNQ-03]` and has no router path.
- [ ] AbstractX to use this repo as a submodule, when its owner says so. It has its own copy until then.
