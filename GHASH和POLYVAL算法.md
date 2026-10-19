# GHASH 和 POLYVAL 算法

## 概述

GHASH 是 NIST SP 800-38D 中 GCM 的认证函数，POLYVAL 是 RFC 8452（AES-GCM-SIV）的认证函数。两者本质相同：把 16 字节块序列看成 $GF(2^{128})$ 上的多项式系数，做 Horner 求值。差别只有两处——域多项式和位序约定。

gmsm 的两个 amd64 优化实现：

- SM4-GCM：`internal/sm4/gcm_amd64.s`；
- AES-GCM-SIV 的 POLYVAL：`internal/cipher/gcmsiv/gcmsiv_amd64.s`。

这两个实现共用同一套 PCLMULQDQ 乘法核心。本文要说明的核心事实是：

> 这个乘法核心恰好就是 POLYVAL 定义的 dot 步函数（模 $f_P$ 乘法再乘 $x^{-128}$）；GHASH 则是通过一个 128 位反射映射 $\rho$ 把整个计算搬进这个世界完成的。

文中所有恒等式均已用逐指令 Python 建模验证（含 RFC 8452 的 worked example），见文末"验证"一节。本文是[无进位乘法和GHASH](无进位乘法和GHASH)的展开与证明补全。

## 位表示：同一条字节串的两种读法

设 16 字节块 $X$ 的传输序字节为 $s_0 s_1 \cdots s_{15}$。同一条字节串有两种自然的位表示：

**GHASH 约定（SP 800-38D）**。块按传输序记为 $x_0 x_1 \cdots x_{127}$，其中 $x_0$ 是 $s_0$ 的最高位。 $X$ 代表多项式

$$X^{\ast}(x) = x_0 + x_1 x + \cdots + x_{127} x^{127}$$

即传输序第 $i$ 个比特是 $x^i$ 的系数。若把字节串按大端解释成整数（记作 $\mathrm{BE}(X)$），则系数整数等于把 $\mathrm{BE}(X)$ 的 128 个比特整体倒序。本文记这个倒序为 $\rho$： $\rho(v)$ 表示把 $v$ 的第 $j$ 位放到第 $127-j$ 位（128 位整体倒序）。

于是 GHASH 的块元素是 $c(X) = \rho(\mathrm{BE}(X))$，GHASH 的密钥元素是 $K_G = c(H) = \rho(\mathrm{BE}(H))$。

**POLYVAL 约定（RFC 8452）**。第一个字节的最低位是 $x^0$ 的系数——也就是把字节串按小端解释成整数（记作 $\mathrm{LE}(X)$），这个整数本身就是多项式系数。

$\rho$ 连接两个世界： $\rho(\mathrm{LE}(X)) = \mathrm{BE}(X)$。在汇编里，PSHUFB BSWAP（16 字节反转）恰好完成这个变换：小端加载后的寄存器值是 $\mathrm{LE}(X)$，PSHUFB BSWAP 后是 $\mathrm{BE}(X) = \rho(\mathrm{LE}(X))$；对 GHASH 元素而言 $\rho(c(X)) = \mathrm{BE}(X)$ 也成立（ $\rho$ 自逆）。下文会看到：**BSWAP 后的寄存器值就是 GHASH 元素的 $\rho$ 像**。

## GHASH 与 POLYVAL 的定义

**GHASH**（SP 800-38D §7.1）：在 $GF(2^{128}) \cong GF(2)[x]/(f_G)$ 中按位序约定相乘，域多项式

$$f_G = x^{128} + x^7 + x^2 + x + 1$$

$$Y_0 = 0 , \qquad Y_i = (Y_{i-1} \oplus X_i^{\ast}) \cdot K_G \bmod f_G$$

**POLYVAL**（RFC 8452 §2）：在 $GF(2)[x]/(f_P)$ 中，域多项式

$$f_P = x^{128} + x^{127} + x^{126} + x^{121} + 1$$

$$S_0 = 0 , \qquad S_i = \mathrm{dot}(S_{i-1} \oplus X_i , H) , \qquad \mathrm{dot}(a, b) = a \cdot b \cdot x^{-128} \bmod f_P$$

其中块 $X_i$ 就是小端整数。RFC 8452 给出 $x^{-128} = x^{127} + x^{124} + x^{121} + x^{114} + 1 \pmod {f_P}$。

