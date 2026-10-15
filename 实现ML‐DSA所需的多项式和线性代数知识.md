大部分和[实现Kyber所需的多项式和线性代数知识](https://github.com/emmansun/gmsm/wiki/%E5%AE%9E%E7%8E%B0Kyber%E6%89%80%E9%9C%80%E7%9A%84%E5%A4%9A%E9%A1%B9%E5%BC%8F%E5%92%8C%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0%E7%9F%A5%E8%AF%86)类似。

# 多项式
一个多项式是环 $R_q$ 的一个元素[[3](#user-content-anchor-ref3)]，看起来像这样：

$$f = f_0 + f_1 X + f_2 X^2 + \cdots + f_{255} X^{255}$$

但你甚至不需要知道这些。对你作为一个实施者来说，一个ML-DSA多项式就是一个有256个系数的数组。每个系数都是一个整数模 $q$，其中 $q = 8380417= 2^{23} - 2^{13} + 1$。一个系数数组被称为在 $\mathbb{Z}_q^{256}$ 中，因为它由 256 个系数组成，每个系数都在 $\mathbb{Z}_q$，即整数模 $q$。

$$f_0 + f_1X + f_2X^2 + \cdots + f_{255}X^{255} \in R_q$$  

$$ \downarrow $$
```math
(f_0, f_1, f_2, ..., f_{255}) \in \mathbb{Z}_q^{256}
```

每个系数都适合放在一个`uint32`中，所以你可以为多项式编写一个类型，比如`[256]uint32`。

要加或减两个多项式（或者环元素），你需要逐个系数地进行（ $c[0] = a[0] + b[0]$ ，以此类推）。在ML-DSA中，你**确实**需要乘以环元素（这是与ML-KEM的重要差异，见下文NTT一节）。

# 模运算
ML-DSA中有两种模运算： $mod$ 和 $mod^{\pm}$ 。 $mod^{\pm}$ 被称作对称模运算，其实只是在 $mod$ 运算后，调整取值范围。

乘法结果适合放在一个uint64中。然后你可以选择Montgomery或[Barrett](https://www.nayuki.io/page/barrett-reduction-algorithm)约简算法。注意，Barrett约减的内积超过64位，所以我们选用Montgomery约简算法。你不能使用%，因为除法在硬件中不是总是恒定时间的。

# 参数速查

后面会反复用到这些参数，先放在这里（摘自 FIPS 204 第 4 节的 Table 1）：

| 参数 | ML-DSA-44 | ML-DSA-65 | ML-DSA-87 |
| ---- | --------- | --------- | --------- |
| $\tau$（挑战的非零系数个数） | 39 | 49 | 60 |
| $\eta$（秘密系数的界） | 2 | 4 | 2 |
| $\gamma_1$（掩码 $y$ 的界） | $2^{17}$ | $2^{19}$ | $2^{19}$ |
| $\gamma_2$ | $(q-1)/88$ | $(q-1)/32$ | $(q-1)/32$ |
| $\beta = \tau \cdot \eta$ | 78 | 196 | 120 |
| $\omega$（提示 $h$ 中 1 的最大个数） | 80 | 55 | 75 |
| $d$（Power2Round 的拆分位宽） | 13 | 13 | 13 |
| $(k, \ l)$（矩阵与向量维度） | (4, 4) | (6, 5) | (8, 7) |

# 无穷范数

对实施者来说，无穷范数是 ML-DSA 与 ML-KEM 最大的差异所在：在 ML-KEM 中你几乎不需要关心范数，而在 ML-DSA 中，签名的拒绝循环和验证的检查全部建立在它之上。

首先把上文提到的 $mod^{\pm}$ 说清楚：它把一个 $\mathbb{Z}_q$ 中的元素映射到对称代表元，即落在 $[-\frac{q-1}{2}, \ \frac{q-1}{2}]$ 中的那个整数。然后：

$$\Vert w\Vert^\infty = \max_i |w_i|$$

即先对每个系数取对称代表元，再取绝对值的最大值。普通加减法仍用正代表元 $[0, q)$，只有涉及范数和分解时才切换到 $mod^{\pm}$。

为什么它重要：验证时你要检查 $\Vert z\Vert^\infty < \gamma_1 - \beta$；签名拒绝循环里要检查 $\Vert r_0\Vert^\infty < \gamma_2 - \beta$（其中 $r_0 = LowBits(w - c \circ s_2)$）。更深一层，整个方案能够“盲化”（验证者只看到 $HighBits$）依赖于这样一个事实：如果 $\Vert r - r'\Vert^\infty < \gamma_2 - \beta$，那么 $HighBits(r) = HighBits(r')$。这里 $\beta = \tau \cdot \eta$[[1]](#user-content-anchor-ref1)。

实现上有几个实际要点：

* 对称代表元加绝对值可以无分支实现：`x > (q-1)/2 ? q - x : x`，用掩码选择而不是 if；绝对值同理。你的编译器可能会把简单的 if 编译成无分支指令，但显式写掩码更保险。
* 提前退出：把允许的上界作为初值传进循环，边遍历边取 max，最后只需判断结果是否超过了上界。这样一旦超界就能立刻体现，不必先算完整范数再比较，也避免了计时侧信道。参考实现的 `polyInfinityNorm` 就是这么写的。
* 注意 $z$ 的系数来自 $\gamma_1$ 位宽的**有符号**展开，所以你还需要一个针对 `int32` 的有符号版本，两者都别用 `math.Abs`（浮点）或依赖分支。

# NTT

好消息和 ML-KEM 一样：你不需要理解 NTT 背后的数学。需要知道的差异如下：

1. 多项式次数同样是 256，但 $q = 2^{23} - 2^{13} + 1$ 对应的本原 256 次单位根是 $\zeta = 1753$。你需要预计算全部 256 个 $\zeta^{BitRev_8(i)}$（ML-KEM 只要 128 个）。由于实现使用 Montgomery 乘法，这张表还要预先转入 Montgomery 域，逆 NTT 结束后的 $256^{-1}$ 缩放因子同样如此[[2]](#user-content-anchor-ref2)。
2. 与 ML-KEM 不同，ML-DSA 中你**确实**需要进行环元素乘法：挑战 $c$ 是一个多项式，签名里 $c \circ s_1$、 $c \circ s_2$、 $c \circ t_0$ 都是多项式乘法。不过做法很直接：把 NTT 做满全部层，输出就是完整的求值表示，环乘法退化为逐系数点乘——对 $c$ 做一次 NTT，然后直接点乘即可（FIPS 204 的 MultiplyNTT，Algorithm 45，就是纯逐系数乘法）。作为对比，Kyber 的 NTT 停在倒数第二层，把最后一层折进了带 $\gamma$ 扭曲项的基乘里——两种设计都正确，但别把两者的乘法混用。
3. NTT 表示只是内部优化，**不进入网络传输格式**。所有被序列化的多项式（ $s_1, s_2, t_1$、签名里的 $\tilde{c}, z, h$ 等）都在普通域，用 BitPack/BitUnpack 处理。这和 ML-KEM 把 NTT 作为线格式的一部分正好相反。
4. 一个“免费”的细节：ExpandA 生成的矩阵 $\hat{A}$ 采样出来就是 NTT 表示，所以矩阵运算从采样那一刻起就在 NTT 域进行，全程不需要逆变换回去。

# 挑战多项式

挑战 $c \in R_q$ 是一个非常稀疏的多项式：恰好 $\tau$ 个系数非零，每个非零系数是 $+1$ 或 $-1$，其余 $256 - \tau$ 个系数为 0。它由承诺哈希 $\tilde{c}$（ $H(\mu \Vert w_1Encode(w_1))$ 的前 32 字节）通过 SampleInBall 生成——本质上是一次带符号的 Fisher–Yates 洗牌。

对实施者的几个实际影响：

* 这个算法**不需要**恒定时间，因为 $\mu$ 是公开数据，挑战派生自它。与之相对，ExpandA / RejBoundedPoly / ExpandMask 处理的是与秘密相关的数据，必须用常量时间原语（比如 `subtle.ConstantTimeByteEq`），而不是 if[[3]](#user-content-anchor-ref3)。
* $-1$ 存储为 $q - 1$（正代表元），这样后续的加法和 NTT 运算不需要任何特殊处理。
* 由于 $c$ 稀疏，你可以做稀疏乘法（只遍历 $\tau$ 个非零项，注意 $\pm 1$ 的符号处理），也可以偷懒：对 $c$ 做一次 NTT，然后走统一的点乘路径。后者代码更少，前者更快——取决于你的优化目标。

# 分解

ML-DSA 中有三种分解运算，它们是方案正确性的核心，值得逐个弄清楚。好消息是都不需要高深数学：

**Power2Round**：把 $r$ 拆成 $r = r_1 \cdot 2^d + r_0$，其中 $d = 13$， $r_0 \in (-2^{12}, \ 2^{12}]$。实现上就是移位和掩码。用于把 $t = A \circ s_1 + s_2$ 拆成 $t_1$（编码进公钥）和 $t_0$（保存在私钥里）。

**HighBits / LowBits**：以 $\alpha = 2\gamma_2$ 为模的“居中”分解： $r = r_1 \cdot \alpha + r_0$， $r_0 \in (-\alpha/2, \ \alpha/2]$。 $w_1 = HighBits(w)$ 是签名中实际被哈希和编码的部分。注意它和 Power2Round 用的模数不同、舍入方式不同，不要共用代码。另外 Decompose 有一个容易漏掉的回绕特例：当 $r^+ - r_0 = q - 1$（即舍入会得到 $r_1 = (q-1)/\alpha$）时，改为返回 $(0, \ r_0 - 1)$——漏掉它，边界系数的验证就会随机失败。

**MakeHint / UseHint**：提示多项式 $h$ 让验证者在不知道 $w$（更不知道 $t_0$）的情况下恢复出 $w_1$。约定： $MakeHint(z, r)$ 逐系数标记“把 $z$ 加到 $r$ 上是否会改变高位”（Algorithm 39），且满足 $UseHint(h, r) = HighBits(r + z)$（Algorithm 40）；两者都可以直接翻译成代码，不必深究其证明。签名时（Algorithm 7 第 26 步）： $h = MakeHint(-\langle ct_0 \rangle, \ w - \langle cs_2 \rangle + \langle ct_0 \rangle)$。注意扰动项是 $-ct_0$ 而不是 $-cs_2$：验证者算出的 $w_{Approx} = A \circ z - c \circ t_1 \cdot 2^d = w - \langle cs_2 \rangle + \langle ct_0 \rangle$，与 MakeHint 的第二个参数完全相同，于是 $UseHint(h, w_{Approx}) = HighBits(w - \langle cs_2 \rangle) = HighBits(w) = w_1$。提示的作用是抵消验证者无从得知的 $ct_0$ 扰动——这也是签名循环要检查 $\Vert ct_0\Vert^\infty < \gamma_2$、且 $h$ 中 1 的个数不超过 $\omega$ 的原因。

让这一切成立的关键性质（也是上面那些范数检查存在的原因）：若 $\Vert r - r'\Vert^\infty < \gamma_2 - \beta$，则 $HighBits(r) = HighBits(r')$。签名拒绝循环检查 $\Vert r_0\Vert^\infty = \Vert LowBits(w - \langle cs_2 \rangle)\Vert^\infty < \gamma_2 - \beta$，正是为了保证 $w_1 = HighBits(w) = HighBits(w - \langle cs_2 \rangle)$；而 $\langle ct_0 \rangle$ 这个验证者完全不知道的扰动，则交给 hint 去吸收（前提是 $\Vert ct_0\Vert^\infty < \gamma_2$，且提示位数不超过 $\omega$）。

# 矩阵和向量

这部分和 ML-KEM 几乎完全一样，点积、矩阵乘向量的具体操作请直接参考[姊妹篇](https://github.com/emmansun/gmsm/wiki/%E5%AE%9E%E7%8E%B0Kyber%E6%89%80%E9%9C%80%E7%9A%84%E5%A4%9A%E9%A1%B9%E5%BC%8F%E5%92%8C%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0%E7%9F%A5%E8%AF%86)，这里只列差异：

* 矩阵 $\bf{A}$ 是 $k \times l$ 的，而且**不是方阵**：ML-DSA-44 是 4×4，ML-DSA-65 是 6×5，ML-DSA-87 是 8×7。
* 涉及两类向量： $l$ 维的（ $y, z, s_1$）和 $k$ 维的（ $w, r, s_2, t, t_1, t_0$），用 $[l][256]uint32$ / $[k][256]uint32$ 表示。矩阵用 $[k][l][256]uint32$，行优先， $\bf{A}[i][j]$ 表示第 $i$ 行第 $j$ 列。由于 $k \ne l$（除了 44），反而不会出现 Kyber 那种转置混淆。
* 只存在一种矩阵乘法： $\hat{A} \circ \hat{y}$ 和 $\hat{A} \circ \hat{z}$（ $k \times l \circ l \times 1 = k \times 1$），全部在 NTT 域内进行，逐行做点积，累加时记得每项都先约简再相加，避免累加器溢出。
* 采样：ExpandA 从 SHAKE128 流中拒绝采样（CoeffFromThreeBytes：三个字节凑一个 23 位数， $\ge q$ 则拒绝）；秘密向量 $s_1, s_2$ 用 RejBoundedPoly，系数落在 $[-\eta, \eta]$，实现上有个小技巧：从半字节取值， $\eta = 2$ 时拒绝 15、计算 $2 - (z \bmod 5)$， $\eta = 4$ 时拒绝 $z > 8$、计算 $4 - z$；掩码 $y$ 由 ExpandMask 展开，就是 $\gamma_1$ 位宽的有符号 BitUnpack。

# 就这些

把这些拼起来：多项式加减（逐系数）、Montgomery 乘法与对称模运算、做满层的 NTT/NTT⁻¹ 与逐系数点乘、稀疏挑战多项式、三种分解、无穷范数、矩阵-向量点积。这确实就是实现 ML-DSA（FIPS 204）所需的全部数学——剩下的都是序列化、哈希和协议层面的逻辑，FIPS 204 的伪代码可以逐行翻译成代码[[4]](#user-content-anchor-ref4)。

# 附录

<a name="anchor-ref1"></a>1. $\beta = \tau \cdot \eta$ 的直观解释：挑战有 $\tau$ 个非零系数（±1），每个非零系数至多放大 $\eta$ 大小的秘密系数，所以 $\Vert c \circ s\Vert^\infty \le \tau \cdot \eta$。这个量出现在所有范数检查的余量里。

<a name="anchor-ref2"></a>2.关于 NTT 的实现细节（尤其是 Montgomery 域下的常量预计算与蝶形运算的约简时机），[A note on the implementation of the Number Theoretic Transform](https://eprint.iacr.org/2017/727.pdf) 是很好的材料，gmsm 的实现多处参考了它。

<a name="anchor-ref3"></a>3.这与 ML-KEM 的原则相同：秘密相关的一律常量时间，公开数据随意。判据不是“这个函数在密码库里”，而是“它的输入是否依赖于秘密”。

<a name="anchor-ref4"></a>4.比如 gmsm 的 [mldsa 包](https://github.com/emmansun/gmsm/tree/main/mldsa)：field.go 对应本文的模运算与 NTT，sample.go 对应采样，compress.go 对应 $w_1$ 的压缩编码，三个参数集各一个文件对应协议流程。

# 参考资料

* [FIPS 204: Module-Lattice-Based Digital Signature Standard](https://doi.org/10.6028/NIST.FIPS.204)
* [实现Kyber所需的多项式和线性代数知识](https://github.com/emmansun/gmsm/wiki/%E5%AE%9E%E7%8E%B0Kyber%E6%89%80%E9%9C%80%E7%9A%84%E5%A4%9A%E9%A1%B9%E5%BC%8F%E5%92%8C%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0%E7%9F%A5%E8%AF%86)（姊妹篇，矩阵与点积部分不在此重复）
* [Dilithium Round 3 Specification](https://pq-crystals.org/dilithium/data/dilithium-specification-round3-20210208.pdf)（FIPS 204 的前身，“分解”部分是很好的补充阅读）
* [gmsm mldsa 实现](https://github.com/emmansun/gmsm/tree/main/mldsa)


