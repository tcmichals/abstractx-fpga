# abstractx-fpga

The FPGA half of [AbstractX](https://github.com/tcmichals/AbstractX): a framework that carries 64-byte TLPs over SPI or AXI to a Wishbone bus
and AXI-Stream data paths, and a library of small hardware blocks (DShot, UART, PWM decode, NeoPixel, IMU auto-DMA) that attach to it.

The framework stays fixed. New function arrives as a small block on a standard socket, see [docs/ADDING_A_BLOCK.md](docs/ADDING_A_BLOCK.md).

* [AGENTS.md](AGENTS.md): the development rules
* [docs/SPECIFICATION.md](docs/SPECIFICATION.md): the framework and the address map
* [docs/tier2_contracts/TLP_BUS_SPECIFICATION.md](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md): the TLP format
* `hw/`: board tops, pins and the build (`make -f hw/Makefile tang9k`)

```bash
source ~/.tools/oss-cad-suite/environment
python3 tools/run_cocotb.py
```

Status and results live in `engineering_log.md` and the commit messages, not here.
