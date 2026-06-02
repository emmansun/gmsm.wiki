即将推出的Arrow Lake和Lunar Lake处理器系列，将支持SHA512、SM3/SM4以及AVX-VNNI等指令集。
* https://cdrdv2-public.intel.com/819680/architecture-instruction-set-extensions-programming-reference.pdf
* https://github.com/intel/intel-ipsec-mb/commit/2b7458c8670e4f33789a89a4561d1bf5b11a9b7c
* https://github.com/intel/intel-ipsec-mb/commit/fae17fa2cc7629e16c98b6390224483e308ae528

![image](https://github.com/emmansun/gmsm/assets/7235232/3e74e357-44a6-452d-85c8-704d41a29bd8)

## SM3
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm3ni.go). 比ARM64-CE的SM3指令简单。  
[实现](https://github.com/emmansun/gmsm/blob/amd64-sm3sm4ni/internal/sm3/sm3blockni_amd64.s)  
## SM4
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm4ni.go). 和ARM64-CE的SM4指令类似。

## 指令
```asm
// =========================================================================
// VEX 前缀辅助宏 (处理 XMM0~15 / YMM0~15 的扩展位)
// =========================================================================

// VEX_Rp(x): 提取 VEX.R' 位 (R 的逆位)
// 作用：当操作数使用 XMM8~15 时，需要占用 REX.R 位。
//       在 VEX 编码中，这个位存为逆位：XMM0~7 为 1，XMM8~15 为 0。
// 原理：x < 8 时，x>>3 为 0，取反为 1；x >= 8 时，x>>3 为 1，取反为 0。
#define VEX_Rp(x)  (((~(x)) >> 3) & 1)

// VEX_Bp(x): 提取 VEX.B' 位 (B 的逆位)
// 作用：同 R'，当操作数使用 XMM8~15 且放入 ModRM.r/m 字段时，需要占用 REX.B 位。
//       在 VEX 编码中同样存为逆位。
#define VEX_Bp(x)  (((~(x)) >> 3) & 1)

// VEX_VVVV(x): 提取 VEX.vvvv 字段 (4位，源寄存器逆位)
// 作用：VEX 指令的第一个源操作数 (src1) 编码在 vvvv 中。
//       规则是原寄存器编号的 4-bit 取反 (1's complement)。
// 原理：例如 XMM2 (0010)，取反后为 1101 (13)。
#define VEX_VVVV(x) ((~(x)) & 0xF)


// =========================================================================
// ModRM 字节辅助宏 (处理寄存器的低 3 位)
// =========================================================================

// ModRM 字节结构: [ mod(2位) | reg(3位) | r/m(3位) ]

// MODRM_REG3(x): 将寄存器编号的低 3 位放入 ModRM 的 reg 字段 (第 3~5 位)
// 作用：提取 x & 7，并左移 3 位放到 reg 位置。
//       在 SM3/SM4 NI 指令中，这个位置放的是 src2 (第三个操作数)。
#define MODRM_REG3(x) (((x) & 7) << 3)

// MODRM_RM3(x): 将寄存器编号的低 3 位放入 ModRM 的 r/m 字段 (第 0~2 位)
// 作用：提取 x & 7，直接放在最低位。
//       在 SM3/SM4 NI 寄存器指令中，这个位置放的是 dst (目标操作数)。
//       在内存指令中，这里放的是基址寄存器 (如 %r10 的编码)。
#define MODRM_RM3(x)  ((x) & 7)


// VSM3MSG1 xmm1, xmm2, xmm3
#define VSM3MSG1(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x00) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM3MSG2 xmm1, xmm2, xmm3
#define VSM3MSG2(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM3RNDS2 xmm1, xmm2, xmm3, imm8
#define VSM3RNDS2(Xd, Xs1, Xs2, IMM8) \
    BYTE $0xC4; \
    BYTE $((0x43) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDE; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2)); \
    BYTE $((IMM8) & 0xFF)

// VSM4KEY4 xmm1, xmm2, xmm3
#define VSM4KEY4(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x62) | (VEX_Rp(Xd) << 5) | (VEX_Bp(Xs2) << 7)); \
    BYTE $((0x02) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM4RNDS4 xmm1, xmm2, xmm3
#define VSM4RNDS4(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x62) | (VEX_Rp(Xd) << 5) | (VEX_Bp(Xs2) << 7)); \
    BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM4RNDS4_mem  (%r10), xmm2, xmm3  (无偏移量)
// mod = 00 (0x00 << 6)
#define VSM4RNDS4_MEM_NO_OFF(Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7)); \
    BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0x02) | MODRM_REG3(Xs2)) // mod=00, rm=010(r10)

// VSM4RNDS4_mem  offset(%r10), xmm2, xmm3  (8位偏移量)
// mod = 01 (0x01 << 6 = 0x40)
#define VSM4RNDS4_MEM_8BIT_OFF(Xs1, Xs2, OFFSET) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7)); \
    BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0x42) | MODRM_REG3(Xs2)); \ // mod=01, rm=010(r10) -> 0x02 | 0x40 = 0x42
    BYTE $((OFFSET) & 0xFF)

```