两者的结构完全一样，只差每步多乘的 $x^{-128}$ 和域多项式。下面先证明汇编里那个乘法核心就是 dot，再用一个引理说明 GHASH 如何免费搭上这趟车。

## 关键引理： $\rho$ 是扭曲的域同态

**引理 1**。对任意 $A, B \in GF(2)[x]/(f_G)$：

$$\rho(A \cdot B \bmod f_G) = \rho(A) \cdot \rho(B) \cdot x^{-127} \bmod f_P$$

**证明**。定义多项式反转 $\mathrm{rev}(a) = x^{127} a(1/x)$；对次数小于 128 的 $a$， $\mathrm{rev}(a)$ 的系数恰好是 $a$ 的系数倒序，即 $\mathrm{rev}(a) = \rho(a)$。反转有三条性质：

- 线性： $\mathrm{rev}(a + b) = \mathrm{rev}(a) + \mathrm{rev}(b)$；
- 乘法扭曲： $\mathrm{rev}(a) \cdot \mathrm{rev}(b) = x^{254} (ab)(1/x) = x^{127} \cdot \mathrm{rev}(ab)$；
- 保持域多项式： $x^{128} f_G(1/x) = 1 + x^{121} + x^{126} + x^{127} = f_P$，即 $f_P = \mathrm{rev}(f_G)$。

设 $A \cdot B = Q \cdot f_G + R$（ $\deg R \lt 128$）。对两边取 $\mathrm{rev}$ 并利用 $f_P = \mathrm{rev}(f_G)$：

$$\mathrm{rev}(A \cdot B) = \mathrm{rev}(Q) \cdot f_P + \mathrm{rev}(R)$$

故 $\mathrm{rev}(R) = \mathrm{rev}(A \cdot B) \bmod f_P = x^{-127} \cdot \mathrm{rev}(A) \cdot \mathrm{rev}(B) \bmod f_P$。 $\blacksquare$

这个 $x^{-127}$（而非 $x^{-128}$）的错位，就是 GHASH 密钥要多乘一个 $x$ 的全部原因，见下文。

## dot 的汇编实现：Karatsuba 加 Montgomery 式归约

### 归约多项式常量

gmsm 使用的两个 16 字节常量（Go 汇编 `DATA` 指令按小端存储，寄存器低四字在前）：

```asm
DATA gcmSIVPoly<>+0x00(SB)/8, $0x0000000000000001   # f_P 归约
DATA gcmSIVPoly<>+0x08(SB)/8, $0xc200000000000000
DATA gcmPoly<>+0x00(SB)/8,   $0x0000000000000000   # gcmsiv 的 x^-1 常量
DATA gcmPoly<>+0x08(SB)/8,   $0xe100000000000000
```

- $[1, \texttt{0xc2} \ldots 0]$：高四字字节 `0xc2`（二进制 `11000010`）落在寄存器第 127、126、121 位，低四字是第 0 位，所以这个常量恰是 $x^{128} \bmod f_P = x^{127} + x^{126} + x^{121} + 1$；
- $[0, \texttt{0xe1} \ldots 0]$： `0xe1`（二进制 `11100001`）落在第 127、126、125、120 位，恰是 $x^{-1} \bmod f_P = x^{127} + x^{126} + x^{125} + x^{120}$（两边乘 $x$ 都得到 $x^{128} \equiv x^{127} + x^{126} + x^{121} + 1$）。

### reduceRound：一次乘 $x^{-64}$

**引理 2**。 $x^{-64} \equiv x^{64} + x^{63} + x^{62} + x^{57} \pmod {f_P}$。

**证明**。右边乘 $x^{64}$ 得 $x^{128} + x^{127} + x^{126} + x^{121} \equiv 1 \pmod {f_P}$；左边乘 $x^{64}$ 得 1。 $\blacksquare$

汇编中的 `reduceRound` 宏：

```asm
#define reduceRound(X) \
	MOVOU POLY, T0;         \
	PCLMULQDQ $0x01, X, T0; \
	PSHUFD $78, X, X;       \
	PXOR T0, X
```

Go 汇编的 `PCLMULQDQ $imm, X, Y` 语义是 $X.\mathrm{q}(imm \gg 4) \cdot Y.\mathrm{q}(imm \wedge 1)$（源码注释 `B2 = T0[0] * POLY[1]` 亦印证），其中 $\mathrm{q}(i)$ 是第 $i$ 个 64 位半。记 $a = a_{lo} + a_{hi} x^{64}$，则

