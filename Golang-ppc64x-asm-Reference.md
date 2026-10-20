# Reference
- https://golang.google.cn/cmd/internal/obj/ppc64/
- [POWER Vector Library Manual](https://munroesj52.github.io/index.html)

# 向量指令
## 算术加减、减法
### 加法
- VADDCUQ，对应s390x的VACCQ，计算进位。
- VADDUQM，对应s390x的VAQ，计算两个数之和的低128位。
- VADDECUQ，对应s390x的VACCCQ，带进位加，计算进位。 
- VADDEUQM，对应s390x的VACQ，带进位加，两个数和进位的总和的低128位。

（中间的Q代表位宽）  
所以，两个数相加要同时使用多个指令。下面示例演示 T2||T1||T0 = T1||T0 + RED2||RED1。
```asm
	VADDCUQ  T0, RED1, CAR1       // VACCQ  T0, RED1, CAR1
	VADDUQM  T0, RED1, T0         // VAQ    T0, RED1, T0
	VADDECUQ T1, RED2, CAR1, CAR2 // VACCCQ T1, RED2, CAR1, CAR2
	VADDEUQM T1, RED2, CAR1, T1   // VACQ   T1, RED2, CAR1, T1
	VADDUQM  T2, CAR2, T2         // VAQ    T2, CAR2, T2
```
### 减法
- VSUBCUQ，对应s390x的VSCBIQ，计算借位
- VSUBUQM，对应s390x的VSQ，计算两数之差，结果是差值的低128位。
- VSUBECUQ，对应s390x的VSBCBIQ，带借位减，计算借位
- VSUBEUQM，对应s390x的VSBIQ，带借位减，计算结果的低128位。

下面示例演示 T2||TT1||TT0 = T2||T1||T0 - ZERO||PH||PL。T2是借位。  
```asm
	VSUBCUQ  T0, PL, CAR1       // VSCBIQ  PL, T0, CAR1
	VSUBUQM  T0, PL, TT0        // VSQ     PL, T0, TT0
	VSUBECUQ T1, PH, CAR1, CAR2 // VSBCBIQ T1, PH, CAR1, CAR2
	VSUBEUQM T1, PH, CAR1, TT1  // VSBIQ   T1, PH, CAR1, TT1
	VSUBEUQM T2, ZER, CAR2, T2  // VSBIQ   T2, ZER, CAR2, T2
```

## 算术乘法
乘法太复杂：  
```asm
// The following macros are used to implement the ppc64le
// equivalent function from the corresponding s390x
// instruction for vector multiply high, low, and add,
// since there aren't exact equivalent instructions.
// The corresponding s390x instructions appear in the
// comments.
// Implementation for big endian would have to be
// investigated, I think it would be different.
//
//
// Vector multiply word
//
//	VMLF  x0, x1, out_low
//	VMLHF x0, x1, out_hi
#define VMULT(x1, x2, out_low, out_hi) \
	VMULEUW x1, x2, TMP1; \
	VMULOUW x1, x2, TMP2; \
	VMRGEW TMP1, TMP2, out_hi; \
	VMRGOW TMP1, TMP2, out_low

//
// Vector multiply add word
//
//	VMALF  x0, x1, y, out_low
//	VMALHF x0, x1, y, out_hi
#define VMULT_ADD(x1, x2, y, one, out_low, out_hi) \
	VMULEUW  y, one, TMP2; \
	VMULOUW  y, one, TMP1; \
	VMULEUW  x1, x2, out_low; \
	VMULOUW  x1, x2, out_hi; \
	VADDUDM  TMP2, out_low, TMP2; \
	VADDUDM  TMP1, out_hi, TMP1; \
	VMRGOW   TMP2, TMP1, out_low; \
	VMRGEW   TMP2, TMP1, out_hi
```

## 向量数据加载
### 填充
- **VSPLTISB** "Vector Splat Immediate Signed Byte". This instruction is used to fill a vector register with a specified 8-bit signed integer.填充立即数到目标向量寄存器。
- **VSPLTB** "Vector Splat Byte". This instruction is used to replicate a specified byte across all elements of a vector register.从源向量寄存器中取指定位置的字节，填充到目标向量寄存器。
- **VSPLTISW** "Vector Splat Immediate Signed Word". This instruction is used to fill a vector register with a specified 16-bit signed integer.
- **VSPLTW** "Vector Splat Word". This instruction is used to replicate a specified word (32-bit element) across all elements of a vector register.

### 从内存加载(Load)数据
- **LVX** "Load Vector Indexed". This instruction is used to load a vector from memory into a vector register. The **LVX** instructions on ppc64 require 16 byte alignment of the data. To avoid that requirement, data is loaded using **LXVD2X** with **VPERM** to reorder bytes correctly.
- **LXVDSX** "Load VSR Vector Doubleword and Splat Indexed". This instruction is used to load a doubleword (64-bit element) from memory into a vector register.从指定内存位置加载64位数据，将其存储到目标向量寄存器的lower half（byte index from 0-7), 并将相同值复制到higher half (byte index from 8-16)。
- **LVXD2X** "Load Vector Doubleword 2 Indexed". This instruction is used to load two consecutive doublewords (64-bit elements) from memory into a vector register. 加载两个连续的64位数到目标向量寄存器。
- **LXVW4X** "Load Vector Word Indexed". It loads a vector of 4 words (16 bytes total, as each word is 4 bytes) from memory into a vector register. 

