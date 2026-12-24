# hardware build for Tang boards
# Run from project ROOT: make -f hw/Makefile tang9k

TOOLS_DIR ?= $(HOME)/.tools/oss-cad-suite/bin
YOSYS  = $(TOOLS_DIR)/yosys
NEXTPNR = $(TOOLS_DIR)/nextpnr-himbaechel
GOWIN_PACK = $(TOOLS_DIR)/gowin_pack

# Build directories
BUILD_DIR = build_hw

.PHONY: all tang9k clean primer20k primer25k tang_nano20k tang_nano20k_fit tang_nano20k_link

all: tang9k primer20k primer25k tang_nano20k

# --- Tang Nano 9K ---
T9_FAMILY = GW1N-9
T9_DEVICE = GW1NR-LV9QN88PC6/I5

tang9k: $(BUILD_DIR)/tang9k.fs

$(BUILD_DIR)/tang9k.json: hw/tang9k/top_tang9k.sv rtl/asp_top.sv rtl/pwm/asp_pwm_decoder.sv
	mkdir -p $(BUILD_DIR)
	TOP_MODULE=top_tang9k \
	BOARD_TOP_FILE=hw/tang9k/top_tang9k.sv \
	OUTPUT_JSON=$@ \
	$(YOSYS) -p "tcl hw/common/gowin_synth.tcl"

$(BUILD_DIR)/tang9k_pnr.json: $(BUILD_DIR)/tang9k.json hw/tang9k/tang9k.cst
	$(NEXTPNR) --device $(T9_DEVICE) \
		--json $< \
		--write $@ \
		--vopt family=$(T9_FAMILY) \
		--vopt cst=hw/tang9k/tang9k.cst

$(BUILD_DIR)/tang9k.fs: $(BUILD_DIR)/tang9k_pnr.json
	$(GOWIN_PACK) -d $(T9_DEVICE) -o $@ $<

# --- Tang Primer 20K ---
TP20_FAMILY = GW2A-18
TP20_DEVICE = GW2A-LV18PG256C8/I7

primer20k: $(BUILD_DIR)/primer20k.fs

$(BUILD_DIR)/primer20k.json: hw/primer20k/top_primer20k.sv rtl/asp_top.sv rtl/pwm/asp_pwm_decoder.sv
	mkdir -p $(BUILD_DIR)
	TOP_MODULE=top_primer20k \
	BOARD_TOP_FILE=hw/primer20k/top_primer20k.sv \
	OUTPUT_JSON=$@ \
	$(YOSYS) -p "tcl hw/common/gowin_synth.tcl"

$(BUILD_DIR)/primer20k_pnr.json: $(BUILD_DIR)/primer20k.json hw/primer20k/primer20k.cst
	$(NEXTPNR) --device $(TP20_DEVICE) \
		--json $< \
		--write $@ \
		--vopt family=$(TP20_FAMILY) \
		--vopt cst=hw/primer20k/primer20k.cst

$(BUILD_DIR)/primer20k.fs: $(BUILD_DIR)/primer20k_pnr.json
	$(GOWIN_PACK) -d $(TP20_DEVICE) -o $@ $<

# --- Tang Nano 20K (Cubie A5E test target, [SPEC-TN20K-01]) ---
TN20_FAMILY = GW2A-18C
TN20_DEVICE = GW2AR-LV18QN88C8/I7
TN20_RTL = $(wildcard rtl/*.sv rtl/*/*.sv)

tang_nano20k: $(BUILD_DIR)/tang_nano20k.fs

$(BUILD_DIR)/tang_nano20k.json: hw/tang_nano20k/top_tang_nano20k.sv $(TN20_RTL)
	mkdir -p $(BUILD_DIR)
	TOP_MODULE=top_tang_nano20k \
	BOARD_TOP_FILE=hw/tang_nano20k/top_tang_nano20k.sv \
	OUTPUT_JSON=$@ \
	$(YOSYS) -p "tcl hw/common/gowin_synth.tcl"

$(BUILD_DIR)/tang_nano20k_pnr.json: $(BUILD_DIR)/tang_nano20k.json hw/tang_nano20k/tang_nano20k.cst
	$(NEXTPNR) --device $(TN20_DEVICE) \
		--json $< \
		--write $@ \
		--freq 27 \
		--vopt family=$(TN20_FAMILY) \
		--vopt cst=hw/tang_nano20k/tang_nano20k.cst

