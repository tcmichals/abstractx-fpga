# Tang Primer 25K core module on our own board

[All documents](../../README.md#documents)

Notes for the flight carrier PCB. Nothing here is built. Source: Sipeed "Tang Primer 25K Specification v1.0" (2023-09-15), pin tables, joined with
`primer25k.cst`. **Check against the schematics of the module and the dock before ordering a PCB:** they were not read.

* Module: 22.9 x 17.8 mm, two 60-pin 0.4 mm connectors, J1 and J2. On our board: two Hirose `DF40C-60DS-0.4V(51)` (the module has
  `DF40C-60DP-0.4V(51)`). Taller versions exist; the height decides what fits under the module.
* The module has flash and the supplies for the chip. The 50 MHz clock (ball E2) is not on the connectors, so it should be on the module (inferred).

## Signals (all on J1)

| Connector | Pin | Ball | Bank | Signal | Goes to |
| :--- | :--- | :--- | :--- | :--- | :--- |
| J1 | 4 | H5 | 1 | `i_pwm_pins[3]` | RC channel 4 |
| J1 | 8 | L5 | 1 | `o_motor_pins[3]` | Motor 4 |
| J1 | 12 | H8 | 1 | `i_pwm_pins[2]` | RC channel 3 |
| J1 | 16 | G7 | 1 | `i_pwm_pins[1]` | RC channel 2 |
| J1 | 17 | E8 | 4 | `o_led` | heartbeat LED |
| J1 | 18 | G8 | 1 | `i_pwm_pins[5]` | RC channel 6 |
| J1 | 20 | F5 | 1 | `i_pwm_pins[0]` | RC channel 1 |
| J1 | 22 | G5 | 1 | `i_pwm_pins[4]` | RC channel 5 |
| J1 | 41 | G11 | 7 | `i_spi_cs_n` | A7Z chip select, header pin 7 (PB0) |
| J1 | 43 | G10 | 7 | `o_int_req` | interrupt to the A7Z (pin not assigned yet) |
| J1 | 46 | K11 | 7 | `o_motor_pins[2]` | Motor 3 |
| J1 | 47 | D11 | 6 | `io_spi_io0` | A7Z data to FPGA, header pin 29 (PB2) |
| J1 | 48 | L11 | 7 | `i_uart_rx` | UART in |
| J1 | 49 | D10 | 6 | `o_debug_pins[0]` | debug 0 |
| J1 | 51 | C11 | 6 | `i_spi_sclk` | A7Z clock, header pin 11 (PB1) |
| J1 | 52 | E11 | 6 | `o_motor_pins[1]` | Motor 2 |
| J1 | 53 | C10 | 6 | `o_debug_pins[2]` | debug 2 |
| J1 | 54 | E10 | 6 | `o_uart_tx` | UART out |
| J1 | 55 | B11 | 6 | `io_spi_io1` | A7Z data from FPGA, header pin 31 (PB3) |
| J1 | 56 | A11 | 6 | `o_motor_pins[0]` | Motor 1 |
| J1 | 57 | B10 | 6 | `o_debug_pins[1]` | debug 1 |
| J1 | 58 | A10 | 6 | `o_neopixel_pin` | LED data (3.3 V to 5 V shifter) |

## Power, configuration and programming

| Connector | Pins | Net | On our board |
| :--- | :--- | :--- | :--- |
| J2 | 52, 54, 56, 58, 60 | 5 V in (3.6 to 5.5 V) | from the 5 V supply |
| J2 | 46, 48, 50 | 3.3 V out of the module | to the bank supplies below; its current limit is not in the specification |
| J1 | 24, 26 | bank 0/1 supply in | 3.3 V (RC inputs, motor 4) |
| J1 | 29, 31 | bank 6/7 supply in | 3.3 V (A7Z link, motors 1 to 3, LED, UART) |
| J2 | 2, 4 | bank 2/3 supply in | 3.3 V (no signals of ours, but the module asks for it) |
| J2 | 21, 23, 25, 27 | JTAG TCK, TMS, TDO, TDI | programming pads, with 3.3 V and GND |
| J1 | 17, 25 | READY, DONE | resistors, as on the dock |
| J2 | 13 | RECONFIG | test pad |
| J1 | 1, 15, 27, 45, 59, 2, 28, 50, 60 | GND | ground plane |
| J2 | 1, 19, 29, 35, 41, 47, 53, 59 | GND | ground plane |

* JTAG_TCK, READY and DONE need resistors on our board. The specification gives no values: copy them from the dock's schematic.
* Pull each motor signal down on our board: the pins' level before the bitstream loads is not known (`[SPEC-TP25K-02]`).
* Connect the FPGA's 3.3 V and the A7Z's 3.3 V only through ground and signals, never to each other.
* The connectors only hold by friction. A flying board needs a bracket or clamp over the module.