### 示例（PPC64LE）
用**LVXD2X**加载两个连续64位整数：
```asm
DATA ·mask+0x00(SB)/8, $0x0f0e0d0c0b0a0908 // Permute for vector doubleword endian swap
DATA ·mask+0x08(SB)/8, $0x0706050403020100
GLOBL ·mask(SB), RODATA, $16

MOVD	$·mask(SB), R4
LVXD2X  (R4), V0
```
那V[0] = 0x0f0e0d0c, V[1] = 0x0b0a0908, V[2] = 0x07060504, V[3] = 0x03020100

用**LVX**加载两个连续64位整数： 
```asm
DATA ·mask+0x00(SB)/8, $0x0f0e0d0c0b0a0908 // Permute for vector doubleword endian swap
DATA ·mask+0x08(SB)/8, $0x0706050403020100
GLOBL ·mask(SB), RODATA, $16

MOVD	$·mask(SB), R4
LVX  (R4), V0
```
那V[2] = 0x0f0e0d0c, V[3] = 0x0b0a0908, V[0] = 0x07060504, V[1] = 0x03020100


用**LVXD2X**加载四个32位整数：  
假设四个连续32位整数为：[0x0f0e0d0c, 0x0b0a0908, 0x07060504, 0x03020100]  
则V[0] = 0x0b0a0908, V[1] = 0x0f0e0d0c, V[2] = 0x03020100, V[3] = 0x07060504


用**LVX**加载四个32位整数：  
假设四个连续32位整数为：[0x0f0e0d0c, 0x0b0a0908, 0x07060504, 0x03020100]  
则V[0] = 0x03020100, V[1] = 0x07060504, V[2] = 0x0b0a0908, V[3] = 0x0f0e0d0c

## 存储向量寄存器中的数据到内存
- **STVX** "Store Vector Indexed". This instruction is used to store a vector from a vector register into memory.The **STVX** instructions on ppc64 require 16 byte alignment of the data. To avoid that requirement, data is stored using **STXVD2X** with **VPERM** to reorder bytes correctly.
- **STXVD2X** "Store Vector Doubleword 2 Indexed". This instruction is used to store two consecutive doublewords (64-bit elements) from a vector register into memory. 
- **STXVW4X** "Store Vector Word Indexed". It stores a vector of 4 words (16 bytes total, as each word is 4 bytes) from a vector register to memory. 