$$T = a_{lo} \cdot (x^{63} + x^{62} + x^{57}) , \qquad \mathrm{swap}(a) \oplus T = a_{hi} + a_{lo}(x^{64} + x^{63} + x^{62} + x^{57}) = a \cdot x^{-64}$$

即 **reduceRound 是一次精确的乘 $x^{-64}$**（随机 500 例验证）。

### 两次归约加折叠：除以 $x^{128}$

Karatsuba 把两个 128 位无进位乘法组成一个 256 位乘积 $P = P_{lo} + P_{hi} x^{128}$。那么

$$P \cdot x^{-128} = P_{hi} + P_{lo} \cdot x^{-128}$$

对 $P_{lo}$ 连做两次 reduceRound（ $x^{-64} \cdot x^{-64} = x^{-128}$）得到 $P_{lo} \cdot x^{-128}$，再异或上 $P_{hi}$——这就是汇编里"跨半折叠、两次 reduceRound、异或高半"的全部数学含义：**模 $f_P$ 除以 $x^{128}$**，即 Montgomery 乘法视角下的 $P / x^{128}$。从多项式系数看， $x^{-128} = 1 + x^{-1} + x^{-2} + x^{-7}$ 需要一次折叠 4 项；拆成两次 $x^{-64}$（每次 3 项）让指令流水更规整，这也是 Gueron 快速归约的标准形态（随机 500 例验证 $P \cdot x^{-128}$ 恒等）。

### 乘法核心 = dot

核心（以 `mulRoundAAD` / singles 循环为代表）：3 次 PCLMULQDQ 的 Karatsuba（ $A_1 B_1$、 $A_0 B_0$、 $(A_1 \oplus A_0)(B_1 \oplus B_0)$，见[无进位乘法和GHASH](无进位乘法和GHASH)）组成 256 位乘积，然后做上述除以 $x^{128}$。合起来：

$$\mathrm{mul\_core}(u, v) = u \cdot v \cdot x^{-128} \bmod f_P = \mathrm{dot}(u, v)$$

随机 500 例逐指令验证。**POLYVAL 的步函数就是这套核心本身**——这就是为什么 gmsm 的 GCM-SIV 路径几乎不需要变换。

## GHASH：把 GHASH 搬进 dot 世界

### 密钥预处理（`gcmSm4Init` 的 "H * 2"）

SM4-GCM 的 $H = E_K(0^{128})$ 由 SM4 轮函数直接在寄存器中算出，字节整理后寄存器值是 $\mathrm{BE}(H)$，即 $\rho(K_G)$。随后执行 "H * 2" 序列：

```asm
// H * 2
	PSHUFD $0xff, B0, T0    // 广播 dword3
	MOVOU B0, T1
	PSRAL $31, T0           // 全 0 / 全 1 掩码
	PAND POLY, T0           // 取 POLY 或 0
	PSRLL $31, T1           // ┐
	PSLLDQ $4, T1           // │ 拼出整体左移 1 位
	PSLLL $1, B0            // ┘
	PXOR T0, B0
	PXOR T1, B0
```

`PSRLL` 加 `PSLLDQ` 加 `PSLLL` 组合出**整体左移 1 位**（跨 dword 进位），移出的第 127 位通过广播 dword3、`PSRAL $31` 展成掩码，再 `PAND POLY` 折回 $b_{127} \cdot (x^{128} \bmod f_P) = b_{127} \cdot \text{POLY}$。所以这段代码是**原生世界精确乘 $x$**（随机 200 例验证），表密钥为

$$k = \rho(K_G) \cdot x$$

由引理 1 还能认出它的另一个身份： $x^{-1} \equiv x^{127} + x^6 + x + 1 \pmod {f_G}$（两边乘 $x$ 即 $x^{128} \equiv x^7 + x^2 + x + 1$），其 $\rho$ 像是 $x^{127} + x^{126} + x^{121} + 1 = x^{128} \bmod f_P$，于是

$$\rho(K_G \cdot x^{-1} \bmod f_G) = \rho(K_G) \cdot x^{128} \cdot x^{-127} = \rho(K_G) \cdot x$$

**表里存的密钥就是 $\rho(K_G \cdot x^{-1} \bmod f_G)$**——这正是 RFC 8452 附录 A 中 `ByteReverse(H)·x` 的密钥形式（见下文"相互转换"）。

