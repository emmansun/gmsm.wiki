# sbox-generation

SM4 与 AES 的 S 盒本质相同：**有限域求逆 $\circ$ GF(2) 仿射**。因此"生成 S 盒"的核心问题只有一个——如何在 $GF(2^8)$ 中求逆。围绕这个问题有几种典型算法，本文逐一总结并给出验证。原始 Go 代码见 [AES SM4 SBOX GEN](https://gist.github.com/emmansun/276941d0bb41445db263c3b977dffe07)，全部算法已用 Python 复刻并与官方表逐项比对（见文末"验证"）。

记号： $x \lll n$ 表示字节 $x$ 循环左移 $n$ 位；域元素用字节记法（如 `0x1F5`）。

## S 盒的数学结构

### AES：单侧仿射

AES 的域多项式为 $x^8 + x^4 + x^3 + x + 1$（`0x11B`），S 盒为

$$\mathrm{S}(x) = A\big(x^{-1}\big), \qquad A(x) = x \oplus (x \lll 1) \oplus (x \lll 2) \oplus (x \lll 3) \oplus (x \lll 4) \oplus \mathtt{0x63}$$

仿射只作用在求逆之后（单侧）； $0$ 无逆，特映射为 `0x63`。

### SM4：双侧仿射

SM4 的域多项式为 $x^8+x^7+x^6+x^5+x^4+x^2+1$（`0x1F5`）。与 AES 不同，SM4 的仿射**包在求逆两侧**：

$$\mathrm{S}(x) = L\Big(\big(L(x)\big)^{-1}\Big), \qquad L(x) = x \oplus (x \lll 1) \oplus (x \lll 3) \oplus (x \lll 6) \oplus (x \lll 7) \oplus \mathtt{0xD3}$$

$L$ 的矩阵部分是由旋转 $\{0,1,3,6,7\}$ 生成的循环矩阵，其逆矩阵同样简洁：

$$L^{-1}(y) = \big(y \oplus \mathtt{0xD3}\big) \oplus (y \lll 2) \oplus (y \lll 7)$$

即 $L$ 的矩阵部分满足 $(I + R_1 + R_3 + R_6 + R_7)(I + R_2 + R_7) = I$（ $R_k$ 为循环左移 $k$ 位）。由双侧仿射结构立得**逆 S 盒也是同构形式**：

$$\mathrm{S}^{-1}(x) = L^{-1}\Big(\big(L^{-1}(x)\big)^{-1}\Big)$$

所以查表实现里逆 S 盒既可以直接反查，也可以用同一套代码独立生成（两者一致）。

## 算法一：乘法循环法（×3 / ÷3 对走）

核心观察：**3 是 $GF(2^8)^{\times}$ 的生成元**（阶为 255，`0x11B` 与 `0x1F5` 两个域中皆然）。设 $p$ 从 1 出发每步乘 3， $q$ 从 1 出发每步除以 3，则任意时刻 $q = p^{-1}$——**全程不需要任何求逆运算**，255 步恰好遍历全部非零元素后回到 1。

"除以 3"即乘 $3^{-1}$：AES 域中 $3^{-1}$ 为 `0xF6`，SM4 域中 $3^{-1}$ 为 `0xAC`；两者都可以用同一段移位折叠代码实现（`q ^= q<<1; q ^= q<<2; q ^= q<<4`，再按最高位条件异或 `0x09` / `0x53`）。

* AES 版（Wikipedia Rijndael S-box 的经典代码）：`sbox[p] = A(q)`；
* SM4 版：`sbox[L⁻¹(p)] = L(q)`，外加 0 特例 `sbox[L⁻¹(0)] = L(0)`。

每步只有几次 XOR/移位，无任何表——这是最优雅的一种。

## 算法二：对数 / 反对数表法

选生成元 3，先生成整张元素表 $tmp[i] = 3^i$：

```go
x ^= (x << 1) ^ ((x >> 7) * 0x1f5) // GF(2^8), poly 0x1f5, generator 3
```

再利用 $3^{255-i} = (3^i)^{-1}$：输入 $x$ 先过内层仿射得 $L(x)$，查对数表得 $i$，逆即 $tmp[255-i]$，最后套外层仿射。AES 同理（单侧仿射，`0x11B`）。

代价是 256 字节元素表（加反查表共 512 字节），换来逻辑直观、通用（任何域、任何生成元都适用）、易审计。

## 算法三：直接求逆（规范直译）

最直白的方式是按定义求逆再仿射：

* **Fermat 小定理**： $x^{255} = 1$，故 $x^{-1} = x^{254}$，用平方-乘法链计算（8 次平方 + 若干乘法）；
* 或扩展欧几里得算法求 $x \cdot u + f \cdot v = 1$ 中的 $u$。

Gist 中未收录此法，但它与规范一一对应，是多数教材/参考实现的选择；本文验证脚本正是用它**独立**复核了下面所有结构等式。

## 算法四：基于 AES S 盒的仿射等价

两个 S 盒结构同构：都是"仿射 $\circ$ 求逆 $\circ$ 仿射"，只是域多项式不同。`0x11B` 域与 `0x1F5` 域之间存在线性基变换 $M$，把 AES 的求逆"搬运"到 SM4 的域中，于是 SM4 S 盒可以**完全复用 AES S 盒**来生成：

$$S_{SM4}(x) = L\Big(S_{AES}\big(M x \oplus C_1\big)\Big) \oplus C_2$$

一组已验证的参数： $M$ 的行（自 $b_7$ 到 $b_0$）为 `96 47 e9 3d de 65 ac a7`， $C_1$ 为 `0x69`； $L$ 的行为 `fa 64 b4 0a 41 dd 01 c1`， $C_2$ 为 `0x61`。**分解不唯一**——gist 给出了三组不同参数，输出完全一致。

实用技巧： $M$、 $L$ 都是 GF(2) 线性映射，故可以按半字节拆表：

```go
x = m1l[i&0xf] ^ m1h[i>>4]  // M x + C1，四张 16 字节表
x = Saes[x]
x = m2l[x&0xf] ^ m2h[x>>4]  // L + C2
```

这避免了逐位 parity 计算（见 gist 中 `bits.OnesCount8` 版本），生成更快；同样的常数也用于 sm4ni 的运行时实现。

这一算法的价值不止于生成 S 盒：它就是 **SM4-with-AESENCLAST、SM4-with-GFNI** 等"借 AES 硬件指令计算 SM4 S 盒"实现的理论基础——生成期与运行期共用同一组基变换常数。

## 对比

| 算法 | 求逆方式 | 额外存储 | 特点 |
| --- | --- | --- | --- |
| 乘法循环 | 对走，免求逆 | 无 | 最优雅；255 步移位/XOR |
| 对数表 | `antilog[255 - log]` | 256–512 字节 | 通用、直观、易审计 |
| 直接求逆 | $x^{254}$ 或欧几里得 | 无 | 与规范直译对应；教科书标准 |
| AES 仿射等价 | 复用 AES S 盒 | 基变换常数 / 半字节表 | 与 AES 硬件加速实现同源 |

## 验证

验证脚本 `_verify_sbox.py`（本仓库根目录）用 Python 复刻了 gist 的全部 7 个生成器（AES 2 个、SM4 5 个），逐项断言：

* C1–C7：7 个生成器输出与官方 AES（FIPS-197）/ SM4（GB/T 32907-2016）S 盒完全一致；
* C8：SM4 $S = L \circ \mathrm{Inv} \circ L$（用 $x^{254}$ 直接求逆独立验证）；C10：AES $S = A \circ \mathrm{Inv}$；
* C9 / C11： $L \circ L^{-1} = I$； $S^{-1} = L^{-1} \circ \mathrm{Inv} \circ L^{-1}$；
* C14：3 在两个域中的阶都是 255；C15/C16：÷3 折叠恒等于乘 `0xF6` / `0xAC`，且 $3 \cdot 3^{-1} = 1$；
* C13：五个 SM4 生成器输出两两一致（含三组不同的 AES 仿射等价参数）。

全部通过。

## 参考

* [AES SM4 SBOX GEN](https://gist.github.com/emmansun/276941d0bb41445db263c3b977dffe07) — 本文所有算法的原始 Go 代码
* GB/T 32907-2016《信息安全技术 SM4 分组密码算法》
* [FIPS-197: Advanced Encryption Standard](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.197.pdf)
* [emmansun/sm4ni](https://github.com/emmansun/sm4ni) — 半字节表常数的出处
* 相关文章：[SM4-with-AESENCLAST](SM4-with-AESENCLAST)、[SM4-with-GFNI](SM4-with-GFNI)