## 判断相等
- **VCMPEQUD** "Vector Compare Equal Unsigned Doubleword". This instruction is used to compare the corresponding doublewords (64-bit elements) in two vector registers for equality. The instruction compares the doublewords in the source registers for equality. If the doublewords are equal, the corresponding element in the result is set to all ones; otherwise, it is set to all zeros.
- **VCMPEQUDCC** "Vector Compare Equal Unsigned Doubleword and Conditionally Clear". This instruction is used to compare two vector registers for equality on a doubleword (64-bit) basis. The instruction compares the doublewords in the source registers for equality. If the doublewords are equal, the corresponding element in the result is set to all ones; otherwise, it is set to all zeros. The result of the comparison is stored in the condition register field CR6. If the comparison result is true (all ones), the instruction also clears the condition register field CR6.

## 其它
- **VSLDOI** "Vector Shift Left Double by Octet Immediate". This instruction is used to shift the contents of a vector register left by a specified number of octets (8-bit bytes).
- **XXPERMDI** "Vector Permute Doubleword Immediate". This instruction is used to permute (rearrange) the doublewords (64-bit elements) in a vector register based on an immediate value.
- **VPERM** "Vector Permute". This instruction is used to permute (rearrange) the bytes in two vector registers based on a permutation vector.


# 典型的ppc64及ppc64le

The typical CPUs for ppc64 (PowerPC 64-bit Big Endian) and ppc64le (PowerPC 64-bit Little Endian) are IBM's POWER series of processors.

For **ppc64**, the IBM POWER5, POWER6, POWER7, and POWER8 processors are commonly used. These processors are often found in high-performance computing environments, enterprise servers, and similar applications.

For **ppc64le**, the IBM POWER8 and POWER9 processors are typically used. The switch to little-endian mode in these processors was made to improve compatibility with software written for x86_64, which also uses little-endian byte order. These processors are used in a variety of applications, from supercomputers to servers for cloud and data analytics workloads.

# AltiVec & VSX
VSX (Vector-Scalar Extension) and AltiVec (also known as VMX - Vector Multimedia Extension) are both vector processing extensions to the PowerPC architecture, but they have different features and capabilities.

### AltiVec (VMX)
- **Introduction**: AltiVec was introduced by Motorola (now NXP) and IBM in the late 1990s.
- **Registers**: AltiVec provides 32 vector registers, each 128 bits wide.
- **Data Types**: AltiVec supports operations on various data types, including 8-bit, 16-bit, and 32-bit integers, as well as single-precision floating-point numbers.
- **Instruction Set**: AltiVec includes a wide range of instructions for arithmetic, logical, permute, and data movement operations.
- **Usage**: AltiVec is commonly used in multimedia, signal processing, and other applications that benefit from SIMD (Single Instruction, Multiple Data) parallelism.

### VSX (Vector-Scalar Extension)
- **Introduction**: VSX was introduced by IBM in the PowerISA 2.06 specification, starting with the POWER7 processor.
- **Registers**: VSX extends the existing floating-point registers (FPRs) and vector registers (VRs) to create a unified set of 64 registers, each 128 bits wide. The first 32 registers overlap with the FPRs, and the second 32 registers overlap with the VRs.
- **Data Types**: VSX supports operations on a wider range of data types, including 8-bit, 16-bit, 32-bit, and 64-bit integers, as well as single-precision and double-precision floating-point numbers.
- **Instruction Set**: VSX includes an expanded set of instructions that build on the capabilities of AltiVec, adding more advanced arithmetic, logical, and data movement operations.
- **Usage**: VSX is designed to enhance the performance of scientific computing, cryptography, and other applications that require high-performance vector and scalar processing.

### Key Differences
1. **Registers**: AltiVec has 32 dedicated vector registers, while VSX extends the existing FPRs and VRs to create a unified set of 64 registers.
2. **Data Types**: VSX supports a broader range of data types, including 64-bit integers and double-precision floating-point numbers, which are not supported by AltiVec.
3. **Instruction Set**: VSX includes more advanced instructions compared to AltiVec, providing greater flexibility and performance for certain applications.
4. **Compatibility**: VSX is backward compatible with AltiVec, meaning that code written for AltiVec can run on processors with VSX support, but the reverse is not necessarily true.

In summary, VSX is a more advanced and flexible extension compared to AltiVec, offering enhanced capabilities for high-performance computing applications.

