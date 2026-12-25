// Copyright (C) 2026 Tim Michals
// SPDX-License-Identifier: GPL-3.0-or-later

`default_nettype wire

// AbstractX Hardware DShot / PWM Motor Output IP Core (Wishbone Slave)
// Address Base: 0x40000200
//
// Features:
// - DShot600 at 1 kHz, normal or bidirectional (the ESC answers with the motor's speed)
// - Up to 8 independent channels
// - Auto-calculates DShot 4-bit CRC hardware checksum
// - Wishbone register interface over 64B PCIe TLP Memory Writes

module asp_dshot_core #(
    parameter int CLK_FREQ_HZ = 50_000_000,
    parameter int NUM_CHANNELS = 8,
    parameter int TIMEOUT_MS   = 20,   // [SPEC-FAB-11]; 1..255
    parameter bit BIDIR        = 1'b0  // [SPEC-FAB-16]: the board can release the pins
) (
    input  wire        clk,
    input  wire        rst_n,

    // Wishbone Slave Interface (Base: 0x40000200)
    input  wire        wb_cyc,
    input  wire        wb_stb,
    input  wire        wb_we,
    input  wire [31:0] wb_addr,
    input  wire [31:0] wb_data_i,
    output logic[31:0] wb_data_o,
    output logic       wb_ack,

    // Motor Output Pins (Ch 1..8)
    output logic [NUM_CHANNELS-1:0] o_motor_pins,
    output logic [NUM_CHANNELS-1:0] o_motor_oe,         // 0: the ESC may drive the wire
    input  wire  [NUM_CHANNELS-1:0] i_motor_pins = '1
);

    // Register Map:
    // 0x40000200: Control. Bit 8: bidirectional DShot; changes only while no channel is enabled
    // 0x40000204: Motor Enable Mask (Bit 0..7)
    // 0x40000208: Timed-out channels (read only, bit 0..7)
    // 0x40000210..0x4000022C: Throttle Values (Ch 0..7, 11-bit throttle 0..2047)
    // 0x40000230..0x4000024C: Answers (read only): [11:0] value, [16] good, [17] bad, [18] none, [31:24] good answers

    logic [31:0] reg_ctrl;
    logic [31:0] reg_enable;
    logic [15:0] throttle_val [0:NUM_CHANNELS-1];

    // Milliseconds since the last throttle write, per channel.
    // @impl [SPEC-FAB-11] docs/SPECIFICATION.md
    logic [7:0]              age [0:NUM_CHANNELS-1];
    logic [NUM_CHANNELS-1:0] timed_out;

    // DShot600 timing derived from the real clock, rounded to the nearest clock
    // (at 50 MHz: 83 / 31 / 62; at 27 MHz: 45 / 17 / 34).
    // @impl [SPEC-FPGA-CLK-01] hw/tang_nano20k/SPECIFICATION.md
    localparam int DS600_BIT_I = (CLK_FREQ_HZ + 300_000) / 600_000;              // 1/600 kHz
    localparam int DS600_T0H_I = (CLK_FREQ_HZ * 5 + 4_000_000) / 8_000_000;      // 0.625 us
    localparam int DS600_T1H_I = (CLK_FREQ_HZ * 5 + 2_000_000) / 4_000_000;      // 1.25 us
    localparam int FRAME_I     = (CLK_FREQ_HZ + 500) / 1000;                     // 1 kHz frames
    localparam logic [15:0] DS600_BIT_CLKS = 16'(DS600_BIT_I);
    localparam logic [15:0] DS600_T0H_CLKS = 16'(DS600_T0H_I);
    localparam logic [15:0] DS600_T1H_CLKS = 16'(DS600_T1H_I);
    localparam logic [31:0] FRAME_CLKS     = 32'(FRAME_I);

    // The answer: 21 bits at 5/4 of the command's rate, about 30 us after it.
    // @impl [SPEC-FAB-16] docs/SPECIFICATION.md
    localparam int RX_BIT_I  = (CLK_FREQ_HZ + 375_000) / 750_000;                // 1.33 us
    localparam int RX_WAIT_I = (CLK_FREQ_HZ / 1_000_000) * 60;                   // latest start
    localparam logic [15:0] RX_BIT_CLKS  = 16'(RX_BIT_I);
    localparam logic [15:0] RX_WAIT_CLKS = 16'(RX_WAIT_I);
    logic [31:0] reply [0:NUM_CHANNELS-1];
    wire         bidir = BIDIR && reg_ctrl[8];

    logic [31:0] frame_cnt;
    logic        frame_tick;

    // 1 kHz DShot Frame Trigger
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            frame_cnt  <= 32'd0;
            frame_tick <= 1'b0;
        end else begin
            if (frame_cnt >= FRAME_CLKS - 32'd1) begin
                frame_cnt  <= 32'd0;
                frame_tick <= 1'b1;
            end else begin
                frame_cnt  <= frame_cnt + 32'd1;
                frame_tick <= 1'b0;
            end
        end
    end

    // Wishbone Register Writes
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            reg_ctrl   <= 32'd0;
            reg_enable <= 32'd0;
            wb_ack     <= 1'b0;
            wb_data_o  <= 32'd0;
            timed_out  <= '1;            // no command yet
            for (int i = 0; i < NUM_CHANNELS; i++) begin
                throttle_val[i] <= 16'd0;
                age[i]          <= 8'd0;
            end
        end else begin
            wb_ack <= 1'b0;
            if (frame_tick) begin
                for (int i = 0; i < NUM_CHANNELS; i++) begin
                    if (age[i] >= 8'(TIMEOUT_MS - 1)) begin
                        throttle_val[i] <= 16'd0;
                        timed_out[i]    <= 1'b1;
                    end else begin
                        age[i] <= age[i] + 8'd1;
                    end
                end
            end
            // A write in the same clock wins over the timeout.
            if (wb_cyc && wb_stb && !wb_ack) begin
                wb_ack <= 1'b1;
                if (wb_we) begin
                    if (wb_addr[7:0] == 8'h00) begin
                        reg_ctrl   <= {wb_data_i[31:9], BIDIR && (reg_enable == 32'd0 ? wb_data_i[8] : reg_ctrl[8]), wb_data_i[7:0]};
                    end else if (wb_addr[7:0] == 8'h04) begin
                        reg_enable <= wb_data_i;
                    end else if (wb_addr[7:0] >= 8'h10 && wb_addr[7:0] < 8'h10 + (NUM_CHANNELS * 4)) begin
                        throttle_val[(wb_addr[7:0] - 8'h10) >> 2] <= wb_data_i[15:0];
                        age[(wb_addr[7:0] - 8'h10) >> 2]          <= 8'd0;
                        timed_out[(wb_addr[7:0] - 8'h10) >> 2]    <= 1'b0;
                    end
                end else begin
                    if (wb_addr[7:0] == 8'h00) begin
                        wb_data_o <= reg_ctrl;
                    end else if (wb_addr[7:0] == 8'h04) begin
                        wb_data_o <= reg_enable;
                    end else if (wb_addr[7:0] == 8'h08) begin
                        wb_data_o <= 32'(timed_out);
                    end else if (wb_addr[7:0] >= 8'h10 && wb_addr[7:0] < 8'h10 + (NUM_CHANNELS * 4)) begin
                        wb_data_o <= {16'd0, throttle_val[(wb_addr[7:0] - 8'h10) >> 2]};
                    end else if (wb_addr[7:0] >= 8'h30 && wb_addr[7:0] < 8'h30 + (NUM_CHANNELS * 4)) begin
                        wb_data_o <= reply[(wb_addr[7:0] - 8'h30) >> 2];
                    end else begin
                        wb_data_o <= 32'd0;
                    end
                end
            end
        end
    end

    // Individual DShot Channel Frame Generators
    genvar c;
    generate
        for (c = 0; c < NUM_CHANNELS; c++) begin : gen_dshot_ch
            logic [15:0] packet;
            logic [3:0]  crc;
            logic [15:0] shift_reg;
            logic [4:0]  bit_idx;
            logic [15:0] bit_clk_cnt;
            logic        active;

            // Calculate DShot 4-bit CRC: (packet ^ (packet >> 4) ^ (packet >> 8)) & 0x0F
            wire [11:0] packet_12b = {throttle_val[c][10:0], 1'b0}; // 11-bit throttle + telemetry bit
            assign crc = packet_12b[11:8] ^ packet_12b[7:4] ^ packet_12b[3:0] ^ {4{bidir}};
            assign packet = {packet_12b, crc};

            // Bidirectional: inverted, and driven only while a command is sent.
            logic pulse;
            assign o_motor_pins[c] = pulse ^ bidir;
            assign o_motor_oe[c]   = !bidir || active;

            always_ff @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    shift_reg     <= 16'd0;
                    bit_idx       <= 5'd0;
                    bit_clk_cnt   <= 16'd0;
                    active        <= 1'b0;
                    pulse <= 1'b0;
                end else if (reg_enable[c]) begin
                    if (frame_tick) begin
                        shift_reg     <= packet;
                        bit_idx       <= 5'd16;
                        bit_clk_cnt   <= 16'd0;
                        active        <= 1'b1;
                    end else if (active) begin
                        if (bit_clk_cnt >= DS600_BIT_CLKS - 16'd1) begin
                            bit_clk_cnt <= 16'd0;
                            if (bit_idx == 5'd1) begin
                                active <= 1'b0;
                                pulse <= 1'b0;
                            end else begin
                                bit_idx <= bit_idx - 5'd1;
                            end
                        end else begin
                            bit_clk_cnt <= bit_clk_cnt + 16'd1;
                            // Generate DShot NRZ pulse
                            if (shift_reg[bit_idx-1]) begin
                                pulse <= (bit_clk_cnt < DS600_T1H_CLKS);
                            end else begin
                                pulse <= (bit_clk_cnt < DS600_T0H_CLKS);
                            end
                        end
                    end else begin
                        pulse <= 1'b0;
                    end
                end else begin
                    pulse <= 1'b0;
                    active          <= 1'b0;
                end
            end

            if (BIDIR) begin : gen_answer
                asp_dshot_answer #(
                    .BIT_CLKS(RX_BIT_CLKS), .WAIT_CLKS(RX_WAIT_CLKS)
                ) u_answer (
                    .clk(clk), .rst_n(rst_n),
                    .i_sending(!bidir || !reg_enable[c] || active),
                    .i_line(i_motor_pins[c]),
                    .o_reply(reply[c])
                );
            end else begin : gen_no_answer
                assign reply[c] = 32'd0;
            end
        end
    endgenerate

endmodule