接着 `initLoop` 用乘法核心反复自乘（等价于平方链），生成 $k^2, \ldots, k^8$ 的乘积表。表布局（每槽 16 字节）：槽 14/15 是 $(k,\ k \oplus \mathrm{swap}(k))$（Karatsuba 预计算， $\mathrm{swap}$ 即 `PSHUFD $78` 的 64 位半交换），槽 12/13 是 $k^2$，……，槽 0/1 是 $k^8$。

### 数据循环

`gcmSm4Data` 对每个 16 字节块：`MOVOU` 小端加载，`PSHUFB BSWAP` 得 $\mathrm{BE}(X_i) = \rho(c(X_i))$，异或状态，再乘表密钥。SSSE3 路径的 singles 循环每块归约；常规路径是 8 块一次的**聚合 Horner**（见下）。

**命题**（随机 100 例端到端验证）。处理完 $n$ 块后，状态寄存器

$$\mathrm{state}_n = \rho(Y_n)$$

其中 $Y_n$ 是规范 GHASH 的结果元素。

**证明**（归纳）。 $Y_0 = 0$ 且状态寄存器初值为 0。每步：

$$\mathrm{state}_i = \mathrm{dot}(\mathrm{state}_{i-1} \oplus \rho(c(X_i)), \rho(K_G) \cdot x) = (\rho(Y_{i-1}) \oplus \rho(c(X_i))) \cdot \rho(K_G) \cdot x \cdot x^{-128}$$

由引理 1， $= \rho((Y_{i-1} \oplus c(X_i)) \cdot K_G \bmod f_G) = \rho(Y_i)$。 $\blacksquare$

注意密钥里的 $x$ 恰好补偿了 dot 的 $x^{-128}$ 与引理的 $x^{-127}$ 之间那一档错位。

### 聚合 Horner（octa 循环）

$$\mathrm{state} \gets \mathrm{reduce}_{x^{128}}\bigl( X_0 \cdot k^8 \oplus X_1 \cdot k^7 \oplus \cdots \oplus X_7 \cdot k \bigr)$$

8 个乘积在 256 位累加器（ACC0/ACC1）里求和，最后一次 reduceRound 折叠。 $k$ 的幂取自乘积表（ $X_0$ 先异或上一轮状态）。这把归约开销摊薄到每 8 块一次，是 Gueron 聚合归约思想的直接实现； $X_0 \cdot k^8 \oplus \cdots \oplus X_7 \cdot k$ 与逐块 Horner 在数学上可互换，因为 dot 对加法分配。

### 收尾（`gcmSm4Finish`）

长度块不需要 BSWAP：`MOVQ` 加 `PINSRQ $1` 直接把 **AAD 比特长度放进高 64 位、密文比特长度放进低 64 位**，而规范长度块 $\mathrm{len}(A)_{64} \Vert \mathrm{len}(C)_{64}$（大端）的大端整数恰是 $d_{\mathrm{len}} \cdot x^{64} + p_{\mathrm{len}}$，即 $\rho(c(L))$ 直接就位。最后一次乘法核心之后：

```asm
	PSHUFB BSWAP, ACC0     // rho(Y) = BE(字节串) -> 还原字节序
	PXOR T2, ACC0          // XOR tagMask
	MOVOU ACC0, (tPtr)
```

因为 $\rho(Y) = \mathrm{BE}(\text{字节串})$，寄存器里字节序是反的，再一次 PSHUFB BSWAP 就还原成 GHASH 规范字节串（随机 100 例验证），异或 $\mathrm{tagMask} = E_K(J_0)$ 后输出。

## POLYVAL：原生世界直通车

GCM-SIV 的 POLYVAL 用不着 $\rho$：POLYVAL 的位表示（小端整数）就是 PCLMULQDQ 的原生读法。对比 `polyvalBlocksUpdateAsm` 与 `gcmSm4Data` 的 singles 循环，唯一区别是**块加载后的 PSHUFB BSWAP 被注释掉了**——块按小端原样进寄存器，异或状态 $S_{i-1}$，直接过乘法核心。表密钥就是 $H$ 本身，无任何预处理扭曲。

### 初始化里的历史痕迹

`polyvalTableInitAsm` 却保留了两段互相抵消的序列：

