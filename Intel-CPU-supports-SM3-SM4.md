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
[实现](https://github.com/emmansun/gmsm/blob/amd64-sm3sm4ni/internal/sm4/asm_amd64.s) 

## 指令
```asm
// --- VEX and ModRM Helper Macros ---
// R' bit (Bit 7 of VEX.Byte2): Extends ModRM.reg. Inverted: 1 means no extension (0-7), 0 means extension (+8).
#define VEX_Rp(x)  (1 - ((x) >> 3))
// B' bit (Bit 5 of VEX.Byte2): Extends ModRM.rm or SIB.base. Inverted logic same as R'.
#define VEX_Bp(x)  (1 - ((x) >> 3))
// vvvv field (Bits 6:3 of VEX.Byte3): Encodes the first source operand (Xs1). Fully inverted (4 bits).
#define VEX_VVVV(x) (15 - (x))
// ModRM.reg field (Bits 5:3 of ModRM): Encodes the destination operand (Xd).
#define MODRM_REG3(x) (((x) & 7) << 3)
// ModRM.rm field (Bits 2:0 of ModRM): Encodes the second source operand (Xs2) or base register.
#define MODRM_RM3(x)  ((x) & 7)

// --- Instruction Macros (Intel Syntax: Xd, Xs1, Xs2) ---
// VSM3MSG1 xmm1, xmm2, xmm3
// Intel Syntax: Xd (dst), Xs1 (src1), Xs2 (src2)
// Opcode: VEX.NDS.128.0F38.W0 DA /r (Note: NO 66h prefix, pp=00)
// Mapping: STANDARD - Xd -> reg, Xs1 -> vvvv, Xs2 -> rm
#define VSM3MSG1(Xd, Xs1, Xs2) \
	BYTE $0xC4; \
	/* VEX.Byte2: [R'(Xd) X'=0 B'(Xs2) m=00010(0F38)] -> Base 0x42 */ \
	BYTE $((0x42) | (VEX_Rp(Xd) << 7) | (VEX_Bp(Xs2) << 5)); \
	/* VEX.Byte3: [W=0 vvvv(Xs1) L=0 pp=00(none)] -> Base 0x00 */ \
	BYTE $((0x00) | (VEX_VVVV(Xs1) << 3)); \
	BYTE $0xDA; \
	/* ModRM: [mod=11 reg(Xd) rm(Xs2)] -> Base 0xC0 */ \
	BYTE $((0xC0) | MODRM_RM3(Xs2) | MODRM_REG3(Xd))

// VSM3MSG2 xmm1, xmm2, xmm3
// Intel Syntax: Xd (dst), Xs1 (src1), Xs2 (src2)
// Opcode: VEX.NDS.128.66.0F38.W0 DA /r (Has 66h prefix, pp=01)
// Mapping: STANDARD - Xd -> reg, Xs1 -> vvvv, Xs2 -> rm
#define VSM3MSG2(Xd, Xs1, Xs2) \
	BYTE $0xC4; \
	/* VEX.Byte2: [R'(Xd) X'=0 B'(Xs2) m=00010(0F38)] -> Base 0x42 */ \
	BYTE $((0x42) | (VEX_Rp(Xd) << 7) | (VEX_Bp(Xs2) << 5)); \
	/* VEX.Byte3: [W=0 vvvv(Xs1) L=0 pp=01(66h)] -> Base 0x01 */ \
	BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
	BYTE $0xDA; \
	/* ModRM: [mod=11 reg(Xd) rm(Xs2)] -> Base 0xC0 */ \
	BYTE $((0xC0) | MODRM_RM3(Xs2) | MODRM_REG3(Xd))

// VSM3RNDS2 xmm1, xmm2, xmm3, imm8
// Intel Syntax: Xd (dst), Xs1 (src1), Xs2 (src2), IMM8
// Opcode: VEX.NDS.128.66.0F3A.W0 DE /r ib (0F3A map for imm8, pp=01 for 66h)
// Mapping: STANDARD - Xd -> reg, Xs1 -> vvvv, Xs2 -> rm
#define VSM3RNDS2(Xd, Xs1, Xs2, IMM8) \
	BYTE $0xC4; \
	/* VEX.Byte2: [R'(Xd) X'=0 B'(Xs2) m=00011(0F3A)] -> Base 0x43 */ \
	BYTE $((0x43) | (VEX_Rp(Xd) << 7) | (VEX_Bp(Xs2) << 5)); \
	/* VEX.Byte3: [W=0 vvvv(Xs1) L=0 pp=01(66h)] -> Base 0x01 */ \
	BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
	BYTE $0xDE; \
	/* ModRM: [mod=11 reg(Xd) rm(Xs2)] -> Base 0xC0 */ \
	BYTE $((0xC0) | MODRM_REG3(Xd) | MODRM_RM3(Xs2)); \
	/* Immediate byte */ \
	BYTE $((IMM8) & 0xFF)

// VSM4KEY4 xmm1, xmm2, xmm3
// Opcode Map: VEX.NDS.LIG.66.0F38.W0 DA /r
// Mapping: Xd -> reg, Xs1 -> vvvv, Xs2 -> rm
#define VSM4KEY4(Xd, Xs1, Xs2) \
	BYTE $0xC4; \
	/* VEX.Byte2: [R'(Xd) X'=1 B'(Xs2) m=00010(0F38)] -> Base 0x62 */ \
	BYTE $((0x62) | (VEX_Bp(Xs2) << 5) | (VEX_Rp(Xd) << 7)); \
	/* VEX.Byte3: [W=0 vvvv(Xs1) L=1 pp=10(66h)] -> Base 0x02 */ \
	BYTE $((0x02) | (VEX_VVVV(Xs1) << 3)); \
	BYTE $0xDA; \
	/* ModRM: [mod=11 reg(Xd) rm(Xs2)] -> Base 0xC0 */ \
	BYTE $((0xC0) | MODRM_RM3(Xs2) | MODRM_REG3(Xd))

// VSM4RNDS4 xmm1, xmm2, xmm3
// Opcode Map: VEX.NDS.LIG.F2.0F38.W0 DA /r
// Mapping: Xd -> reg, Xs1 -> vvvv, Xs2 -> rm
#define VSM4RNDS4(Xd, Xs1, Xs2) \
	BYTE $0xC4; \
	/* VEX.Byte2: [R'(Xd) X'=1 B'(Xs2) m=00010(0F38)] -> Base 0x62 */ \
	BYTE $((0x62) | (VEX_Bp(Xs2) << 5) | (VEX_Rp(Xd) << 7)); \
	/* VEX.Byte3: [W=0 vvvv(Xs1) L=1 pp=11(F2h)] -> Base 0x03 */ \
	BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
	BYTE $0xDA; \
	/* ModRM: [mod=11 reg(Xd) rm(Xs2)] -> Base 0xC0 */ \
	BYTE $((0xC0) | MODRM_RM3(Xs2) | MODRM_REG3(Xd))
```