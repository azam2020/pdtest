`timescale 1ns/1ps

// 3-Stage Pipelined RV32I RISC-V Core (IF -> ID/EX -> WB)
// Designed as a clean, synthesizable physical-design test vehicle.
module rv32i_core #(
    parameter [31:0] RESET_PC = 32'h0000_0000
) (
    input  wire        clk,
    input  wire        rst_n,

    // Instruction memory interface (combinational read from imem_addr)
    output wire [31:0] imem_addr,
    input  wire [31:0] imem_rdata,

    // Data memory interface (synchronous read response in WB stage)
    output wire        dmem_re,
    output wire        dmem_we,
    output wire [3:0]  dmem_wstrb,
    output wire [31:0] dmem_addr,
    output wire [31:0] dmem_wdata,
    input  wire [31:0] dmem_rdata,

    // Observability / debug retirement port
    output reg         wb_valid_out,
    output reg  [31:0] wb_pc_out,
    output reg  [31:0] wb_data_out
);
    // -------------------------------------------------------------------------
    // Stage 1: Instruction Fetch (IF)
    // -------------------------------------------------------------------------
    reg [31:0] pc;
    reg [31:0] id_pc;
    reg [31:0] id_instr;
    reg        id_valid;

    assign imem_addr = pc;

    // -------------------------------------------------------------------------
    // Stage 2: Instruction Decode & Execute (ID/EX)
    // -------------------------------------------------------------------------
    wire [4:0]  id_rs1, id_rs2, id_rd;
    wire [2:0]  id_funct3;
    wire [31:0] id_imm;
    wire [3:0]  id_alu_op;
    wire        id_alu_src_a_pc;
    wire        id_alu_src_b_imm;
    wire        id_reg_we;
    wire        id_mem_re;
    wire        id_mem_we;
    wire        id_is_branch;
    wire        id_is_jal;
    wire        id_is_jalr;
    wire        id_wb_is_pc4;

    rv32i_decoder u_decoder (
        .instr         (id_instr),
        .rs1           (id_rs1),
        .rs2           (id_rs2),
        .rd            (id_rd),
        .funct3        (id_funct3),
        .imm           (id_imm),
        .alu_op        (id_alu_op),
        .alu_src_a_pc  (id_alu_src_a_pc),
        .alu_src_b_imm (id_alu_src_b_imm),
        .reg_we        (id_reg_we),
        .mem_re        (id_mem_re),
        .mem_we        (id_mem_we),
        .is_branch     (id_is_branch),
        .is_jal        (id_is_jal),
        .is_jalr       (id_is_jalr),
        .wb_is_pc4     (id_wb_is_pc4)
    );

    // -------------------------------------------------------------------------
    // Stage 3: Writeback (WB) signals (declared early for forwarding)
    // -------------------------------------------------------------------------
    reg         wb_valid;
    reg         wb_reg_we;
    reg  [4:0]  wb_rd;
    reg  [31:0] wb_alu_res;
    reg         wb_mem_re;
    reg  [2:0]  wb_funct3;
    reg  [31:0] wb_pc;
    reg  [31:0] wb_pc4;
    reg         wb_is_pc4;
    reg  [1:0]  wb_byte_off;

    reg  [31:0] wb_load_data;
    wire [31:0] wb_final_data;

    always @(*) begin
        case (wb_funct3)
            3'b000: begin // LB
                case (wb_byte_off)
                    2'd0: wb_load_data = {{24{dmem_rdata[7]}},  dmem_rdata[7:0]};
                    2'd1: wb_load_data = {{24{dmem_rdata[15]}}, dmem_rdata[15:8]};
                    2'd2: wb_load_data = {{24{dmem_rdata[23]}}, dmem_rdata[23:16]};
                    default: wb_load_data = {{24{dmem_rdata[31]}}, dmem_rdata[31:24]};
                endcase
            end
            3'b001: begin // LH
                wb_load_data = wb_byte_off[1] ? {{16{dmem_rdata[31]}}, dmem_rdata[31:16]}
                                              : {{16{dmem_rdata[15]}}, dmem_rdata[15:0]};
            end
            3'b100: begin // LBU
                case (wb_byte_off)
                    2'd0: wb_load_data = {24'd0, dmem_rdata[7:0]};
                    2'd1: wb_load_data = {24'd0, dmem_rdata[15:8]};
                    2'd2: wb_load_data = {24'd0, dmem_rdata[23:16]};
                    default: wb_load_data = {24'd0, dmem_rdata[31:24]};
                endcase
            end
            3'b101: begin // LHU
                wb_load_data = wb_byte_off[1] ? {16'd0, dmem_rdata[31:16]}
                                              : {16'd0, dmem_rdata[15:0]};
            end
            default: begin // LW
                wb_load_data = dmem_rdata;
            end
        endcase
    end

    assign wb_final_data = wb_mem_re ? wb_load_data :
                           wb_is_pc4 ? wb_pc4 : wb_alu_res;

    wire [31:0] rf_rs1_data, rf_rs2_data;

    rv32i_regfile u_regfile (
        .clk      (clk),
        .rst_n    (rst_n),
        .we       (wb_valid && wb_reg_we),
        .rs1_addr (id_rs1),
        .rs2_addr (id_rs2),
        .rd_addr  (wb_rd),
        .rd_data  (wb_final_data),
        .rs1_data (rf_rs1_data),
        .rs2_data (rf_rs2_data)
    );

    // Load-use hazard detection (breaks synchronous SRAM -> ALU critical path)
    wire uses_rs1 = !(id_alu_src_a_pc || id_is_jal);
    wire uses_rs2 = (!id_alu_src_b_imm) || id_is_branch || id_mem_we;
    wire load_use_stall = id_valid && wb_valid && wb_mem_re && (wb_rd != 5'd0) &&
                          ((uses_rs1 && (wb_rd == id_rs1)) ||
                           (uses_rs2 && (wb_rd == id_rs2)));

    // Registered ALU-to-ALU / JAL-to-ALU forwarding from WB stage
    wire fwd_wb_rs1 = wb_valid && wb_reg_we && !wb_mem_re && (wb_rd != 5'd0) && (wb_rd == id_rs1);
    wire fwd_wb_rs2 = wb_valid && wb_reg_we && !wb_mem_re && (wb_rd != 5'd0) && (wb_rd == id_rs2);

    wire [31:0] wb_nonload_data = wb_is_pc4 ? wb_pc4 : wb_alu_res;
    wire [31:0] op_rs1 = fwd_wb_rs1 ? wb_nonload_data : rf_rs1_data;
    wire [31:0] op_rs2 = fwd_wb_rs2 ? wb_nonload_data : rf_rs2_data;

    wire [31:0] alu_a = id_alu_src_a_pc ? id_pc : op_rs1;
    wire [31:0] alu_b = id_alu_src_b_imm ? id_imm : op_rs2;
    wire [31:0] alu_res;
    wire        alu_zero;

    rv32i_alu u_alu (
        .a      (alu_a),
        .b      (alu_b),
        .alu_op (id_alu_op),
        .result (alu_res),
        .zero   (alu_zero)
    );

    // Branch / Jump target and condition evaluation
    reg branch_taken;
    always @(*) begin
        case (id_funct3)
            3'b000: branch_taken = alu_zero;          // BEQ
            3'b001: branch_taken = !alu_zero;         // BNE
            3'b100: branch_taken = alu_res[0];        // BLT
            3'b101: branch_taken = !alu_res[0];       // BGE
            3'b110: branch_taken = alu_res[0];        // BLTU
            3'b111: branch_taken = !alu_res[0];       // BGEU
            default: branch_taken = 1'b0;
        endcase
    end

    wire        exec_active = id_valid && !load_use_stall;
    wire        take_branch = exec_active && id_is_branch && branch_taken;
    wire        take_jump   = exec_active && (id_is_jal || id_is_jalr);
    wire        redirect    = take_branch || take_jump;

    wire [31:0] branch_target = id_pc + id_imm;
    wire [31:0] jalr_target   = {alu_res[31:1], 1'b0};
    wire [31:0] redirect_pc   = id_is_jalr ? jalr_target : branch_target;

    // Data memory request generation
    assign dmem_re   = exec_active && id_mem_re;
    assign dmem_we   = exec_active && id_mem_we;
    assign dmem_addr = alu_res;

    reg [3:0]  store_wstrb;
    reg [31:0] store_wdata;
    always @(*) begin
        case (id_funct3)
            3'b000: begin // SB
                store_wstrb = 4'b0001 << alu_res[1:0];
                store_wdata = {4{op_rs2[7:0]}};
            end
            3'b001: begin // SH
                store_wstrb = alu_res[1] ? 4'b1100 : 4'b0011;
                store_wdata = {2{op_rs2[15:0]}};
            end
            default: begin // SW
                store_wstrb = 4'b1111;
                store_wdata = op_rs2;
            end
        endcase
    end

    assign dmem_wstrb = store_wstrb;
    assign dmem_wdata = store_wdata;

    // -------------------------------------------------------------------------
    // Pipeline Sequential Registers
    // -------------------------------------------------------------------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc           <= RESET_PC;
            id_pc        <= RESET_PC;
            id_instr     <= 32'h0000_0013; // ADDI x0, x0, 0 (NOP)
            id_valid     <= 1'b0;

            wb_valid     <= 1'b0;
            wb_reg_we    <= 1'b0;
            wb_rd        <= 5'd0;
            wb_alu_res   <= 32'd0;
            wb_mem_re    <= 1'b0;
            wb_funct3    <= 3'd0;
            wb_pc        <= RESET_PC;
            wb_pc4       <= RESET_PC;
            wb_is_pc4    <= 1'b0;
            wb_byte_off  <= 2'd0;

            wb_valid_out <= 1'b0;
            wb_pc_out    <= RESET_PC;
            wb_data_out  <= 32'd0;
        end else begin
            // IF -> ID/EX
            if (!load_use_stall) begin
                if (redirect) begin
                    pc       <= redirect_pc;
                    id_valid <= 1'b0;
                    id_instr <= 32'h0000_0013;
                end else begin
                    pc       <= pc + 32'd4;
                    id_pc    <= pc;
                    id_instr <= imem_rdata;
                    id_valid <= 1'b1;
                end
            end

            // ID/EX -> WB
            if (exec_active) begin
                wb_valid    <= 1'b1;
                wb_reg_we   <= id_reg_we;
                wb_rd       <= id_rd;
                wb_alu_res  <= alu_res;
                wb_mem_re   <= id_mem_re;
                wb_funct3   <= id_funct3;
                wb_pc       <= id_pc;
                wb_pc4      <= id_pc + 32'd4;
                wb_is_pc4   <= id_wb_is_pc4;
                wb_byte_off <= alu_res[1:0];
            end else begin
                wb_valid    <= 1'b0;
                wb_reg_we   <= 1'b0;
                wb_rd       <= 5'd0;
                wb_mem_re   <= 1'b0;
                wb_is_pc4   <= 1'b0;
            end

            // Registered retire monitor
            wb_valid_out <= wb_valid;
            wb_pc_out    <= wb_pc;
            wb_data_out  <= wb_final_data;
        end
    end
endmodule