1. **"POLYVAL special handling"**：`PSRLQ $1`（每个四字右移 1）配 `PSLLQ $63` 加 `PSRLDQ $8` 加 `POR`（跨四字补位）拼出**整体右移 1 位**；bit 0 移出时，用 `PSHUFD $0` 广播 dword0、`PSLLL $31` 加 `PSRAL $31` 展成掩码、`PAND` 上 $[0, \texttt{0xe1} \ldots 0]$ 折回修正项。由上一节， $[0, \texttt{0xe1} \ldots 0] = x^{-1} \bmod f_P$，所以这一段是**精确乘 $x^{-1}$**（随机 200 例验证）。
2. **换用 $f_P$ 归约常量后的 "H * 2"**：乘 $x$（随机 200 例验证）。

两步相消， $H \cdot x^{-1} \cdot x = H$，净效果恒等，表密钥就是 $H$。这是从 GHASH 世界移植初始化骨架留下的痕迹——GHASH 那边必须乘 $x$ 吸收 $x^{-127}$ 扭曲，POLYVAL 的 dot 自带 $x^{-128}$、无需补偿。汇编理论上可以简化，但 init 只跑一次，对性能没有影响；它的存在反而直观展示了两种模式的关系。

## 相互转换：RFC 8452 附录 A

**定理**（RFC 8452 Appendix A）。记 $\mathrm{ByteReverse}$ 为 16 字节反转， $H' = \mathrm{ByteReverse}(H) \cdot x \bmod f_G$，则