# what's the difference between function definition in golang asm with funcname<>(SB), funcname(SB) and ·funcname(SB)?
In Go assembly, the naming conventions for function definitions are as follows:

1. funcname(SB): This is a global function named funcname. The (SB) suffix refers to the static base pointer, which is used to reference global symbols. This function can be called from anywhere in the program.

1. funcname<>(SB): This is a file-local function named funcname. The <> makes the function local to the file it's defined in. Other files in the same package cannot call this function directly.

1. ·funcname(SB): This is a special notation used in the Plan 9 assembly syntax that Go uses. The · prefix denotes a global symbol. This function can be called from anywhere in the program. It's essentially the same as funcname(SB).


In Go assembly, the `·` symbol is used to denote a global symbol. When you define a global symbol like `·mask`, it's expected to be unique in the entire program. If you try to define `·mask` more than once, you'll get a duplicate symbol definition error.

On the other hand, `mask<>` is a local symbol. Local symbols are only visible within the file they are defined in. You can have a `mask<>` symbol in each assembly file in your program, and they won't conflict with each other because they are not visible outside their own files.

So, the difference comes from the scope of the symbols. Global symbols like ·mask are visible throughout the entire program and must be unique. Local symbols like `mask<>` are only visible within their own file and can be defined in each file without causing conflicts.

# gmsm 中的 ppc64x 实现

以下内容总结自 gmsm 项目 `internal/` 下的实际 ppc64x 汇编实现，作为今后实现其它功能时的参考。实现清单：

| 模块 | 文件 | 核心技术 |
| --- | --- | --- |
| bigmod | `bigmod/nat_ppc64x.s` | 标量 64 位乘加：MULLD/MULHDU + ADDC/ADDZE |
| SM2 | `sm2ec/p256_asm_ppc64le.s` | 256 位 Montgomery 乘法（VMULT 宏）、VSEL 常量时间选择、完整点加/倍点 |
| SM3 | `sm3/sm3block_ppc64x.s`、`sm3/sm3blocks_ppc64x.s` | 标量轮函数 + 4 块并行向量实现 |
| SM4 | `sm4/asm_ppc64x.s`、`sm4/aesni_macros_ppc64x.s` | VSBOX 仿射变换 S-box、4/8 块并行、密钥扩展同时生成 enc/dec |
| SM4-GCM | `sm4/gcm_ppc64x.s` | VPMSUMD GHASH（源自 CRYPTOGAMS ghashp8-ppc.pl） |
| SM9 | `sm9/bn256/gfp_ppc64x.s`、`sm9/bn256/select_ppc64x.s` | 256 位域乘/域加、常量时间选择 |
| ZUC | `zuc/asm_ppc64x.s`、`zuc/eia_asm_ppc64x.s` | VSBOX S1、VPERM 位切片 S0、标量 LFSR |
| XTS | `cipher/xts/xts_ppc64x.s` | GF(2^128) tweak 加倍（VSRAB/VSL + 多项式归约） |

## 条件编译与构建标签

- 文件头：`//go:build (ppc64 || ppc64le) && !purego`；
- 字节序分支：`#ifdef GOARCH_ppc64le` —— 小端需要额外的字节交换，大端不需要；
- 处理器代际分支：`#ifdef GOPPC64_power9` —— POWER9 及以上可用 `VMULUWM` 直接算出 32x32 乘积的低 32 位（见下文 VMULT 宏）。

## 32x32→64 位向量乘法：VMULT / VMULT_ADD 宏

s390x 有原生的 `VMLF`/`VMLHF`/`VMALF`/`VMALHF`（按 32 位 lane 乘低/乘高/乘加低/乘加高），ppc64x 没有对应的单一指令，需要用宏拼出来：

