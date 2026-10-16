# SM9的实现
一个算法实现的最基本要求是正确性，和SM2不同，SM9规范中的示例都是用最终选定参数来做的，这是SM9规范比SM2规范好的一面，但这并没有减少其实现的复杂度。

第一步自然是寻找参考实现，找了一下，[bn256](https://github.com/cloudflare/bn256)，优点是：基域通过汇编实现了乘法、加法、减法等；完整的1-2-6-12塔式扩域；优化的pairing实现；完善的代码注释，可以容易找到参考文档。缺点是：SM9以1-2-4-12塔式扩域为准，基于bn256代码改造的实现很难验证正确性（尤其对于初始实现者来说）。
[gmssl sm9](https://github.com/guanzhi/GmSSL/blob/develop/src/sm9_alg.c)，优点是：1-2-4-12塔式扩域；正确性。缺点是：纯c语言实现，代码注释少，基本无优化。

第二步：以bn256项目为基础，基于SM9参数实现1-2-4-12塔式扩域。gfP和gfP2比较简单，改造程度不大，主要是添加测试，确保正确性。接着实现gfP4，gfP12，基础算法加、减、乘、平方相对容易，共轭Conjucate和Frobenius运算花了相对多一点时间。

第三步：参考sm9_alg.c和bn256，实现Pairing，这一步花了最多的时间，特别是乘扭曲线（mulLine）的正确实现以及除数处理（主要是理论基础差）。那时候的实现是这样的：[bn_pair.go](
https://github.com/emmansun/gmsm/blob/7254c055d7a353094a4d3b2c95d17505d2e8e82b/sm9/bn_pair.go)。第三步做完，基础已完成。
* https://github.com/emmansun/gmsm/discussions/120
* https://github.com/emmansun/gmsm/discussions/119

第四步：实现SM9的密钥生成、签名/验签、加解密及密钥交换，这一步相对顺利。

这四步前后花了一个月左右的时间。

# SM9的优化

具体可以参考Issues / Discussions。

## 借鉴椭圆曲线实现
包括标量乘法的借鉴、应用加法链优化求逆和求平方根、Marshal/Unmarshal的汇编实现、基域运算实现的借鉴等。

## Pairing实现向bn256项目Pairing实现的回归
先是finalExponentiation的回归，证实其实现的正确性和高效性。

接着是乘扭曲线（mulLine）的回归，去掉除数。

## 1-2-6-12扩域实现及相互转换
1-2-4-12和1-2-6-12塔式扩域的转换是在一篇文章里看到的（Devegili, Scott, Dahab《Multiplication and Squaring on Pairing-Friendly Fields》，[eprint 2006/471](https://eprint.iacr.org/2006/471) ，gfP2/gfP4/gfP6/gfP12 代码注释引用的正是这篇），看到后就实现了SM9的1-2-6-12塔式扩域及相互转换。
* https://github.com/emmansun/gmsm/discussions/117

### 塔式扩域转换的数学推导

结论先行：只要两个塔满足“共用同一个 $\mathbb F_p^2$ 底层、且中间层 irreducible 多项式用的是同一个 $\xi = u$ ”，那么 $\mathbb F_p^{12}$ 到 $\mathbb F_p^2$ 的两组基其实是同一个幂基的两种排列，相互转换就是纯粹坐标重排，不需要任何乘加运算。

#### 两个塔的定义

底层共用同一个 $\mathbb F_p^2 = \mathbb F_p[u]/(u^2 + 2)$ ，即 $u^2 = -2$ （SM9 的素数 $p \equiv 5 \pmod 8$ ，此时 $-2$ 是模 $p$ 的非平方数， $X^2 + 2$ 在 $\mathbb F_p$ 上不可约）。

**1-2-4-12 塔**（ `gfP4` + `gfP12` ）：

$$v^2 = u, \qquad w^3 = v, \qquad a = A w^2 + B w + C, \quad A = A_1 v + A_0 \in \mathbb F_p^4$$

**1-2-6-12 塔**（ `gfP6` + `gfP12b6` ）：

$$s^3 = u, \qquad t^2 = s, \qquad a = X t + Y, \quad X = x_1 s^2 + y_1 s + z_1, \ \ Y = x_2 s^2 + y_2 s + z_2$$

关键前提：两个塔用了**同一个** $\xi = u$ （ $v^2 = \xi$ 且 $s^3 = \xi$ ）。

#### 核心观察：顶层生成元满足同一个多项式

- 1-2-4-12： $w^6 = (w^3)^2 = v^2 = u$
- 1-2-6-12： $t^6 = (t^2)^3 = s^3 = u$

即 $w$ 和 $t$ 都是 $\mathbb F_p^2$ 上多项式 $f(X) = X^6 - u$ 的根。又因为 $v = w^3 \in \mathbb F_p^2(w)$ ，所以 $\mathbb F_p^2(w) \supseteq \mathbb F_p^4(w) = \mathbb F_p^{12}$ ，即 $w$ 在 $\mathbb F_p^2$ 上的极小多项式次数恰为 6，因此 $f(X)$ 在 $\mathbb F_p^2$ 上不可约， $t$ 同理。于是两个塔都是同一个域 $\mathbb F_p^2[X]/(X^6 - u)$ ，固定 $\mathbb F_p^2$ 、把 $t$ 映到 $w$ 的映射就是唯一的 $\mathbb F_p^2$-同构（其余同构只差乘一个 6 次单位根）。

#### 代换与基的比较

在这个同构下：

$$t = w, \qquad s = t^2 = w^2, \qquad v = w^3 = s \cdot t$$

把 1-2-6-12 元素代入：

$$a = (x_1 s^2 + y_1 s + z_1)\,t + (x_2 s^2 + y_2 s + z_2) = x_1 w^5 + y_1 w^3 + z_1 w + x_2 w^4 + y_2 w^2 + z_2$$

再利用 $w^5 = v w^2$ 、 $w^4 = v w$ 、 $w^3 = v$ ，按 $w^2, w, 1$ 重组：

$$a = (x_1 v + y_2)\,w^2 \;+\; (x_2 v + z_1)\,w \;+\; (y_1 v + z_2)$$

#### 转换是“零算术”的

两个塔的 $\mathbb F_p^2$-基其实就是**同一个幂基** $\{1, w, w^2, \dots, w^5\}$ 的两种不同排列：

| 单项式 | 1-2-4-12 基（代码布局） | 1-2-6-12 基（代码布局） |
|---|---|---|
| $w^5$ | `gfP12.x.x`（ $v w^2$ 的 $v$ 系数） | `gfP12b6.x.x`（ $s^2 t$ 的系数） |
| $w^4$ | `gfP12.y.x`（ $v w$ 的 $v$ 系数） | `gfP12b6.y.x`（ $s^2$ 的系数） |
| $w^3$ | `gfP12.z.x`（ $v$ 的系数） | `gfP12b6.x.y`（ $s t$ 的系数） |
| $w^2$ | `gfP12.x.y`（ $w^2$ 常数项） | `gfP12b6.y.y`（ $s$ 的系数） |
| $w^1$ | `gfP12.y.y`（ $w$ 常数项） | `gfP12b6.x.z`（ $t$ 的系数） |
| $w^0$ | `gfP12.z.y`（ $1$ 的系数） | `gfP12b6.y.z`（ $1$ 的系数） |

`ToGfP12` 的六行赋值与上表逐项对应：

```go
ret.x.x = e.x.x   // w⁵ = v·w²  ← s²·t
ret.x.y = e.y.y   // w²         ← s
ret.y.x = e.y.x   // w⁴ = v·w   ← s²
ret.y.y = e.x.z   // w          ← t
ret.z.x = e.x.y   // w³ = v     ← s·t
ret.z.y = e.y.z   // 1          ← 1
```

`SetGfP12` 就是把这个置换反过来。这就是为什么转换函数里没有任何乘加——六个 $\mathbb F_p^2$ 坐标只是换了存放位置。

#### 两点补充

1. **同构选取的任意性**： $X^6 - u$ 在 $\mathbb F_p^{12}$ 里有 6 个根 $\zeta^k w$ （ $\zeta^6 = 1$ ），任何 $\zeta^k w \mapsto t$ 都是合法同构，但只有 $k = 0$ 的选取让转换退化成纯坐标置换（其余选取会引入 $\zeta^k$ 的系数乘法）。
2. **转换成立的前提**：底层 $\mathbb F_p^2$ 共用、中间层 $\xi$ 相同。若两个塔用了不同的 $\xi$ （比如一边 $u^2 = -1$ 一边 $u^2 = -2$ ），就需要真正的同构计算（解方程找根），不再“免费”。

顺带一提，这也是为什么 1-2-6-12 塔（ `gfP12b6` ）在 pairing 内循环里更快：顶层是二次扩域，Mul/Square/Frobenius 都按 $(2,1)$ 拆分，比 1-2-4-12 顶层三次扩域 $(3,0)$ 拆分省乘法；而 SM9 标准测试向量又是按 1-2-4-12 布局给的，所以“内部用 b6 塔、边界做免费置换”是两全的方案。

## 分圆子群特殊平方运算
finalExponentiation中应用特殊平方运算，这是从参考文档看到的，当然人家的是1-2-6-12塔式扩域上的c语言实现，这个特殊平方有效提高了finalExponentiation的性能。
（在finalExponentiation中， $in^{(p^6 - 1)(p^2 + 1)}$ 为什么是分圆子群的元素？因为 $$(in^{(p^6 - 1)(p^2 + 1)})^{p^4-p^2+1} = in^{p^{12}-1} = 1$$ ）
* https://github.com/emmansun/gmsm/discussions/138

### 分圆子群特殊平方的数学推导

结论先行： `Cyclo6SquareNC` 对分圆子群 $G = \{g \in \mathbb F_p^{12} : g^{p^4-p^2+1} = 1\}$ 中的元素来说**就是普通的平方运算** $a^2$ ，一步不差；但它并**不**对全体“酉元素”（ $a^{p^6+1} = 1$ ）成立——分圆性是本质前提，仅有酉性不够。整个证明只用两样东西：酉关系，加上 SM9 塔上的 Frobenius 结构（后者依赖 $p \equiv 5 \pmod 8$ 、 $p \equiv 1 \pmod 3$ ）。

#### 记号与酉关系

沿用上一节的 1-2-6-12 塔： $s^3 = u$ ， $t^2 = s$ ， $u^2 = -2$ 。元素写成

$$a = At + B, \qquad A = A_2 s^2 + A_1 s + A_0, \quad B = B_2 s^2 + B_1 s + B_0 \in \mathbb F_p^6$$

**事实 1（酉性：共轭即求逆）**：由 $(p^2+1)(p^4-p^2+1) = p^6+1$ 知 $p^6 \equiv -1 \pmod{p^4-p^2+1}$ ，故分圆元素满足 $a^{p^6} = a^{-1}$ 。而 $\mathbb F_p^{12}$ 的 $p^6$-Frobenius 逐点固定 $\mathbb F_p^6$ 又不恒等，在这座塔上就是 $t \mapsto -t$ ，记 $\bar a = a^{p^6}$ ，则

$$\bar a = -At + B = a^{-1}$$

这正是 hard part 里“求逆 = 一次共轭”的原因。展开 $a \bar a = 1$ 得**酉关系**

$$B^2 - A^2 s = 1$$

由它立刻得到只依赖酉性的“朴素特殊平方”：

$$a^2 = A^2 s + 2ABt + B^2 = (2B^2 - 1) + 2ABt$$

代价是一次 $\mathbb F_p^6$ 平方加一次 $\mathbb F_p^6$ 乘法。gmsm 并没有止步于此——分圆性还能再省。

#### SM9 塔上的 Frobenius 结构

记 $v = t^3 = st$ （即上一节的 $v = w^3$ ，满足 $v^2 = u$ ），并回忆 $\mathbb F_p^4 = \mathbb F_p^2(v)$ 。 $p^2$-Frobenius 在这座塔上的作用是：

- $v^{p^2} = -v$ ： $v^{p^2-1} = (v^2)^{(p^2-1)/2} = u^{(p^2-1)/2}$ ，即 $u$ 在 $\mathbb F_p^2$ 中的二次特征。具体算： $u^{(p^2-1)/2} = (u^2)^{(p^2-1)/4} = [(-2)^{(p-1)/2}]^{(p+1)/2} = (-1)^{(p+1)/2}$ ，而 $p \equiv 5 \pmod 8$ 时 $-2$ 是模 $p$ 的二次非剩余且 $(p+1)/2$ 为奇数，故其值为 $-1$ 。
- $t^{p^2} = \lambda t$ ，且 $\lambda \in \mathbb F_p$ ： $\lambda = t^{p^2-1}$ ，由 $(t^{p^2})^3 = v^{p^2} = -v$ 得 $\lambda^3 = -1$ ；若 $\lambda = \pm 1$ 则 $s^{p^2} = \lambda^2 s = s$ ，与 $s \notin \mathbb F_p^2$ 矛盾，故 $\lambda$ 是本原 6 次单位根，满足 $\lambda^2 - \lambda + 1 = 0$ 。该方程的根是 $(1 \pm \sqrt{-3})/2$ ，而 $p \equiv 1 \pmod 3$ 时 $-3$ 是模 $p$ 二次剩余，所以 $\lambda \in \mathbb F_p$ 。同时 $s^{p^2} = \lambda^2 s$ 。
- $p^4$-Frobenius 逐点固定 $\mathbb F_p^4$ ： $v^{p^4} = (v^{p^2})^{p^2} = v$ ；且 $t^{p^4} = (\lambda t)^{p^2} = \lambda^2 t$ （用了 $\lambda \in \mathbb F_p$ ）。记 $\kappa = \lambda^2$ ，则 $\kappa^3 = 1$ 、 $\kappa \ne 1$ 、 $\kappa^2 + \kappa + 1 = 0$ 。

这三条都能直接数值验证：在 $\mathbb F_p[t]/(t^{12}+2)$ 里算出 $t^{p^2-1}$ 即得 $\lambda$，可见它确实落在常数域中。

#### 分圆关系（Granger–Scott 关系）

**事实 2（分圆性的等价形式）**： $a^{p^4-p^2+1} = 1$ 等价于

$$a^{p^2} = a^{p^4} \cdot a$$

把 $a$ 按 $\mathbb F_p^4$-基重写（ $w = t$ ， $w^3 = v$ ）： $a = c_0 + c_1 w + c_2 w^2$ ，其中

$$c_0 = B_0 + A_1 v, \qquad c_1 = A_0 + B_2 v, \qquad c_2 = B_1 + A_2 v$$

记 $\bar c$ 为 $v \mapsto -v$ 的共轭（即 $\mathbb F_p^4/\mathbb F_p^2$ 共轭，也正是 $c^{p^2}$ ）。用上面的 Frobenius 结构展开事实 2 的两边：

$$a^{p^2} = \bar c_0 + \lambda \bar c_1 w + \lambda^2 \bar c_2 w^2, \qquad a^{p^4} = c_0 + \kappa c_1 w + \kappa^2 c_2 w^2$$

$a^{p^4} \cdot a$ 的三个系数（用 $w^3 = v$ 、 $w^4 = vw$ 归并）：

- $w^0$ 系数： $c_0^2 + (\kappa + \kappa^2) v c_1 c_2 = c_0^2 - v c_1 c_2$
- $w^1$ 系数： $(1 + \kappa) c_0 c_1 + \kappa^2 v c_2^2 = \lambda (c_0 c_1 - v c_2^2)$
- $w^2$ 系数： $(1 + \kappa^2) c_0 c_2 + \kappa c_1^2 = \kappa (c_1^2 - c_0 c_2)$

其中用了 $\kappa = \lambda^2$ 、 $\lambda^3 = -1$ 、 $\lambda^2 - \lambda + 1 = 0$ ，即 $\kappa + \kappa^2 = -1$ 、 $1 + \kappa = \lambda$ 、 $1 + \kappa^2 = -\kappa$ 。与左边逐项比较（ $w^0$ 直接相等、 $w^1$ 除以 $\lambda$ 、 $w^2$ 除以 $\lambda^2$ ）得**分圆关系**：

$$\bar c_0 = c_0^2 - v c_1 c_2$$

$$\bar c_1 = c_0 c_1 - v c_2^2$$

$$\bar c_2 = c_1^2 - c_0 c_2$$

它把“一半坐标”（三个共轭）用三个平方/乘积表示了出来——这正是 Granger–Scott（PKC 2010, §3.2）压缩思想的来源。

#### Cyclo6SquareNC 等价于普通平方的证明

先在 $\mathbb F_p^4$-视角下写普通平方：

$$a^2 = (c_0^2 + 2 v c_1 c_2) + (2 c_0 c_1 + v c_2^2) w + (2 c_0 c_2 + c_1^2) w^2$$

用分圆关系把 $c_0^2$ 、 $c_0 c_1$ 、 $c_0 c_2$ 换成“平方/乘积 + 共轭”：

$$a^2 = (3 c_0^2 - 2 \bar c_0) + (3 v c_2^2 + 2 \bar c_1) w + (3 c_1^2 - 2 \bar c_2) w^2$$

**代码侧**： `gfP4Square(x, y)` 计算虚拟 $\mathbb F_p^4$ 元素 $xv + y$ 的平方，返回 $v$ 系数 $2xy$ 与常数项 $ux^2 + y^2$ 。三次调用恰好算出 $c_0^2$ 、 $c_1^2$ 、 $c_2^2$ 的 $\mathbb F_p^2$ 坐标：

```go
gfP4Square(t11, t00, &a.x.y, &a.y.z)  // c0^2: t11 = 2A1B0, t00 = uA1^2+B0^2
gfP4Square(t12, t01, &a.y.x, &a.x.z)  // c1^2: t12 = 2A0B2, t01 = uB2^2+A0^2
gfP4Square(t02, t10, &a.x.x, &a.y.y)  // c2^2: t02 = 2A2B1, t10 = uA2^2+B1^2
f00.MulU1(t02)                        // f00 = u * 2A2B1
t02.Set(t10); t10.Set(f00)            // t02 = uA2^2+B1^2, t10 = 2uA2B1
```

之后把六个量乘 3，再叠加 ±2 倍的自身坐标。把上式按 $\bar c_0 = B_0 - A_1 v$ 、 $\bar c_1 = A_0 - B_2 v$ 、 $\bar c_2 = B_1 - A_2 v$ 以及 $v \cdot c_2^2 = 2uA_2B_1 + (B_1^2 + uA_2^2)v$ 展开，与代码逐坐标对照（ $B_0'$ 指 `e.y.z`，以此类推）：

| 输出坐标 | 代码字段 | 代码计算 | $a^2$ 的对应展开 |
|---|---|---|---|
| $B_0'$ | `e.y.z` | `3*t00 - 2*B0` | $3(uA_1^2+B_0^2) - 2B_0$ |
| $A_1'$ | `e.x.y` | `3*t11 + 2*A1` | $6A_1B_0 + 2A_1$ |
| $B_1'$ | `e.y.y` | `3*t01 - 2*B1` | $3(A_0^2+uB_2^2) - 2B_1$ |
| $A_2'$ | `e.x.x` | `3*t12 + 2*A2` | $6A_0B_2 + 2A_2$ |
| $B_2'$ | `e.y.x` | `3*t02 - 2*B2` | $3(B_1^2+uA_2^2) - 2B_2$ |
| $A_0'$ | `e.x.z` | `3*t10 + 2*A0` | $2A_0 + 6uA_2B_1$ |

六项全部吻合，证毕。两个细节值得指出：

1. `t10 = u·t02` 的那次“乘 $u$ ”来自 $v \cdot c_2^2$ 的常数部分 $2uA_2B_1$ ——代码里一步 `MulU1` 就把它算出来了。
2. ±2 的符号模式： $3 c_0^2 - 2 \bar c_0$ 与 $3 c_1^2 - 2 \bar c_2$ 中共轭以负号出现（所以 `Neg` 只施加在常数列 `f00/f01/f02` 上），而 $w^1$ 系数 $3 v c_2^2 + 2 \bar c_1$ 中 $\bar c_1$ 以正号出现——对照三个 $\bar c$ 的表达式即可得到表中所有符号。

#### 为什么酉性不够、分圆性不可少

酉群 $\{a : a \bar a = 1\}$ 的阶是 $p^6 + 1$ ，是分圆子群的 $p^2+1$ 倍；上面的分圆关系来自 $a^{p^2} = a^{p^4} a$ ，这是一般酉元素不满足的。数值验证也确认：对随机酉元素 `Cyclo6SquareNC(a) != Square(a)` ，而对随机 $g = m^{(p^6-1)(p^2+1)}$ 恒有 `Cyclo6SquareNC(g) == Square(g)` 。这也解释了 `TestGfP12b6SpecialSquare` 为什么用 $t_1 \cdot t_1^{p^2}$ 构造测试元素——正是模拟 easy part 之后的形态；hard part（ `gfp12b6_exp_u.go` 、 `bn_pair_b6.go` ）里参与特殊平方的中间值全部分圆元素 $t_1$ 的幂，所以可以放心使用。

#### 成本

3 次 `gfP4Square` 合计约 6 次 $\mathbb F_p^2$ 平方 + 3 次 $\mathbb F_p^2$ 乘法（外加 1 次乘 $u$ 、6 次三倍和若干加法）；朴素公式则需要 1 次 $\mathbb F_p^6$ 平方 + 1 次 $\mathbb F_p^6$ 乘法（Karatsuba 展开约 3 次平方 + 9 次乘法）。平方比乘法便宜，且分圆关系让一半坐标由 ±2 线性项“免费”吸收，这就是该特殊平方提升 finalExponentiation 性能的来源。

## 米勒运算中的line add/double不新建、返回对象
Go语言相对简单，但是为了简单，编译器做了很多额外的操作，譬如切片操作边界检查；返回栈中对象的内存迁移等等。有些对性能影响还是挺大的。

## 应用SIMD复制值
也就是Set操作的汇编实现，同时也尽量减少Set操作（这个“优化”导致了实现的复杂性、影响了代码的可维护性，可能不值得）。

## ~~Neg改用Sub实现~~
最后发现是我自己不小心引入了个bug，源自[bn256](https://github.com/cloudflare/bn256) ：gfpNeg的函数 // go:noescape， 多了个空格！

无意中发现Neg方法不如后来实现的Sub性能好，这个挺奇怪的，单独测试，gfpNeg性能(BenchmarkGfPNeg-6)要比gfpSub()性能好(BenchmarkGfPNeg2-6)：
```
goos: windows
goarch: amd64
pkg: github.com/emmansun/gmsm/sm9/bn256
cpu: Intel(R) Core(TM) i5-9500 CPU @ 3.00GHz
BenchmarkGfPNeg-6   	349538827	         3.399 ns/op	       0 B/op	       0 allocs/op
BenchmarkGfPNeg2-6   	282038318	         4.208 ns/op	       0 B/op	       0 allocs/op
```

但是应用到gfP2的MulUNC方法：
gfpNeg
```
goos: windows
goarch: amd64
pkg: github.com/emmansun/gmsm/sm9/bn256
cpu: Intel(R) Core(TM) i5-9500 CPU @ 3.00GHz
BenchmarkGfP2MulU-6   	 8290990	       141.1 ns/op	      64 B/op	       1 allocs/op
BenchmarkGfP2SquareU-6   	10009350	       117.0 ns/op	      64 B/op	       1 allocs/op
```
gfpSub
```
goos: windows
goarch: amd64
pkg: github.com/emmansun/gmsm/sm9/bn256
cpu: Intel(R) Core(TM) i5-9500 CPU @ 3.00GHz
BenchmarkGfP2MulU-6   	12727611	        92.70 ns/op	       0 B/op	       0 allocs/op
BenchmarkGfP2SquareU-6   	17728008	        66.35 ns/op	       0 B/op	       0 allocs/op
```
## 使用投影坐标下的完全加法、Double
原来的方法不是constant-time运行的，安全性不高。
https://github.com/emmansun/gmsm/issues/144

## 下一步
SM9算法好像比较冷门、应用也没有SM2广泛，因为[128位安全性挑战](https://moderncrypto.org/mail-archive/curves/2016/000740.html)？还是因为实现复杂度和性能？
* 参考《New software speed records for cryptographic pairings》使用浮点运算和SIMD实现？
* [High-Speed Software Implementation of the Optimal Ate Pairing over Barreto–Naehrig Curves](https://eprint.iacr.org/2010/354.pdf)，平方扩域上的运算优化，不过由于他的p选择，有其特殊性，基本无参考价值。
* 小步的优化：
  + gfP2 乘法、平方等的asm实现，这个实现提高性能不足10%（amd64）；
  + curvePoint/G1 曲线运算add/dobule的进一步优化；