$$\mathrm{POLYVAL}(H, X_1, \ldots, X_n) = \mathrm{ByteReverse}\bigl(\mathrm{GHASH}_{H'}(\mathrm{ByteReverse}(X_1), \ldots, \mathrm{ByteReverse}(X_n))\bigr)$$

**证明**（归纳）。对字节串 $s$， $\mathrm{BE}(\mathrm{ByteReverse}(s)) = \mathrm{LE}(s)$，所以反转后块的 GHASH 元素是

$$e_i = c(\mathrm{ByteReverse}(X_i)) = \rho(\mathrm{LE}(X_i))$$

密钥元素 $K = \rho(\mathrm{LE}(H)) \cdot x$（ $GF(2^{128})$ 中乘 $x$ 即整数乘 2）。要证 $\rho(Y_n) = S_n$（作为整数；再由 $\mathrm{LE}$ 与 $\mathrm{BE}$ 互为 $\mathrm{ByteReverse}$ 得到定理的字符串形式）。

逐步计算 $\rho(Y_i)$。由引理 1 和 $\rho$ 自逆（ $\rho(e_i) = \mathrm{LE}(X_i)$， $\rho(\rho(\mathrm{LE}(H))) = \mathrm{LE}(H)$）：

$$\rho(Y_i) = \rho\bigl((Y_{i-1} \oplus e_i) \cdot K \bmod f_G\bigr) = (\rho(Y_{i-1}) \oplus \mathrm{LE}(X_i)) \cdot \rho(K) \cdot x^{-127}$$

关键的一步是算 $\rho(K)$。注意 $\rho(2) = x^{126}$（位倒序把第 1 位映射到第 126 位，**不是** $x^{127}$），于是

$$\rho(K) = \rho\bigl(\rho(\mathrm{LE}(H)) \cdot x \bmod f_G\bigr) = \mathrm{LE}(H) \cdot \rho(2) \cdot x^{-127} = \mathrm{LE}(H) \cdot x^{-1}$$

代回：

$$\rho(Y_i) = (\rho(Y_{i-1}) \oplus X_i) \cdot H \cdot x^{-1} \cdot x^{-127} = \mathrm{dot}(\rho(Y_{i-1}) \oplus X_i , H) = \mathrm{dot}(S_{i-1} \oplus X_i , H) = S_i$$

归纳基 $Y_0 = S_0 = 0$。 $\blacksquare$

（随机 50 组 $(H, X)$ 验证；RFC 8452 §A.1 的 worked example 也通过 gmsm 汇编路径逐指令复现。）

**实现视角**： $H' = \mathrm{ByteReverse}(H) \cdot x$ 正是"反射世界里的密钥预处理"——与 gmsm SM4-GCM 汇编乘积表槽 14 里存的密钥 $\rho(K_G) \cdot x$ 完全一致（ $\mathrm{ByteReverse}$ 对应 $\rho$ 的字节反转变体）。于是两种模式的差别只剩一件事：**输入块要不要 BSWAP**。这就是同一套乘法核心同时服务 GCM 和 GCM-SIV 的根本原因。

## RFC 8452 worked example

RFC 8452 §8（Worked Example）：AAD 为 "example"（7 字节，56 比特），明文为 "Hello world"（11 字节，88 比特），消息认证密钥 $H = $ `0x310728d9911f1f3837b24316c3fab9a0`，输入为 `6578616d706c65 00...00`、`48656c6c6f20776f726c64 00...00` 与小端长度块 `38000000...0058000000...00`，POLYVAL 结果

```
ad7fcf0b5169851662672f3c5f95138f
```

把 `polyvalTableInitAsm` 与 `polyvalBlocksUpdateAsm` 逐指令建模后运行该样例，输出与 RFC 完全一致——这也同时验证了 special handling 加 "H * 2" 抵消后的密钥确实就是 $H$。

## 小结

| | SM4-GCM（`gcm_amd64.s`） | GCM-SIV（`gcmsiv_amd64.s`） |
| ---- | ---- | ---- |
| 位表示 | 传输序（GHASH 约定） | 小端整数（POLYVAL 约定） |
| 块进入寄存器 | PSHUFB BSWAP（进 $\rho$ 世界） | 小端原样（原生世界） |
| 域多项式 | 归约常量 $[1, \texttt{0xc2} \ldots 0] = x^{128} \bmod f_P$ | 同左 |
| 表密钥 | $\rho(K_G) \cdot x = \rho(K_G \cdot x^{-1} \bmod f_G)$ | $H$（special handling 与 "H * 2" 相消） |
| 步函数 | $\mathrm{mul\_core} = \mathrm{dot}$ | $\mathrm{mul\_core} = \mathrm{dot}$ |
| 归约 | 两次 reduceRound（各乘 $x^{-64}$）加折叠 = 除以 $x^{128}$ | 同左 |
| 8 块优化 | 聚合 Horner， $k^8 \ldots k$ 幂次表 | 同左 |
| 结果输出 | PSHUFB BSWAP 还原字节串 | 小端原样 |

一句话总结：**clmul 原生世界就是 POLYVAL 世界；GHASH 是通过 $\rho$ 加一个 $x$ 的密钥补偿，寄居在这个世界里的**。

## 验证

文中的每条恒等式都对应一个可独立复现的数值实验（种子固定），全部通过：

- 引理 1：随机 300 例；引理 2 及 reduceRound：随机 500 例；
- 除以 $x^{128}$（两次归约加折叠）：随机 500 例；乘法核心 = dot：随机 500 例；
- "H * 2" = 乘 $x$、special handling = 乘 $x^{-1}$ 及二者相消：随机 200 例；
- GHASH 汇编端到端（init 加密 H、PSHUFB 数据循环、长度块装配、finish BSWAP）= SP 800-38D GHASH：随机 100 例；
- POLYVAL 汇编端到端 = RFC 8452 POLYVAL：随机 100 例，加 RFC worked example；
- 附录 A 定理：随机 50 例。

## 参考

- [Recommendation for Block Cipher Modes of Operation: GCM and GMAC (SP 800-38D)](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38d.pdf)
- [RFC 8452: AES-GCM-SIV](https://www.rfc-editor.org/rfc/rfc8452)（§2 POLYVAL、§8 worked example、Appendix A 转换）
- [Intel Carry-Less Multiplication Instruction and its Usage for Computing the GCM Mode](https://www.intel.com/content/dam/develop/external/us/en/documents/clmul-wp-rev-2-02-2014-04-20.pdf)
- [Gueron, Kounavis: Efficient Implementation of the Galois Counter Mode Using a Carry-Less Multiplier](https://link.springer.com/article/10.1007/s00145-010-9068-6)
- [eNIST school 2018: Gueron, Cryptographic Hardware and Software and useful architectures](https://www.esat.kuleuven.be/cosic/events/ecrypt-net-school-2018/wp-content/uploads/sites/23/2018/10/kos-school-gueron-2.pdf)
- gmsm 源码：[gcm_amd64.s](https://github.com/emmansun/gmsm/blob/main/internal/sm4/gcm_amd64.s)、[gcmsiv_amd64.s](https://github.com/emmansun/gmsm/blob/main/internal/cipher/gcmsiv/gcmsiv_amd64.s)
- 本站相关：[无进位乘法和GHASH](无进位乘法和GHASH)、[GCM-for-SM4](GCM-for-SM4)
