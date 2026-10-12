# Aigis-Sig+ 与 ML-DSA 算法对比

> 面向实现的算法级对比笔记。数据来源：NGCC harness（[sign-01](https://github.com/ngcc-dev/ngcc-harness/tree/main/sign-01)）对 Aigis-Sig+ 规范与参考实现的逐行核对结果、FIPS 204、以及本库 gmsm/mldsa 的实测数据。
>
> **一句话总结**：Aigis-Sig+ 是一个"换环、换常数、加拒绝条件"的 Dilithium 变体——骨架与 ML-DSA 同构，创新点集中在*非对称噪声*（η1≠η2）、*n=512 的环*和*带双重约束的变长 hint 编码*；代价是参考实现阶段暴露了 hint 编码非规范导致的 SUF-CMA 缺陷。

---

## 1. 定位与问题设定

两者都是模块格上的 Fiat–Shamir with aborts 签名，验证都用 Dilithium 式 hint 补偿机制。差别在于安全归约的困难问题：

```mermaid
flowchart LR
    subgraph MLDSA["ML-DSA (FIPS 204)"]
        P1["MLWE<br/>(对称噪声 η1=η2)"] --> S1["MSIS"]
        S1 --> T1["SelfTargetMSIS<br/>( Forgetful Shamir )"]
    end
    subgraph AIGIS["Aigis-Sig+"]
        P2["AMLWE<br/>(非对称噪声 η1≠η2)"] --> S2["AMSIS"]
        S2 --> T2["SelfTargetAMSIS"]
    end
```

"非对称"指签名私钥的两个噪声分量使用不同界：s1 ∈ S<sub>η1</sub><sup>ℓ</sup>、s2 ∈ S<sub>η2</sub><sup>k</sup>。Aigis-sig1 取 (η1,η2)=(1,5)——把 s1 压得极小（η=1），换取更小的模块维度 (k,ℓ)=(2,2)，公钥随之变小；代价是安全证明需要专门的 AMLWE/AMSIS 归约（PKC 2020 Aigis-Sig 的核心贡献）。

ML-DSA 的三个拒绝条件（z 界、r0 界、hint 总重 ≤ω）之外，Aigis-Sig+ 增加了两个**增强拒绝条件**：v = r0 + c·t0 的 γ3 界和 hint 的每块权重约束——后者的动机就是变长编码（见 §5）。

---

## 2. 参数总览

| 参数 | ML-DSA-44 | ML-DSA-65 | ML-DSA-87 | Aigis-sig1 | Aigis-sig2 | Aigis-sig3 |
|---|---|---|---|---|---|---|
| n（环次数） | 256 | 256 | 256 | **512** | **512** | **512** |
| q | 8380417 | 8380417 | 8380417 | **4171777** | 4171777 | 4171777 |
| q 的构成 | 2²³−2¹³+1 | 同左 | 同左 | 2²²−11·2¹¹+1 | 同左 | 同左 |
| q−1 的 2-adicity | 13 | 13 | 13 | 11 | 11 | 11 |
| (k, ℓ) | (4,4) | (6,5) | (8,7) | **(2,2)** | (4,4) | (8,7) |
| η1 / η2 | 2 / 2 | 4 / 4 | 2 / 2 | **1 / 5** | 1 / 1 | 1 / 1 |
| τ（挑战重量） | 39 | 49 | 60 | 24 | 44 | 118 |
| β1 = τ·η1 | 78 | 196 | 120 | 24 | 44 | 118 |
| β2 = τ·η2 | 78 | 196 | 120 | 120 | 44 | 118 |
| γ1（掩码界） | 2¹⁷ | 2¹⁹ | 2¹⁹ | 2¹⁴ | 2¹⁶ | 2¹⁹ |
| γ2（分解步长） | (q−1)/32 | (q−1)/88 | (q−1)/32 | **(q−1)/12** | (q−1)/12 | **(q−1)/8** |
| γ3（v = r0+ct0 界） | 无此条件 | 无 | 无 | 504000 | 575000 | 612000 |
| d（Power2Round） | 13 | 13 | 13 | **15** | **15** | 13 |
| ω（hint 总重） | 80 | 55 | 75 | 72 | 176 | 102 |
| hint 额外约束 | 无 | 无 | 无 | **每 64 系数块 ≤15** | 同左 | 同左 |
| 挑战空间 | B_τ ⊂ Z²⁵⁶ | 同左 | 同左 | B_τ ⊂ Z⁵¹² | 同左 | 同左 |
| 期望签名重试 | 4.25 | 5.37 | 3.28 | 6.41 | 5.16 | 5.71 |
| 公钥 (B) | 1312 | 1952 | 2592 | **928** | 1824 | 4672 |
| 签名 (B，最大) | 2420 | 3309 | 4627 | **2015** | 4533 | 9134 |
| 安全声明（经典位） | Cat 2 (≈128) | Cat 3 (≈192) | Cat 5 (≈256) | 134 | 287 | 561 |
| 签名长度 | 固定 | 固定 | 固定 | **变长**（2004–2015） | 变长 | 变长 |

要点解读：

1. **n=512 + 更小的 (k,ℓ)** 是 Aigis 尺寸优势的来源。n=512 时单个多项式承载 512 个系数，(2,2) 维模块达到 (4,4)×256 系数相近的安全裕度，而 t1 编码（k·n·(bitlen(q)−d)/8 = 2·512·7/8 = 896 B）比 ML-DSA-44 的 t1（4·256·10/8 = 1280 B）更省。
2. **d=15 vs 13**：t0 尾数更大 → t1 更小（公钥更小），但 sk 里 t0 更肥、签名时 c·t0 乘法项更贵，且需要 γ3 拒绝条件来控制 v 的界——这是"公钥尺寸"换"签名计算/重试率"的显式权衡。
3. **两个 q 都是 NTT 友好素数**（q ≡ 1 mod 2n），NTT 结构完全同型；22-bit 的 q 对 SIMD lane 打包反而更宽裕。
4. **sig3（561-bit 声明）超出 Cat 5** 一倍以上，属于"过配置"参数档——如果 ICCS 严格执行 512 位（256-bit）经典安全上限，sig3 是 Aigis 家族里唯一天然达标的参数集。

---

## 3. 协议三阶段逐步对比

### 3.1 KeyGen

```mermaid
flowchart TB
    subgraph shared["共有骨架"]
        A1["种子派生<br/>ML-DSA: ξ→(ρ,K) via H<br/>Aigis: ξ→(rnd,ρ,K) via XOF2"] --> A2["ExpandS<br/>ML-DSA: S_η^ℓ×S_η^k<br/>Aigis: S_η1^ℓ×S_η2^k (非对称)"]
        A2 --> A3["ExpandA 拒绝采样<br/>ML-DSA: 23-bit 采样字<br/>Aigis: 22-bit 采样字"]
        A3 --> A4["t = A·s1 + s2<br/>(NTT 域矩阵-向量乘)"]
        A4 --> A5["Power2Round_q(t, d)<br/>ML-DSA: d=13<br/>Aigis: d=15/15/13"]
        A5 --> A6["pk = ρ‖t1 ; tr = CRH(pk)"]
    end
```

结构完全同构，差异都在常数层：种子派生字节数（κ1=32/64，CRH 48/96 vs ML-DSA 固定 64）、非对称采样器（RejEta1 把 base-4 数字 {0,1,2} 映到 {1,0,−1}；RejEta5）、以及 d 的取值。

### 3.2 Sign

```mermaid
flowchart TB
    S0["y = ExpandMask(K, µ, N)<br/>ML-DSA: γ1∈{2^17,2^19}<br/>Aigis: γ1∈{2^14,2^16,2^19}"] --> S1["w = A·y"]
    S1 --> S2["Decompose_q(w, 2γ2) → (w1,w0)<br/>γ2=(q−1)/32|/88 vs (q−1)/12|/8"]
    S2 --> S3["c̃ = H(µ‖w1) ; c = SampleInBall(c̃)<br/>ML-DSA: SHAKE256 ; Aigis: SHA3-256/512"]
    S3 --> S4{"拒绝条件（共 3 + 新 2）"}
    S4 -- "z 界: ‖z‖∞ < γ1−β1" --> R["重试, N += ℓ"]
    S4 -- "r0 界: ‖w0−c·s2‖∞ < γ2−β2" --> R
    S4 -- "hint 总重 ≤ ω" --> R
    S4 -- "★ v=r0+c·t0 界: ‖v‖∞ < γ3" --> R
    S4 -- "★ hint 每块 ≤15" --> R
    S4 -- 通过 --> S5["σ = z‖c̃‖HintPack(h)<br/>ML-DSA: 定长 ; Aigis: 变长"]
    R --> S0
```

拒绝条件对照表：

| # | 条件 | ML-DSA | Aigis-Sig+ | 备注 |
|---|---|---|---|---|
| 1 | ‖z‖∞ < γ1−β1 | ✅ | ✅ | 相同 |
| 2 | ‖r0‖∞ < γ2−β2 | ✅ | ✅（Aigis 为 γ2−β2−η1） | 相同 |
| 3 | hint 总重 ≤ ω | ✅（MakeHint 后） | ✅ | 相同 |
| 4 | ‖v = r0+c·t0‖∞ < γ3 | ❌ | ✅ **新增** | 控制验证方程中 u−w1′·2γ2 的范数 |
| 5 | hint 每 64 系数块 ≤15 | ❌（仅总重） | ✅ **新增** | 变长编码的 4-bit 块计数前提 |

条件 4/5 是"增强 FS with aborts"的实例：多拒绝一点重试率（6.41 次期望，比 ML-DSA-44 的 4.25 高 50%），换来更小的 γ1 和更紧的验证界。注意 Aigis 的期望重试次数在三个参数集上都高于同档 ML-DSA——签名时间上这是一个系统性劣势项。

### 3.3 Verify

```mermaid
flowchart TB
    V1["unpack pk, σ"] --> V2["c = SampleInBall(c̃)"]
    V2 --> V3["u = A·z − c·t1·2^d"]
    V3 --> V4["w1' = UseHint(h, u, 2γ2)"]
    V4 --> V5{"检查"}
    V5 -- "‖z‖∞ 界" --> V6["c̃' = H(µ‖w1') == c̃ ?"]
    V5 -- "γ3 界: ‖u−w1'·2γ2‖∞ < γ3" --> V6
    V5 -- "★ h ∈ B_64,15,ω" --> V6
    V6 --> V7["通过 / 拒绝"]
```

验证侧同构，Aigis 多两件事：γ3 范数检查（对应签名侧条件 4）和 **h ∈ B_64,15,ω 检查**。注意：**参考实现的 Verify 没有做第 5 项检查**，且 HintUnpack 不限制 `max`/`index` 上界——这正是 §6 已披露缺陷的根源。

---

## 4. 挑战与 hint 结构对比

**挑战 c**：两者都从 c̃ 派生固定重量的 ±1 挑战（SampleInBall，Fisher–Yates）。Aigis 的 n=512 使挑战空间是 ML-DSA 的两倍系数长度，但 τ 更小（24 vs 39）；两者通过 (n,τ) 组合达到相近的挑战空间熵（C(n,τ)·2<sup>τ</sup>：约 140 bit vs 157 bit）——Aigis 用更大的 n 弥补更小的 τ。

**hint 结构**是两者差异最大的数据结构：

```mermaid
flowchart LR
    subgraph MLDSA_h["ML-DSA hint 编码（定长）"]
        M1["≤ω 个非零位<br/>每位的 (多项式号 3-bit, 系数号 6-bit)"] --> M2["固定 ω·(9-bit) + 位图<br/>签名长度恒定"]
    end
    subgraph AIGIS_h["Aigis hint 编码（变长）"]
        A1["按 64 系数分块, max = 最后非零块+1"] --> A2["每块计数 t[i] ∈ [0,15] (4-bit)"]
        A2 --> A3["非零位坐标 y (6-bit × index)"]
        A3 --> A4["1 + ⌈max/2⌉ + ⌈6·index/8⌉ 字节<br/>长度随 hint 稀疏度浮动"]
    end
```

Aigis 的变长编码在 hint 稀疏时更省（这也是它 sig1 签名 2015 B 里 hint 只占 ≤63 B 的原因），但引入了三个 ML-DSA 没有的实现雷区：编码非规范（同一 hint 有多种字节表示）、`max`/`index` 无上界（→ 栈溢出）、签名长度不由内容重推导（→ 截断/追加攻击面）。

---

## 5. 哈希层：一个被低估的差异

| 用途 | ML-DSA (FIPS 204) | Aigis-Sig+ 规范 Table 3 | Aigis-Sig+ 竞赛建构（-DUSE_ICCS） |
|---|---|---|---|
| 承诺 H(µ‖w1) | SHAKE256 | SHA3-256（sig3: SHA3-512） | **sm3hash (SM3)** |
| CRH(pk)/CRH(tr‖M) | SHAKE256 64B | SHA3-256/512 | sm3hash/pseudohash |
| ExpandA/S/Mask | SHAKE128/256 | XOF-128/256/512 | **pseudoXOF（SM3 基）** |

竞赛建构把全部哈希原语替换成了 ICCS 公共辅助原语（SM3 基 pseudoXOF/pseudohash），规范文本没有记载这一替换。这意味着：**Aigis-Sig+ 若定标，其哈希底座大概率跟随 NGCC 杂凑赛道的新标准（而非 SHA3/SHAKE）**。对实现方来说，keccakx4 这类 SHAKE 多缓冲优化的适用性取决于最终哈希选择——SM3 多缓冲或新 GM 哈希的 SIMD 实现会成为格签名性能栈的组成部分。这是与 ML-DSA 生态最大的工程分叉点。

---

## 6. 尺寸与安全强度对标

按相近安全级别对齐比较：

| 安全档位 | 方案 | pk (B) | sig (B) | pk+sig |
|---|---|---|---|---|
| ≈128-bit | ML-DSA-44 | 1312 | 2420 | 3732 |
| ≈128-bit | **Aigis-sig1 (134)** | **928** | **2015** | **2943 (−21%)** |
| ≈256-bit | ML-DSA-87 | 2592 | 4627 | 7219 |
| ≈256-bit | **Aigis-sig2 (287)** | **1824** | **4533** | **6357 (−12%)** |
| >512-bit | Aigis-sig3 (561) | 4672 | 9134 | 13806 |
| >512-bit | （ML-DSA 无对应档） | — | — | — |

尺寸上 Aigis-Sig+ 全面占优（pk 优势尤其大，源于非对称噪声 + n=512 + d=15 的组合）。代价：更高的期望重试次数（签名更慢）、需要新的安全归约接受度、以及 n=512 带来的单多项式运算成本翻倍（SIMD lane 数减半时尤其明显）。

---

## 7. 性能参考

**harness 独立实测**（x86_1 = i7-12700 @2.1GHz，全部为提交的参考实现 C）：

| 实例 | 签名周期 | 说明 |
|---|---|---|
| Aigis-sig1 | 610.8 k | 参考实现 |
| Aigis-sig2 | 1.91 M | 参考实现 |
| Aigis-sig3 | 6.37 M | 参考实现 |

**gmsm/mldsa 优化实现**（i7-13700 单核，Go + AVX2 asm，2026-10 实测）：

| 操作 | 耗时 | ≈周期（@~5GHz） |
|---|---|---|
| ML-DSA-44 Sign | 20.2 µs | ≈100 k |
| ML-DSA-44 Verify | 7.2 µs | ≈36 k |
| ML-DSA-65 Sign | 26.0 µs | ≈130 k |
| ML-DSA-65 Verify | 9.1 µs | ≈45 k |

> ⚠️ 两组数字机器与优化级别都不同（参考 C vs AVX2 优化），只能定性参考：**同档安全下，优化良好的 Dilithium 族实现比参考实现快一个数量级**。Aigis-Sig+ 提交自带 AVX2/NEON 优化实现（harness 尚未测），其优化后性能与 ML-DSA 优化实现的差距——尤其是 n=512 的 SIMD lane 打包效率——才是定标后的真实工程问题。

---

## 8. 已知安全问题（harness 披露，2026-10）

1. **SUF-CMA 违规（LH-SIGN-01-001/002/003）**：Verify 缺失 h ∈ B_64,15,ω 检查 + hint 编码非规范 ⇒ 翻转签名最后一字节仍可通过验证（三个参数集全部复现）。规范 Algorithm 15/31 本身未规定该检查，属规范级缺陷而非编码疏漏。
2. **unpack_h 栈溢出**：`max` 取自攻击者可控字节（≤255），驱动 `t[16/32/64]`、`pos[ω]`、`h->vec[k]` 连环越界，Aigis-sig1 签名第 15617 bit 处 SIGABRT 复现。
3. HintUnpack 偏移量 spec 与代码不一致（spec 笔误）；Verify 失败路径内存泄漏（非安全）。

**对实现者的启示**：生产级实现必须补上规范缺失的边界检查（max ≤ k·n/64、index ≤ ω、由解码内容重推导 hlen 并比对签名长度），并考虑 hint 规范化编码。这是"参考实现 → 生产实现"差距的典型案例。

---

## 9. 实现资产迁移地图（gmsm/mldsa → Aigis-Sig+）

| 资产 | 复用级别 | 说明 |
|---|---|---|
| keccakx4 四路 XOF 采样 | 直接（SHA3 实例）/ 模式平移（SM3 系 XOF） | ExpandA/S/Mask 同构 |
| NTT 内核家族（AVX2/NEON/RVV/LASX） | **改常数重新生成** | Montgomery 结构同型；22-bit q lane 更宽裕；n=512 表翻倍 |
| nttMatRowVecMul | 改常数 | Â∘s 热路径一致 |
| polyAdd/Sub、无穷范数 | 直接 | 界换 η/γ3 |
| decompose/useHint/makeHint 内核 | 改常数重推 | γ2=(q−1)/12、/8 的新约减常数 |
| 位打包编码器 | 部分 | 新 15/17/20-bit γ1 宽度；变长 hint 需新内核 + 上界校验 |
| 多架构差分测试框架 | **100% 平移** | 方案无关；对该参考实现尤其必要（§8） |
| 代码生成（generate.go） | 直接 | 常数参数化后重新生成 |
| 需新做 | — | B_64,15,ω 双重约束内核、RejEta1/5、γ3 拒绝、变长签名内存管理、PSPM 组件、GM 哈希底座 |

---

## 10. NGCC 签名赛道竞争格局（安全筛选后）

把 Aigis-Sig+ 放回 34 个签名候选的国内赛道看位置。逐个对照 harness pseudocode 与 security/vulnerabilities.csv（2026-10）后，能站到它面前的很少。

### 10.1 同赛道竞争者：格基 FS-with-aborts

筛完后只剩 2 个（其余格基候选全部有 confirmed 结构级发现，见 10.3）：

| | **Shuttle** (sign-23) | **ARCANE-Octarine** (sign-16) | Aigis-Sig+ (参照) |
|---|---|---|---|
| 假设 | MLWE + MSIS/SelfTargetMSIS——与 Aigis 完全同一条归约链 | Radical Ring-LWR + Module-SIS（新环结构） | MLWE/MSIS/SelfTargetAMSIS |
| 范式差异 | 高斯掩码 + **免拒绝迭代采样器**（Gärtner IRS）+ rANS 静态编码签名 | **LWR 取整代替显式噪声**，全部 2 的幂模数 → HighBits/Round 全是位移，全程无拒绝采样 | 均匀 CBD + 拒绝采样 |
| 128 档尺寸 | pk 1264 / **sig 1183** | pk 1344 / sig 2564 | pk 928 / **sig 2015** |
| 性能（ref, x86_1） | sign 4.5M / verify 1.1M | sign 2.1M / verify 0.9M | sign 610.8k / — |
| 安全发现 | 1 条 confirmed runtime（IRS 采样器转移方向反了泄漏签名密钥——实现类 bug）+ DRBG 当 XOF（设计异味） | **仅 2 条 Proof-gap（review 级）**：EUF-CMA 的哈希要求偏弱、松弛 SIS 估计有多项式解——无任何具体攻击 | 8 条，多为实现类（SUF-CMA 弱可塑性、栈越界），但 sign-01-8 是规范级：sig2/sig3 短消息代表元封顶低于声称等级 |

判断：Shuttle 在尺寸/速度上正面占优（sig 小 41%、sign 快 2 倍），但它需要 Falcon 级的离散高斯采样器——YuanYang.DSA 就是栽在采样器常数错误泄漏密钥上的，实现风险真实存在。Octarine 是"最干净"的（零 runtime 发现），但尺寸全面大于 Aigis、且证明有缺口。**Aigis 的护城河是均匀噪声 + 拒绝采样这条被 ML-DSA 量产验证过的实现路线**；其自身风险点则是 §8 的规范级 SUF-CMA 缺陷（修复路径明确：补 h ∈ B_64,15,ω 检查 + 规范化编码）。

### 10.2 互补者：不同假设家族的对冲

NIST 组合逻辑（ML-DSA 主力 + SLH-DSA 备份）在国内赛道的对应物。哈希本该是对冲首选，但三个 SPHINCS+ 家族变体（CEDRUS+C/α、Phoenix）的**核心改动——WOTS 非均匀链免校验和编码——全部被 confirmed 伪造命中**，按安全标准排除。剩下：

1. **GreatWall (sign-13)**——VOLEitH over Pylon 单向函数（FAEST 衍生），安全只依赖对称原语。发现仅 2 条：SHAKE256 容量把 GW-512 封顶在 2²⁵⁶（只影响 512 档）+ padding 校验 DoS（实现）。**128/192/256 档基本完好**。代价：sign 0.6–25G 周期（慢 60–2400×）、sig 2.7–14K。角色 = "格基被攻破时的保险"，正是 SLH-DSA 对 ML-DSA 的关系。
2. **SQIsign2D2 / SQIsign2D-push (sign-25/26)**——同源数格：**sig 150–812 B、pk 64–269 B，比 Aigis 小一个数量级**。发现是 grind 缺失/素数估计 Lead/实现问题，同源数假设本身无结构性攻击。代价：sign 25M–7G 周期、verify 28M+（verify 慢 50×+），且同源数赛道两轮翻车的历史记录。角色 = 尺寸受限场景的补充，不是安全对冲。

### 10.3 其余家族：全军覆没（均有 confirmed 发现）

| 家族 | 代表候选 | 致命发现 |
|---|---|---|
| VOLEitH | Lynxer、Sigurd、ReSolveD、Tins | 万能伪造 / witness 泄漏 / 一签漏全部 witness |
| 多变量 | VDOO、TSUOV | 密钥可复现 / 安全封顶 + 侧信道 |
| 杂凑树 | CEDRUS+C、CEDRUSα、Phoenix | 免校验和编码致 confirmed 伪造 |
| MPCitH | Chinith | 公钥级伪造 |
| 格基（其余） | COMPASS-SIG、Rhyme、BIT、DARTS、MORNING-ATLAS、CS、DOVE、Facto-DSA、YuanYang.DSA | 挑战空间塌缩 / secret-tail 恢复伪造 / 等效密钥 / 三路密钥暴露 / 万能伪造 / 盐未认证 / 公钥即陷门 / 采样器泄漏 |

### 10.4 结论

这轮筛选择强了 Aigis-Sig+ 的预测地位：**同赛道没有干净的对手**——Shuttle 有采样器实现风险，Octarine 证明有缺口且尺寸大；**对冲位只有 GreatWall 一个像样的**（且慢得只能当保险）。值得诚实记录的一点：Aigis 自身的 sign-01-8（sig2/sig3 消息代表元封顶）是规范级发现，如果评估方对它和其他候选同等严格，sig1 仍是三者中最稳的档位。

---

## 11. 参考

- [NGCC harness sign-01（Aigis-Sig+）](https://github.com/ngcc-dev/ngcc-harness/tree/main/sign-01)：spec PDF、逐行核对报告、KAT、性能实测
- [FIPS 204: Module-Lattice-Based Digital Signature Standard](https://csrc.nist.gov/pubs/fips/204/final)
- gmsm wiki：[国密PQC进展](https://github.com/emmansun/gmsm/wiki/国密PQC进展)
- 本库实现：`gmsm/mldsa`（ML-DSA-44/65/87，五架构 SIMD）、`gmsm/docs/pqc.md`

---

*最后更新：2026-10-12。性能数据随实现迭代会过时，引用前请重新实测。*

