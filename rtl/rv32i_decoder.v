`timescale 1ns/1ps

// RV32I Instruction Decoder and Immediate Generator
module rv32i_decoder (
    input  wire [31:0] instr,
    output wire [4:0]  rs1,
    output wire [4:0]  rs2,
    output wire [4:0]  rd,
    output wire [2:0]  funct3,
    output reg  [31:0] imm,
    output reg  [3:0]  alu_op,
    output reg         alu_src_a_pc,
    output reg         alu_src_b_imm,
    output reg         reg_we,
    output reg         mem_re,
    output reg         mem_we,
    output reg         is_branch,
    output reg         is_jal,
    output reg         is_jalr,
    output reg         wb_is_pc4
);
    localparam [6:0]
        OP_LUI    = 7'b0110111,
        OP_AUIPC  = 7'b0010111,
        OP_JAL    = 7'b1101111,
        OP_JALR   = 7'b1100111,
        OP_BRANCH = 7'b1100011,
        OP_LOAD   = 7'b0000011,
        OP_STORE  = 7'b0100011,
        OP_IMM    = 7'b0010011,
        OP_REG    = 7'b0110011;

    localparam [3:0]
        ALU_ADD  = 4'd0,
        ALU_SUB  = 4'd1,
        ALU_SLL  = 4'd2,
        ALU_SLT  = 4'd3,
        ALU_SLTU = 4'd4,
        ALU_XOR  = 4'd5,
        ALU_SRL  = 4'd6,
        ALU_SRA  = 4'd7,
        ALU_OR   = 4'd8,
        ALU_AND  = 4'd9,
        ALU_PASS = 4'd10;

    wire [6:0] opcode = instr[6:0];
    wire [6:0] funct7 = instr[31:25];

    assign rs1    = instr[19:15];
    assign rs2    = instr[24:20];
    assign rd     = instr[11:7];
    assign funct3 = instr[14:12];

    always @(*) begin
        imm           = 32'd0;
        alu_op        = ALU_ADD;
        alu_src_a_pc  = 1'b0;
        alu_src_b_imm = 1'b0;
        reg_we        = 1'b0;
        mem_re        = 1'b0;
        mem_we        = 1'b0;
        is_branch     = 1'b0;
        is_jal        = 1'b0;
        is_jalr       = 1'b0;
        wb_is_pc4     = 1'b0;

        case (opcode)
            OP_LUI: begin
                imm           = {instr[31:12], 12'd0};
                alu_op        = ALU_PASS;
                alu_src_b_imm = 1'b1;
                reg_we        = 1'b1;
            end
            OP_AUIPC: begin
                imm           = {instr[31:12], 12'd0};
                alu_op        = ALU_ADD;
                alu_src_a_pc  = 1'b1;
                alu_src_b_imm = 1'b1;
                reg_we        = 1'b1;
            end
            OP_JAL: begin
                imm       = {{12{instr[31]}}, instr[19:12], instr[20], instr[30:21], 1'b0};
                reg_we    = 1'b1;
                is_jal    = 1'b1;
                wb_is_pc4 = 1'b1;
            end
            OP_JALR: begin
                imm           = {{20{instr[31]}}, instr[31:20]};
                alu_op        = ALU_ADD;
                alu_src_b_imm = 1'b1;
                reg_we        = 1'b1;
                is_jalr       = 1'b1;
                wb_is_pc4     = 1'b1;
            end
            OP_BRANCH: begin
                imm       = {{20{instr[31]}}, instr[7], instr[30:25], instr[11:8], 1'b0};
                is_branch = 1'b1;
                case (funct3)
                    3'b000, 3'b001: alu_op = ALU_SUB;
                    3'b100, 3'b101: alu_op = ALU_SLT;
                    3'b110, 3'b111: alu_op = ALU_SLTU;
                    default:        alu_op = ALU_SUB;
                endcase
            end
            OP_LOAD: begin
                imm           = {{20{instr[31]}}, instr[31:20]};
                alu_op        = ALU_ADD;
                alu_src_b_imm = 1'b1;
                reg_we        = 1'b1;
                mem_re        = 1'b1;
            end
            OP_STORE: begin
                imm           = {{20{instr[31]}}, instr[31:25], instr[11:7]};
                alu_op        = ALU_ADD;
                alu_src_b_imm = 1'b1;
                mem_we        = 1'b1;
            end
            OP_IMM: begin
                imm           = {{20{instr[31]}}, instr[31:20]};
                alu_src_b_imm = 1'b1;
                reg_we        = 1'b1;
                case (funct3)
                    3'b000: alu_op = ALU_ADD;
                    3'b010: alu_op = ALU_SLT;
                    3'b011: alu_op = ALU_SLTU;
                    3'b100: alu_op = ALU_XOR;
                    3'b110: alu_op = ALU_OR;
                    3'b111: alu_op = ALU_AND;
                    3'b001: alu_op = ALU_SLL;
                    3'b101: alu_op = instr[30] ? ALU_SRA : ALU_SRL;
                    default: alu_op = ALU_ADD;
                endcase
            end
            OP_REG: begin
                reg_we = 1'b1;
                case (funct3)
                    3'b000: alu_op = (funct7[5]) ? ALU_SUB : ALU_ADD;
                    3'b001: alu_op = ALU_SLL;
                    3'b010: alu_op = ALU_SLT;
                    3'b011: alu_op = ALU_SLTU;
                    3'b100: alu_op = ALU_XOR;
                    3'b101: alu_op = (funct7[5]) ? ALU_SRA : ALU_SRL;
                    3'b110: alu_op = ALU_OR;
                    3'b111: alu_op = ALU_AND;
                    default: alu_op = ALU_ADD;
                endcase
            end
            default: begin
                // NOP / unsupported opcode safely leaves control signals deasserted
            end
        endcase
    end
endmodule
