Lunar Lake 和 Arrow Lake（酷睿 Ultra 200 系列，2024 年 9/10 月上市）率先支持 SM3-NI/SM4-NI 指令（连同 SHA512-NI、AVX-VNNI 等）；随后发布的 Xeon 6+（Clearwater Forest）同样支持，Intel 密码学原语库已针对这些 CPU 提供基于 SM4 新指令的优化路径。

硬件检测位：`CPUID.(EAX=7,ECX=1).EAX[1]` = SM3、`EAX[2]` = SM4。gmsm 的 `internal/deps/cpu` 即按此探测（`X86.HasSM3/HasSM4`）；各 SKU（尤其移动版）是否开放这两位，请以自己机器的实测为准。

参考资料：
* https://cdrdv2-public.intel.com/819680/architecture-instruction-set-extensions-programming-reference.pdf
* intel-ipsec-mb 加入 SM3-NI/SM4-NI 支持的两个提交：
* https://github.com/intel/intel-ipsec-mb/commit/2b7458c8670e4f33789a89a4561d1bf5b11a9b7c
* https://github.com/intel/intel-ipsec-mb/commit/fae17fa2cc7629e16c98b6390224483e308ae528
* https://www.intel.cn/content/www/cn/zh/developer/articles/release-notes/cryptography-primitives-library.html

![image](https://github.com/emmansun/gmsm/assets/7235232/3e74e357-44a6-452d-85c8-704d41a29bd8)

## SM3
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm3ni.go). 比ARM64-CE的SM3指令简单。  
[实现](https://github.com/emmansun/gmsm/blob/amd64-sm3sm4ni/internal/sm3/sm3blockni_amd64.s)  

## SM4
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm4ni.go). 和ARM64-CE的SM4指令类似。  
[实现](https://github.com/emmansun/gmsm/blob/amd64-sm3sm4ni/internal/sm4/asm_amd64.s) 

## gmsm 实现现状

* **arm64**：SM3-NI 与 SM4-NI（含 GCM/XTS 的 sm4ni 路径）已合入 main，按 `cpu.ARM64.HasSM3/HasSM4` 自动分发，可用环境变量 `DISABLE_SM3NI=1`、`DISABLE_SM4NI=1` 关闭。
* **amd64**：VSM3/VSM4 汇编实现在 [amd64-sm3sm4ni 分支](https://github.com/emmansun/gmsm/tree/amd64-sm3sm4ni)（含 SM4-NI XTS 路径），**尚未合入 main**；main 中 `internal/cpuid` 对 amd64 的 `HasSM4` 目前硬编码为 `false`，即使用户 CPU 已暴露 SM4-NI 位，也不会分发到该路径。上面 SM3/SM4 两节的"实现"链接均指向该分支，合入后请更新。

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