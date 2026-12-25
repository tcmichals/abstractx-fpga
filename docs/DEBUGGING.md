# Finding faults on a real board

[All documents](../README.md#documents)

A simulation shows whether the logic is right. It does not know the wires, the other chip, the resistors on the board or how fast this one FPGA really is.
This page has the ways we look inside a running board, and faults they found here. Each case is in the [engineering log](../engineering_log.md) with its numbers.

## Ways to look inside

| Way | What it is good for | Limit |
| :--- | :--- | :--- |
| **Board LEDs** | Is the design loaded, does a signal arrive at all? | Six bits, and an eye is slow |
| **One wire at a time** | Wiring. Set one pin of the processor high and low by hand and see which input of the FPGA follows | No timing |
| **A test register** | The whole path. Write a number, read it back, compare | Works only when the link works |
| **Counters** | Rare faults. Sent, received, bad checksum, no answer | Say that something is wrong, not what |
| **Same layout, other clock** | Is it the logic or the speed? Change only the PLL | See case 3 |
| **Serial port over USB** *(planned)* | The link itself, when it does not work | 11,520 bytes a second |

## Case 1: every read stopped after two bits

* **Seen**: on the first day with dual SPI, each packet read stopped after its first pair of bits.
* **Clue**: a test with only one of the two data wires worked. Both together did not.
* **Cause**: both wires switching at the same moment put a short spike on the chip select wire next to them. The FPGA took it for the end of the packet.
* **Fix**: weaker, slower outputs on the data pins, and a filter that ignores short spikes ([`[SPEC-TLP-CS-01]`](tier2_contracts/TLP_BUS_SPECIFICATION.md)). The simulation now puts spikes on that wire.
* **Lesson**: change one thing at a time. "One wire works, two do not" said more than any register.

## Case 2: an input that was always high

* **Seen**: with nothing connected, five RC inputs reported "no signal" and one "stuck high".
* **Clue**: the logic is the same for all six, so the difference had to be outside.
* **Cause**: that pin is shared with the SD card socket, and the board has a 10k resistor to 3.3 V on it. It is stronger than the pull-down inside the FPGA.
* **Fix**: another pin. `tests/test_board_pins.py` now compares our pins with the resistors in the schematic.
* **Lesson**: read the schematic of the board, not only its pin list.

## Case 3: right in simulation, right in the timing report, wrong on the board

* **Seen**: wrong colours, and a few wrong register reads while the LED strip was in use.
* **Clue 1**: a read straight after certain other accesses was wrong, and the next read of the same register was right. So the register was fine and the way back was not.
* **Clue 2**: the extra bits were always the same, and belonged to the value for "no such register". The FPGA had taken the answer before the address had settled.
* **Proof**: the same layout with only another clock setting.

  | Clock | Wrong of 160 checks |
  | :--- | :--- |
  | 95 MHz | 0 |
  | 101 MHz | 20 |
  | 108 MHz | 46 |

* **Cause**: too fast. The timing report had promised 126 MHz.
* **Fix**: 81 MHz, and `tools/bus_test.py` on the board after each new design ([`[SPEC-TN20K-05]`](../hw/tang_nano20k/SPECIFICATION.md)).
* **Lesson**: a report is a calculation. Measure.

Try it: `PYTHONPATH=src python3 tools/bus_test.py ssh root@<board>`

## Case 4: the strip that was mostly dark

* **Seen**: the first two LEDs white, others off, whatever colour was chosen.
* **Clue**: a fixed pattern of red, green, blue came out as pinkish white, off, green.
* **Cause**: the strip has four LEDs in each pixel, red, green, blue and white, and wants 32 bits. We sent 24, so each pixel took bits meant for the next.
* **Fix**: 32 bits for each pixel ([`[SPEC-FAB-15]`](SPECIFICATION.md)).
* **Lesson**: send a pattern you know. A wrong picture of a known pattern shows what happened to the bits.

## Planned: the serial port as a second way in

When the SPI link is broken, everything that needs the SPI link is blind. The Nano's USB cable also carries a serial port, which does not depend on it:

![A debug block listens to the SPI frontend, counts, and sends a text line over the serial pins and the USB chip to a terminal on the PC](../hw/tang_nano20k/assets/serial-debug.svg)

In case 1 a line like `frames 100, good 0, ended early 100, after 2 bits` would have named the fault at once.

115,200 baud is 11,520 bytes a second, and the link can carry about 200 times as much. So the port sends counts and the first error, not every packet. The rule is
[`[SPEC-TN20K-06]`](../hw/tang_nano20k/SPECIFICATION.md). It is not built yet.