$(BUILD_DIR)/tang_nano20k.fs: $(BUILD_DIR)/tang_nano20k_pnr.json
	$(GOWIN_PACK) -d $(TN20_FAMILY) -o $@ $<

# Fit/timing measurement only: same design, arbitrary plain pins
# (hw/tang_nano20k/gen_fitonly_cst.py). Never wire hardware to this bitstream.
tang_nano20k_fit: $(BUILD_DIR)/tang_nano20k_fit_pnr.json

$(BUILD_DIR)/tang_nano20k_fit_pnr.json: $(BUILD_DIR)/tang_nano20k.json hw/tang_nano20k/tang_nano20k_fitonly.cst
	$(NEXTPNR) --device $(TN20_DEVICE) \
		--json $< \
		--write $@ \
		--freq 27 \
		--vopt family=$(TN20_FAMILY) \
		--vopt cst=hw/tang_nano20k/tang_nano20k_fitonly.cst

# Cubie A7Z: SPI, INT_REQ, motors, RC, LEDs.
# @impl [SPEC-TN20K-04] hw/tang_nano20k/SPECIFICATION.md
tang_nano20k_link: $(BUILD_DIR)/tang_nano20k_link.fs

$(BUILD_DIR)/tang_nano20k_link.json: hw/tang_nano20k/top_tang_nano20k_link.sv $(TN20_RTL)
	mkdir -p $(BUILD_DIR)
	TOP_MODULE=top_tang_nano20k_link \
	BOARD_TOP_FILE=hw/tang_nano20k/top_tang_nano20k_link.sv \
	OUTPUT_JSON=$@ \
	$(YOSYS) -p "tcl hw/common/gowin_synth.tcl"

$(BUILD_DIR)/tang_nano20k_link_pnr.json: $(BUILD_DIR)/tang_nano20k_link.json hw/tang_nano20k/tang_nano20k_link.cst
	$(NEXTPNR) --device $(TN20_DEVICE) \
		--json $< \
		--write $@ \
		--freq 108 \
		--vopt family=$(TN20_FAMILY) \
		--vopt cst=hw/tang_nano20k/tang_nano20k_link.cst \
		--vopt sspi_as_gpio

$(BUILD_DIR)/tang_nano20k_link.fs: $(BUILD_DIR)/tang_nano20k_link_pnr.json
	$(GOWIN_PACK) -d $(TN20_FAMILY) --sspi_as_gpio -o $@ $<

# --- Tang Primer 25K, the Cubie A7Z's motor and RC board ([SPEC-TP25K-01]) ---
# @impl [SPEC-TP25K-01] hw/primer25k/SPECIFICATION.md
TP25_FAMILY = GW5A-25A
TP25_DEVICE = GW5A-LV25MG121NES
TP25_RTL = $(wildcard rtl/*.sv rtl/*/*.sv)

primer25k: $(BUILD_DIR)/primer25k.fs

$(BUILD_DIR)/primer25k.json: hw/primer25k/top_primer25k.sv hw/common/gowin_synth.tcl $(TP25_RTL)
	mkdir -p $(BUILD_DIR)
	TOP_MODULE=top_primer25k \
	BOARD_TOP_FILE=hw/primer25k/top_primer25k.sv \
	OUTPUT_JSON=$@ \
	GOWIN_FLAGS="-family gw5a -nolutram" \
	$(YOSYS) -p "tcl hw/common/gowin_synth.tcl"

$(BUILD_DIR)/primer25k_pnr.json: $(BUILD_DIR)/primer25k.json hw/primer25k/primer25k.cst
	$(NEXTPNR) --device $(TP25_DEVICE) \
		--json $< \
		--write $@ \
		--freq 50 \
		--vopt cst=hw/primer25k/primer25k.cst \
		--vopt sspi_as_gpio

$(BUILD_DIR)/primer25k.fs: $(BUILD_DIR)/primer25k_pnr.json
	$(GOWIN_PACK) --sspi_as_gpio --cpu_as_gpio --ready_as_gpio -d $(TP25_FAMILY) -o $@ $<

clean:
	rm -rf $(BUILD_DIR)