```asm
// VMULT: out_hi:out_low = x1 * x2（按 32 位 lane）
// VMULEUW/VMULOUW 输出交错布局：偶数 lane 乘积、奇数 lane 乘积
#define VMULT(x1, x2, out_low, out_hi) \
	VMULEUW x1, x2, TMP1; \
	VMULOUW x1, x2, TMP2; \
	VMRGEW TMP1, TMP2, out_hi; \
	VMRGOW TMP1, TMP2, out_low

// POWER9+ 优化：VMULUWM 直接给出每 lane 低 32 位，省掉 VMRGOW
#ifdef GOPPC64_power9
#define VMULT(x1, x2, out_low, out_hi) \
	VMULEUW x1, x2, TMP1; \
	VMULOUW x1, x2, TMP2; \
	VMRGEW  TMP1, TMP2, out_hi; \
	VMULUWM x1, x2, out_low
#endif
```

注意：`VMULT_ADD`（对应 s390x 的 `VMALF`）里 **不能**用 `VMULUWM` 优化——因为 out_low 是 `(x1×x2 + y×one)` 的低 32 位，而 `VADDUDM` 作用在交错的 `VMULOUW` 布局上，`VMRGOW` 仍然必需。这是把 s390x 代码移植到 ppc64x 时最容易踩的坑。

## 常量时间选择：VSEL

ppc64x 的 SM2 实现大量使用 `VSEL`（47 处）实现常量时间操作：

- `p256NegCond`：按条件取负（P - v 掩码选择）；
- `p256MovCond`：按条件整体搬运点；
- `p256Select` / `p256SelectAffine`：从预计算表中常量时间选点，循环 `COUNT` 从 1 到 `LIMIT`，每轮 `VSEL` 覆盖目标寄存器，不依赖分支。

## 字节序与寄存器映射

- **小端加载/存储**：`LXVW4X`/`STXVW4X` 在 ppc64le 上需要配合 `VPERM` 做字内字节交换。惯用做法是把交换掩码封装成宏：

```asm
#define PPC64X_LXVW4X(RA,RB,VT) \
	LXVW4X	(RA+RB), VT; \
	VPERM	VT, VT, ESPERMW, VT
```

掩码 `ESPERMW` 可以用 `LVSL (R0)(R0)` + `VSPLTISB $7` + `VXOR` 现场构造（见 gcm_ppc64x.s 的 LEMASK），也可以放在 RODATA 常量池。

- **`XXPERMDI $2`**：交换两个 doubleword，用于 64 位粒度的字节序调整；
- **V 寄存器与 VSX 寄存器的映射**：`Vn` 对应 `VS(n+32)`。某些指令（如 `XXPERMDI`）只接受 VSX 编号，需要 `#define VXL VS32` 这类别名；
- **GPR ↔ VR 桥接**：ZUC 实现用 `MTVSRD`/`MFVSRD` 在通用寄存器和向量寄存器之间搬运 64 位值（标量 LFSR + 向量 S-box 混合架构）。

## SM4 / ZUC 的 S-box：VSBOX + 仿射变换

SM4 S-box 与 ZUC S1 都通过“仿射变换 ∘ SHA-256 S-box ∘ 仿射变换”实现（与 [SM4-with-AESENCLAST](SM4-with-AESENCLAST) 同一思路）：

```asm
#define SM4_SBOX(x)          \
	VPERMXOR M1H, M1L, x, x; \
	VSBOX x, x;              \
	VPERMXOR M2H, M2L, x, x
```

- `VSBOX` 是 POWER10 的 Vector SHA-2 S-Box 指令；
- `VPERMXOR M1H, M1L, x, x` 相当于 `(x AND M1L) XOR ((~x) AND M1H)`，一条指令完成按位仿射常数选择；
- ZUC 的 S0 没有 VSBOX 可用，用 nibble 分解 + 三张 `VPERM` 表（P1/P2/P3）实现 GFNI 风格的位切片；
- 线性层 L1/L2 用 `VRLW` 循环移位实现，移位量用 `VSPLTISW` 灌入——注意 `VSPLTISW` 只有 5 位立即数，n 大于 15 时要拆成多次旋转。

## 多块并行的转置

SM4（4/8 块）和 SM3（4 块）都把多个消息块按“lane = 块号”转置后再并行处理，转置用 `VMRGEW`/`VMRGOW` + `XXPERMDI` 组合：

