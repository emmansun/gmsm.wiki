# Reference
- https://go.dev/doc/asm

IBM z/Architecture, a.k.a. s390x[¶](https://go.dev/doc/asm#s390x)
The registers R10 and R11 are reserved. The assembler uses them to hold temporary values when assembling some instructions.

R13 points to the g (goroutine) structure. This register must be referred to as g; the name R13 is not recognized.

R15 points to the stack frame and should typically only be accessed using the virtual registers SP and FP.

Load- and store-multiple instructions operate on a range of registers. The range of registers is specified by a start register and an end register. For example, LMG (R9), R5, R7 would load R5, R6 and R7 with the 64-bit values at 0(R9), 8(R9) and 16(R9) respectively.

Storage-and-storage instructions such as MVC and XC are written with the length as the first argument. For example, `XC $8, (R9), (R9)` would clear eight bytes at the address specified in R9.

If a vector instruction takes a length or an index as an argument then it will be the first argument. For example, `VLEIF $1, $16, V2` will load the value sixteen into index one of V2. Care should be taken when using vector instructions to ensure that they are available at runtime. To use vector instructions a machine must have both the vector facility (bit 129 in the facility list) and kernel support. Without kernel support a vector instruction will have no effect (it will be equivalent to a NOP instruction).

Addressing modes:

(R5)(R6*1): The location at R5 plus R6. It is a scaled mode as on the x86, but the only scale allowed is 1.

- https://golang.google.cn/cmd/internal/obj/s390x/


# 向量指令
## Reference
- https://github.com/golang/go/blob/master/src/cmd/internal/obj/s390x/vector.go

## Element Size
- **B** - This stands for Byte and represents multiple 8-bit values in a 128-bit vector.
- **H** - This stands for Halfword and represents multiple 16-bit values in a 128-bit vector.
- **F** - This stands for Fullword and represents multiple 32-bit values in a 128-bit vector.
- **G** - This stands for Doubleword and represents multiple 64-bit values in a 128-bit vector.
- **Q** - This stands for Quadword and represents a single 128-bit value in a 128-bit vector.

(以上解释来自Copilot) 

## 算术加减、乘法
- VA - Vector Add. 无符号整数加法。
- VAC - Vector Add With Carry. 带进位无符号整数加法；相当于3个数加法。
- VACC - Vector Add Compute Carry. 无符号整数加法，计算进位。只有进位结果。
- VACCC - Vector Add With Carry Compute Carry. 带进位无符号整数加法，计算进位。相当于3个数加法，只有进位结果。
- VS - Vector Substract. 无符号整数减法。
- VSBCBI - Vector Substract With Borrow Compute Borrow Indication. 带借位计算借位。
- VSBI - Vector Substract With Borrow Indicator. 带借位减法。
- VSCBI - Vector Substract Compute Borrow Indication. 计算借位。

所以，两个数相加要同时使用多个指令。下面示例演示 T2||T1||T0 = T1||T0 + RED2||RED1。
```asm
	VACCQ  T0, RED1, CAR1
	VAQ    T0, RED1, T0
	VACCCQ T1, RED2, CAR1, CAR2
	VACQ   T1, RED2, CAR1, T1
	VAQ    T2, CAR2, T2
```

下面示例演示 T2||TT1||TT0 = T2||T1||T0 - ZERO||PH||PL。
```asm
	VSCBIQ  PL, T0, CAR1
	VSQ     PL, T0, TT0
	VSBCBIQ T1, PH, CAR1, CAR2
	VSBIQ   T1, PH, CAR1, TT1
	VSBIQ   T2, ZER, CAR2, T2
```

乘法更复杂。  
- VML - Vector Multiply Low.
- VMH - Vector Multiply High.[Reference](https://www.ibm.com/docs/en/cloud-paks/z-modernization-stack/2023.4?topic=arithmetic-vec-mulh-vector-multiply-high)
- VMLH - Vector Multiply Logical High.[Reference](https://www.ibm.com/docs/en/cloud-paks/z-modernization-stack/2023.4?topic=arithmetic-vec-mulh-vector-multiply-high)
- VMAL - Vector Multiply and Add Low. [Reference](https://www.ibm.com/docs/en/cloud-paks/z-modernization-stack/2023.4?topic=arithmetic-vec-mladd-vector-multiply-add-low)
- VMAH - Vector Multiply and Add High. [Reference](https://www.ibm.com/docs/en/cloud-paks/z-modernization-stack/2023.4?topic=arithmetic-vec-mhadd-vector-multiply-add-high)
- VMALH - Vector Multiply and Add Logical High. [Reference](https://www.ibm.com/docs/en/cloud-paks/z-modernization-stack/2023.4?topic=arithmetic-vec-mhadd-vector-multiply-add-high)

The main difference between **VMALH** and **VMAH** (same as **VMH** and **VMLH** ) is how they handle the sign of the operands:

- **VMALH** treats the operands as unsigned integers. This means it performs a logical multiplication and addition, which does not take the sign of the operands into account.

- **VMAH** treats the operands as signed integers. This means it performs an arithmetic multiplication and addition, which does take the sign of the operands into account.

In other words, VMALH is used for unsigned integer operations, while VMAH is used for signed integer operations. The choice between the two depends on whether the data you're working with is signed or unsigned.

# SM2 S390X汇编优化

https://github.com/emmansun/gmsm/blob/main/internal/sm2ec/p256_asm_s390x.s

没想到，s390x的普通寄存器竟然比AMD64架构还少！s390x 只有 R0-R15 共 16 个通用寄存器（R10/R11 被汇编器保留、R13 是 g、R15 是 SP，实际可用更少），所以其汇编实现广泛采用向量寄存器来弥补。该实现移植自 Go 标准库 crypto/ecdh/internal/nistec 的 NIST P-256 s390x 汇编，是 gmsm 中最完整的 s390x 优化。

# gmsm 中的 s390x 实现

以下内容总结自 gmsm 项目 `internal/` 下的实际 s390x 汇编实现，作为今后实现其它功能时的参考。实现清单：

| 模块 | 文件 | 核心技术 |
| --- | --- | --- |
| bigmod | `bigmod/nat_s390x.s` | 标量 MLGR（128 位乘）+ 向量 VACQ/VACCCQ 进位链混合实现 |
| SM2 | `sm2ec/p256_asm_s390x.s` | 移植自 Go 的 NIST P-256 s390x 实现：VMLF/VMALF 域乘、VSEL 常量时间选择 |
| SM3（单块） | `sm3/sm3block_s390x.s` | 标量轮函数（GPR 上 RLL 移位）+ 向量消息扩展 |
| SM3（4 块并行） | `sm3/sm3blocks_s390x.s` | blockMultBy4、VERLLF 立即数旋转、VMRHF/VMRLF + VPDI 转置 |
| XTS | `cipher/xts/xts_s390x.s` | GF(2^128) tweak 加倍（VESRAF/VREPF 符号广播 + 多项式归约） |

注意：gmsm 中 **SM4 和 ZUC 没有 s390x 汇编实现**（ppc64x 则两者都有）。

## 条件编译与构建标签

- 文件头：`//go:build !purego`；
- s390x 只有大端模式，没有 ppc64x 那样的 `GOARCH_ppc64le` / `GOPPC64_power9` 宏分支，代码只有一份；
- 但 s390x 是**大端机器上跑小端布局的数据**（Go 的大整数 limb 按小端存放在内存里），所以从内存 `VLM`/`VL` 装载后几乎都要先 `VPDI $4` 做字节序交换——这是 s390x 代码区别于其它架构最显著的惯用法；
- 运行时向量指令是否可用取决于 vector facility（bit 129）和内核支持（见本文开头）。

## bigmod：标量 MLGR 与向量混合实现

`bigmod/nat_s390x.s` 的 `addMulVVW256/1024/1536/2048` 只有一行：装载 limb 数量到 R4，然后 `JMP` 到共享的 `addMulVVWy` 代码体——这是 Go 汇编里复用代码体的常用技巧。共享代码体用 `NOFRAME|NOSPLIT` 声明（它自己不建立栈帧）。

核心套路是**标量乘法 + 向量累加**：

```asm
// R5 = 乘数 y（limb），R0:R1 = MLGR 结果的偶奇寄存器对
MOVD   0(R3), R1        // x[i]
MLGR   R5, R0           // R0:R1 = y * x[i]（128 位积，占偶奇寄存器对）
ADDC   R0, R7           // 低 64 位 + 上一轮进位
MOVD   $0, R0
ADDE   R0, R6           // 高 64 位 + 进位扩展（标量进位链：ADDC/ADDE）
VLVGG  $1, R7, V4       // 把标量积注入向量寄存器的高 64 位 lane
VAQ    V2, V4, V2       // 与向量累加器相加
VSTEG  $1, V2, 0(R2)    // 存回结果
```

主循环则完全向量化，两路 64 位并行累加：

```asm
VACQ   V6, V1, V0, V5    // sum + product + carry
VACCCQ V6, V1, V0, V0    // 计算新进位
VACQ   V5, V7, V2, V3
VACCCQ V5, V7, V2, V2
VPDI   $4, V3, V3, V3    // 结果字节序换回小端再存储
VST    V3, 16(R4)(R2)
VLVGP  R0, R1, V6        // 两个 GPR 拼成一个 VR（R0 进低 lane，R1 进高 lane）
...
VAG    V0, V2, V2        // 两路累加器水平相加
VLGVG  $1, V2, R2        // 取出最终进位
ADDC   R6, R2            // 加上残留的标量进位
```

要点：

- **MLGR 的结果只能落在偶奇寄存器对**（如 R0:R1、R6:R7、R8:R9），这直接决定了整个函数的寄存器分配方案；
- 尾部处理：`SRD $2` 算出 4-limb 组数，`TMLL R4, $1` / `TMLL R4, $2` 配合 `BRC $7`/`BRC $8` 按 limb 数量 mod 4 分派到标量版本（1/2/3 个 limb 时）；
- `BRCTG R10, L_top` 是计数循环（递减 R10 并在非零时跳转），对应 ppc64x 的 CTR+BDNZ；
- `LAY (R2)(R3*1), R5` 是地址算术（不访问内存的 LA 长格式）。

## SM2：移植自 Go 的 NIST P-256 s390x

s390x 有原生按 32 位 lane 的乘法指令，**不需要像 ppc64x 那样用宏拼 VMULT/VMULT_ADD**：

- `VMLF`/`VMLHF`：每 lane 32x32 乘法取低/取高；
- `VMALF`/`VMALHF`：乘加（mul + add）取低/取高，Montgomery 乘法的核心；
- 标量注入用 `VLEF $3, 0(R4), K0`（把内存中的 32 位值 splat 到指定 lane，如 p256OrdMul 里的 k0 常数）；
- 加载/存储后统一做 `VPDI $4`（见上节）。p256BigToLittle 就是两行 `VPDI $4` 的活。

常量时间部分与 ppc64x 思路相同，但掩码构造方式不同：

```asm
VLREPG cond+8(FP), SEL1    // 装载 cond（8 字节）并复制到两个 doubleword lane
VZERO  ZER
VCEQG  SEL1, ZER, SEL1     // 与 0 比较：cond == 0 则全 0，否则全 1，得到掩码
VSEL   T0, TT0, SEL1, T0   // 按掩码选择
```

- `p256NegCond` / `p256MovCond` / `p256Select` / `p256SelectAffine` 全部基于上述 `VCEQG + VSEL`；
- `p256Select` 从预计算表选点：`VLREPB idx+(16+7)(FP), IDX` 装载索引，`COUNT` 从 1 循环到 `LIMIT`，每轮 `VSEL` 无条件覆盖目标寄存器；
- `p256SubInternal`/`p256AddInternal`/`p256HalfInternal` 宏把本文前述 **VSCBIQ/VSBIQ 减法链、VACCQ/VAQ 加法链**与 `VSEL` 组合起来，实现模 P 的条件加减（半约减 p256HalfInternal 用 `VSBIQ ZER, ZER, X0` 判断奇偶）。

## SM3：标量轮函数 + 向量消息扩展

`sm3block_s390x.s`（单块）是混合架构：

- 8 个状态字 a-h 放在 **通用寄存器 R1-R8**，轮函数用 GPR 上的 `RLL $n`（rotate left long）做循环移位，`SS12`/`P0` 宏、`DO_ROUND_N_0/1` 宏全部展开；
- 消息扩展放在**向量寄存器**（XWORD0-XWORD3 = V0-V3）上做：

```asm
VSLDB $12, XWORD0, XWORD1, XTMP0  // 跨寄存器按字节滑动，取 W[-13]
PROLD(XTMP0, XTMP1, 7)            // VERLLF $7, XTMP0, XTMP1（立即数循环移位）
VX    XTMP0, XTMP1, XTMP0
...
```

`VSLDB $n` 按字节在两个向量寄存器间拼接滑动，是实现“W[i-16]、W[i-13]、W[i-9]”这类窗口取数的利器（ppc64x 的对应物是 `VSLDOI`）。

`sm3blocks_s390x.s`（4 块并行）则完全向量化：

```asm
#define TRANSPOSE_MATRIX(T0, T1, T2, T3, TMP0, TMP1, TMP2, TMP3) \
	VMRHF T0, T1, TMP0;     \
	VMRHF T2, T3, TMP1;     \
	VMRLF T0, T1, TMP2;     \
	VMRLF T2, T3, TMP3;     \
	VPDI $0x2, TMP0, TMP1, T0; \
	VPDI $0x7, TMP0, TMP1, T1; \
	VPDI $0x2, TMP2, TMP3, T2; \
	VPDI $0x7, TMP2, TMP3, T3
```

对比 ppc64x 的转置（`VMRGEW`/`VMRGOW` + `XXPERMDI $0/$3`）：s390x 用 `VMRHF`（halfword 合并）+ `VMRLF`（fullword 合并）+ `VPDI $2/$7`，两种架构都遵循“两次合并 + 一次双字交换”的三段式套路。`prepare4Words` 宏用 `(srcPtr2)(srcPtrPtr*1)` 缩放寻址一次装载 4 个消息指针，转置后 `VSTM` 存入 W 缓存。

## XTS tweak 加倍

`cipher/xts/xts_s390x.s` 的 `mul2` 同时支持 SM4-XEX（XTS，GF(2^128)，多项式 0x87）和 SM4-GB（GB/T 标准变体，多项式 0xe1）两种模式：

```asm
// 源码中为 #define doubleTweak(B0, BSWAP, POLY, T0, T1) 宏，此处展开为指令序列：
VPERM  B0, B0, BSWAP, B0  // BE -> LE
VESRAF $31, B0, T0        // 取最高字符号位（算术右移 31）
VREPF  $0, T0, T0         // 符号位广播到所有 lane
VN     POLY, T0, T0       // 与 0x87 相与：只有移出的最高位参与归约
VREPIB $1, T1
VSL    T1, B0, T1         // 左移 1 位
VX     T1, T0, B0
VPERM  B0, B0, BSWAP, B0  // LE -> BE，存回
```

- **多项式构造**：`VZERO POLY` + `VLEIB $15, $0x87, POLY`（XEX）或 `VLEIB $0, $0xe1, POLY`（GB）——`VLEIB` 可以往任意字节位置插立即数，非常灵活；
- **符号位广播**：`VESRAF $31`（算术右移 31 位）+ `VREPF $0`（复制 lane 0）组合是 s390x 特有的惯用法，ppc64x 用 `VSPLTB $0` + `VSPLTISB $7` + `VSRAB` + `VAND` 组合实现同样效果；
- GB 变体用 `VESLF $31` + `VESRAF $31` + `VREPF $3` + `VSRL`（右移代替左移，因为 GB 多项式在字节 0 位置）；
- `doubleTweaks` 批量版本：`AND $-16, R3` 对齐长度，`CMPBLT R2, R5, loop` 循环（s390x 的比较+跳转合并指令）。

## 指令对照表：s390x 与 ppc64x

| 功能 | s390x | ppc64x |
| --- | --- | --- |
| 32 位乘低 | `VMLF` | 宏 VMULT（VMULEUW+VMULOUW+VMRGEW+VMRGOW） |
| 32 位乘高 | `VMLHF` | 同上（out_hi 输出） |
| 32 位乘加低 | `VMALF` | 宏 VMULT_ADD |
| 64 位带进位加 | `VACQ` + `VACCCQ` | `VADDEUQM` + `VADDECUQ` |
| 64 位加/算进位 | `VAQ` + `VACCQ` | `VADDUQM` + `VADDCUQ` |
| 64 位带借位减 | `VSBIQ` + `VSBCBIQ` | `VSUBEUQM` + `VSUBECUQ` |
| 立即数循环移位（32 位） | `VERLLF $n, s, r` | `VSPLTISW $n` + `VRLW`（两步） |
| GPR → VR 注入 | `VLVGP R0, R1, V6` / `VLVGG $1, R7, V4` | `MTVSRD`（ZUC 中） |
| 双字交换 | `VPDI $4` | `XXPERMDI $2` |
| 跨寄存器字节滑动 | `VSLDB $n` | `VSLDOI $n` |
| 字节重排 LUT | `VPERM`（128 位控制向量） | `VPERM`（控制向量仅低 5 位有效） |
| 常量时间选择 | `VSEL`（掩码用 VCEQG 构造） | `VSEL`（掩码用 VCMPEQUD 构造） |
| GF(2^128) 符号广播 | `VESRAF $31` + `VREPF` | `VSRAB` + 移位组合 |
| 字节立即数插入 | `VLEIB $pos, $imm, V` | `VSPLTISB`（只能全 lane）+ 移位 |
| 计数循环 | `BRCTG` | CTR + `BDNZ` |
| 条件比较跳转 | `CMPBEQ`/`CMPBLT` | `CMP` + `BEQ`/`BLT` 分开 |
| 128 位标量乘 | `MLGR`（偶奇寄存器对） | `MULLD` + `MULHDU` |

## 杂项惯用法

- **比较并跳转合并**：s390x 的 `CMPBEQ`/`CMPBLT`/`BRC` 一条指令完成比较和分支，比 ppc64x 的 `CMP` + 条件分支更紧凑；
- **`MOVD $-24, R4` 这类负偏移**：bigmod 里用负偏移配合 `(R3)(R4)` 寻址，让主循环的偏移归零，减少指令长度；
- **VMRHG V2, V2, V2**：向量内两个 doubleword 互换（可用于 lane 交换）；
- 与 ppc64x 相同：常量池放 `<>` 局部符号 + `NOPTR+RODATA`，函数入口 `MOVD $sym<>+0x00(SB), Rx` 装载常量池地址；
- s390x 可用寄存器少（见上文），函数体往往把参数寄存器（R2-R6）就地复用为指针/计数器，而 ppc64x 可用寄存器多，可以为每个中间值单独分配寄存器。
