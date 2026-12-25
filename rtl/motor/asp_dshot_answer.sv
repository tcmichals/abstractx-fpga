// Copyright (C) 2026 Tim Michals
// SPDX-License-Identifier: GPL-3.0-or-later

`default_nettype none

// Reads an ESC's answer to a bidirectional DShot command.
//
// On the wire: the line rests high. The answer is 21 levels of BIT_CLKS each, the first one low. A change of
// level is a 1, no change is a 0; that gives 20 bits, four groups of 5. The 5-bit codes are chosen so that the
// level changes often: the receiver restarts its bit timer at every change and so follows the ESC's clock.
// Each group stands for 4 bits: 12 bits of value and a checksum.
// @impl [SPEC-FAB-16] docs/SPECIFICATION.md
module asp_dshot_answer #(
    parameter logic [15:0] BIT_CLKS  = 16'd144,
    parameter logic [15:0] WAIT_CLKS = 16'd6480
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         i_sending,     // a command is on the wire, or the mode is off
    input  wire         i_line,
    output logic [31:0] o_reply        // [11:0] value, [16] good, [17] bad, [18] none, [31:24] good answers
);
    // 5-bit code -> {valid, 4 bits}
    function automatic logic [4:0] decode(input logic [4:0] code);
        case (code)
            5'h19: decode = 5'h10;  5'h1B: decode = 5'h11;  5'h12: decode = 5'h12;  5'h13: decode = 5'h13;
            5'h1D: decode = 5'h14;  5'h15: decode = 5'h15;  5'h16: decode = 5'h16;  5'h17: decode = 5'h17;
            5'h1A: decode = 5'h18;  5'h09: decode = 5'h19;  5'h0A: decode = 5'h1A;  5'h0B: decode = 5'h1B;
            5'h1E: decode = 5'h1C;  5'h0D: decode = 5'h1D;  5'h0E: decode = 5'h1E;  5'h0F: decode = 5'h1F;
            default: decode = 5'h00;
        endcase
    endfunction

    typedef enum logic [2:0] { IDLE, WAIT_START, READ, DECODE, CHECK } state_t;
    state_t      state;
    logic [2:0]  line;                 // two flip-flops against metastability, and the level before
    logic [15:0] timer;
    logic [4:0]  left;                 // levels still to read
    logic [20:0] levels;
    logic [19:0] nibbles;              // four times {valid, 4 bits}

    wire         change = line[2] != line[1];
    wire  [19:0] code   = levels[20:1] ^ levels[19:0];
    wire         valid  = nibbles[19] && nibbles[14] && nibbles[9] && nibbles[4]
                          && (nibbles[18:15] ^ nibbles[13:10] ^ nibbles[8:5] ^ nibbles[3:0]) == 4'hF;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state   <= IDLE;
            line    <= 3'b111;
            timer   <= 16'd0;
            left    <= 5'd0;
            levels  <= 21'd0;
            nibbles <= 20'd0;
            o_reply <= 32'd0;
        end else begin
            line <= {line[1:0], i_line};
            if (i_sending) begin
                state <= WAIT_START;
                timer <= 16'd0;
            end else begin
                case (state)
                    WAIT_START: begin
                        timer <= timer + 16'd1;
                        if (change && !line[1]) begin
                            state <= READ;
                            timer <= 16'd0;
                            left  <= 5'd21;
                        end else if (timer == WAIT_CLKS) begin
                            state          <= IDLE;
                            o_reply[18:16] <= 3'b100;
                        end
                    end
                    READ: begin
                        // The middle of a level is half a bit after a change, and a whole bit after the last middle.
                        timer <= (change || timer == BIT_CLKS - 16'd1) ? 16'd0 : timer + 16'd1;
                        if (!change && timer == BIT_CLKS / 16'd2) begin
                            levels <= {levels[19:0], line[1]};
                            left   <= left - 5'd1;
                            if (left == 5'd1) state <= DECODE;
                        end
                    end
                    DECODE: begin
                        nibbles <= {decode(code[19:15]), decode(code[14:10]), decode(code[9:5]), decode(code[4:0])};
                        state   <= CHECK;
                    end
                    CHECK: begin
                        state <= IDLE;
                        if (valid) begin
                            o_reply <= {o_reply[31:24] + 8'd1, 5'd0, 3'b001, 4'd0,
                                        nibbles[18:15], nibbles[13:10], nibbles[8:5]};
                        end else begin
                            o_reply[18:16] <= 3'b010;
                        end
                    end
                    default: state <= IDLE;
                endcase
            end
        end
    end
endmodule

`default_nettype wire