```asm
#define TRANSPOSE_MATRIX(T0, T1, T2, T3) \
	VMRGEW T1, T0, TMP0; \
	VMRGEW T3, T2, TMP1; \
	VMRGOW T1, T0, TMP2; \
	VMRGOW T3, T2, TMP3; \
	XXPERMDI TMP1, TMP0, $0, T0; \
	XXPERMDI TMP1, TMP0, $3, T2; \
	XXPERMDI TMP3, TMP2, $0, T1; \
	XXPERMDI TMP3, TMP2, $3, T3
```

配套技巧：

- SM4 轮函数用 `VSPLTW $i` 从轮密钥向量中取第 i 个字，4 块版本每轮做 2 次轮函数（8 块 × 4 轮一组）；
- 轮密钥窗口用 `VSLDOI $4` 整体左移一个字实现滑动（密钥扩展里 `VSLDOI $4, V4, V4, V4` 同理）；
- SM4 密钥扩展一次循环同时生成 enc 和 dec 两个方向的轮密钥（dec 侧指针反向步进 + `VPERM` 字序反转）。

## SM3：4 块并行

`sm3blocks_ppc64x.s` 的 `blockMultBy4` 把 4 个消息块的 8 个状态字各放一个向量寄存器（每个 lane 对应一个块）：

- 消息扩展 `MESSAGE_SCHEDULE` 每次算 4 块各自的 W，用 `loadWordByIndex`（`LXVW4X`）从缓存的 W 数组按索引重取；
- `PROLD` 宏（`VSPLTISW $n` + `VRLW`）实现向量循环移位；
- 轮函数完全展开：0-11 轮与 16-63 轮分别成宏，12-15 轮先扩展再轮；
- 对比：s390x 有 `VERLLF` 立即数旋转，一条指令即可，ppc64x 需要两条。

## GHASH（SM4-GCM）

`gcm_ppc64x.s` 移植自 CRYPTOGAMS 的 ghashp8-ppc.pl：

- `VPMSUMD` 是 64 位 lane 的无进位乘法；一个 128 位域乘拆成 XL/XM/XH 三段（Karatsuba），再用两阶段归约（`VPMSUMD XL, XC2` 两次）约掉高 64 位；
- 多项式常数 0xc2...01 不是从常量池加载，而是用 `VSPLTISB` + `VADDUBM` + `VOR` + `VSLDOI` 现场构造（避免常量池加载对齐问题）；
- “twisted H”：H 左移一位并与 0xc2 归约位异或，后续归约可以少处理最高位；
- 预计算乘积表存 H^1..H^4 的 (lo, mid, hi)，输入超过 64 字节走 4 块并行路径；
- 小端用 LEMASK（`LVSL` 构造）在进出时各做一次 `VPERM`。

## bigmod 标量乘加

`nat_ppc64x.s` 的 `addMulVVW` 是教科书式的 64 位乘加链：

```asm
MULLD	R5, R14, R10	// x[i]*y 低 64 位
MULHDU	R5, R14, R11	// 高 64 位（unsigned）
ADDC	R15, R10		// 加 z[i]，置 XER CA
ADDZE	R11			// 进位并入高位
ADDC	R9, R10			// 加累计进位 c
ADDZE	R15, R9			// 新的 c
```

- 每次循环展开 4 个 limb；`PCALIGN $16` 对齐循环入口；`CTR` + `BDNZ` 计数循环；
- 入口按 256/1024/1536/2048 位分别设置展开系数，共用一个 `<>` 本地函数。

## 杂项惯用法

- **向量寄存器复制没有专用指令**，惯用 `VOR a, a, tmp` 当 MOV 用（SM3/SM4/ZUC 代码中大量出现）；
- `VSLDOI $n` 是字节粒度的向量拼接/移位，充当“跨 lane 移动”的主力；
- ZUC 的 `SHLDL` 宏（`SLW`+`SRW`+`OR`）弥补 Go 汇编器缺失的指令；
- `LXVDSX` 把 64 位数加载并复制到向量的高低两半；
- `NOSPLIT`（叶子函数免栈检查）、`NOPTR+RODATA`（GLOBL 不含指针）是常规配置。
