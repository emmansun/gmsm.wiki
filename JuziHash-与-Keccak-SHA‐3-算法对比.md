# JuziHash 与 Keccak/SHA-3 算法对比

> 面向实现的算法级对比笔记，与 [Aigis-Sig+ 与 ML-DSA](Aigis‐Sig--与-ML‐DSA-算法对比)、[Aigis-Enc+ 与 ML-KEM](Aigis‐Enc--与-ML‐KEM-算法对比) 同系列。数据来源：NGCC harness（[hash-13](https://github.com/ngcc-dev/ngcc-harness/tree/main/hash-13)）对 JuziHash 规范与参考实现的逐行核对结果、FIPS 202、以及本库/本机实测数据。
>
> **一句话总结**：JuziHash 与 Keccak 是同一目标（大状态置换哈希）下哲学相反的两条路——Keccak 用"无表、逐位逻辑 + 24 轮冗余"换证明与位切片友好，JuziHash 用"AES 轮函数 + 宽 S 盒 + MILP 宽轨迹论证"换每字节的代数强度；前者有二十年分析史和 XOF 模式，后者有 1024 位内部状态的"命题作文"契合度但零公开分析积累、且目前没有 XOF。

---

## 1. 定位与设计哲学

两者都是"大状态置换 + 海绵类模式"的哈希，但轮函数走了完全相反的路：

```mermaid
flowchart TB
    subgraph KECCAK["Keccak-f[1600]：逻辑原生"]
        K0["状态 = 5×5×64-bit lane"] --> K1["θ 列奇偶扩散<br/>(纯 XOR + 循环移位)"]
        K1 --> K2["ρ 移位 + π lane 置换<br/>(编译期常量, 零开销)"]
        K2 --> K3["χ 唯一非线性步<br/>bᵢ = aᵢ ⊕ (¬aᵢ₊₁ ∧ aᵢ₊₂), 度 2<br/>无表查, 天然位切片"]
        K3 --> K4["ι 轮常数 (LFSR)"]
    end
    subgraph JUZI["P2048：代数原生"]
        J0["状态 = 8×256-bit 字 (2048 bit)"] --> J1["AddConstant: RC ⊕ 入 S0‖S1<br/>(RC 源自 π 的数字)"]
        J1 --> J2["SubBytes: 8-bit S 盒<br/>= 4-bit S4 的 3 轮 Feistel<br/>256 字节/轮 查表"]
        J2 --> J3["MDS: 标准 AES MixColumns<br/>对 (S0..S3)/(S4..S7) 逐字节列"]
        J3 --> J4["BytePerm: 3 种字节置换<br/>按 轮数 mod 3 轮换"]
    end
```

| 设计维度 | Keccak-f[1600] | P2048 (JuziHash) |
|---|---|---|
| 状态 | 1600 bit（25×64-bit lane） | 2048 bit（8×256-bit 字） |
| 轮数 | 24 | 24（巧合） |
| 非线性层 | χ（逐位，度 2，无表） | 8-bit S 盒（Feistel 构造，查表/位切片） |
| 扩散层 | θ（列奇偶，跨整个状态）+ π | AES MixColumns（4 字节列内）+ BytePerm（跨字，3 轮周期） |
| 安全论证风格 | 海绵证明界 + 二十年公开分析 | 宽轨迹式 MILP 计数（声称 8 轮 ≥200 活跃 S 盒，harness 未独立验证） |
| 轮常数来源 | LFSR | π 的数字（与 JH 传统一致） |

哲学差异一句话：**Keccak 把强度摊进"轮数冗余"（24 轮 vs 论证所需约 12 轮），JuziHash 把强度摊进"每轮算力"（S 盒 + MDS 每轮代数密度远高于 χ）**。

---

## 2. 置换成本对比（软件视角）

以标量实现每轮处理全状态的近似操作量级：

| | Keccak-f 一轮 | P2048 一轮 |
|---|---|---|
| 非线性 | 25 lane × 64 bit × 3 逻辑运算（无访存） | 256 字节 S 盒（查表 1 次/字节，或位切片） |
| 扩散 | θ ≈ 25 次 64-bit XOR + 移位；π/ρ 免费 | MDS 32 列 × 2 组 × 4×4 字节矩阵（每列 ~16 XOR + xtime）；BytePerm 纯搬运 |
| 常数/控制 | 1 lane XOR | 512-bit XOR（仅 S0‖S1） |
| 访存特征 | 纯寄存器，无表 | 每 8 字节 1 次查表（数据相关地址） |
| 实测标量吞吐 | **9–10 cpB**（本机 Go 521 MB/s） | **348.6 cpB**（harness 参考实现，6.0 MB/s） |

参考实现下 JuziHash 慢约 35–40 倍。差距的根源可分解为：状态放大 16×（2048 bit 状态 / 1024 bit 速率，Keccak SHA3-256 为 11.8×）、S 盒查表访存、以及参考实现逐字节内联 3 轮 Feistel（预计算 256 字节表即可省 2/3）。位切片 AVX2 的优化空间估算：JH-512 时代位切片 AVX2 约 5–8 cpB，JuziHash 每字节工作量 ≈ JH 的 24/42 × 64/128 ≈ 0.29 倍，**推算可落在 2–4 cpB**——即接近 SHA3 标量；2048-bit 状态恰好铺满 AVX-512 的 32×64-bit lane，多缓冲还有反超空间。但这是"推算"，JuziHash 提交的 AVX2 优化实现尚未被 harness 独立实测。

---

## 3. 模式层：海绵的三种用法

```mermaid
flowchart TB
    subgraph SHA3_M["SHA3-256 / SHA3-512 (FIPS 202)"]
        S1["填充 pad10*1 + 域后缀<br/>01=SHA3, 1111=SHAKE"] --> S2["吸收: 逐块 XOR + f"] --> S3["挤出: 可任意长度输出<br/>⇒ SHAKE 天然是 XOF"]
    end
    subgraph JUZI_M["JuziHash-512 / -1024"]
        J1["填充: 零扩展 + 无条件长度块<br/>M‖0^z‖0^960‖len₆₄(ℓ)"] --> J2["吸收: 逐块 XOR + f"] --> J3["无挤出: 一次截断<br/>512: S0‖S1 ; 1024: S2‖S3‖S6‖S7"]
    end
```

| 模式属性 | SHA3/SHAKE | JuziHash-512 | JuziHash-1024 |
|---|---|---|---|
| 速率 | 1088 (SHA3-256) / 576 (SHA3-512) bit | 1024 bit | 1024 bit |
| 容量 | 512 / 1024 bit | 1024 bit | 1024 bit |
| 域分离 | 域后缀（1 个模式族派生 SHA3/SHAKE/RawSHAKE） | H(−1) 前缀 0x0200 vs 0x0400（规范明示"无独立终结域常数"） | 同左 |
| 填充 | pad10*1，原地并入数据块 | 零扩展 + **无条件附加长度块**（ℓ=0 也有） | 同左 |
| 输出 | 可变长（squeezing） | 固定 512 bit | 固定 1024 bit |
| 变体 | SHA3-224/256/384/512 + SHAKE128/256 | 仅 2 个实例 | 同左 |

三个值得注意的模式层差异：

1. **JuziHash 没有 XOF**。参考实现硬性拒绝任何非固定长度的输出请求。NGCC 公钥赛道对 512 位级 XOF 的刚需（进展页分析），在 JuziHash 当前设计下要么靠标准方追加 XOF 模式（海绵结构技术上可行），要么靠 SHAKE 类方案填补——这是它对"公钥赛道定调"价值的一个隐性折扣。
2. **长度块无条件附加**：短消息代价是固定的 2 次置换（数据块 + 长度块；H(0) 是预计算常量，规范 Appendix B 已列表）。对比 SHA3-256 处理 32 字节只需 **1 次** Keccak-f（单块吸收 + 挤出）。32 字节实测：JuziHash 132.9 k 周期 vs SHA3 标量约 2 k 周期——**结构劣势 ~2×（块数）叠加轮函数劣势 ~35×**。对 KEM/签名这类以短输入为主的场景，这是比长消息吞吐更重要的指标。
3. **1024 位实例不是海绵截断**，而是 full-state Davies–Meyer 类模式：容量支路前馈（新容量 = 旧容量 ⊕ Y容量），速率半支保留不输出——直接消灭长度扩展攻击，但也意味着它离开"海绵证明界"的庇护，需要 DM 类模式自己的归约证明。

---

## 4. 安全边界对比

| 安全属性 | SHA3-256 | SHA3-512 | JuziHash-512 | JuziHash-1024 |
|---|---|---|---|---|
| 通用碰撞界（容量/2） | 2¹²⁸（有证明） | 2²⁵⁶ | 2²⁵⁶（声明） | 2⁵¹²（声明） |
| 通用原像界（≈容量） | 2²⁵⁶ | 2⁵¹² | 2⁵¹²（声明） | 2¹⁰²⁴（声明） |
| indifferentiability | 2^(c/2) 及后续改进（有证明） | 同左 | 未公开证明 | 无海绵界（DM 模式） |
| 结构分析声称 | — | — | 8 轮 ≥200 活跃 S 盒（MILP，未验证） | 同左 |
| 公开分析积累 | **2008–2026，约二十年** | 同左 | **0（2026 首轮）**；JH 血统分析可部分借用 | 同左 |
| 最著名的减轮结果 | 减轮攻击止步个位数轮，全 24 轮无攻击 | 同左 | JH 家族：MILP MitM 原像 13/42 轮（李铮等，中国科学：信息科学 2026, 2³²⁰） | 同左 |

关键不对称：**Keccak 的安全论证 = 证明 + 二十年攻击压力测试；JuziHash 的安全论证 = 设计者 MILP 声明 + JH 血统信誉**。JuziHash-512 的通用界（容量 1024）其实比 SHA3-256（容量 512）强一倍——大容量是它真正的模式层优势——但"8 轮 ≥200 活跃 S 盒 → 24 轮安全"的跳跃需要独立验证，而且国内已经有现成的自动化 MitM 建模团队（EUROCRYPT 2023 sponge 原像攻击那批人，即把 JH-512 推到 13 轮的作者们），首轮评估期间的 dedicated analysis 不是假设而是日程表。

---

## 5. 工程实现属性对比

| 工程属性 | Keccak-f[1600] | P2048 |
|---|---|---|
| 表查 dependence | **无**（全位逻辑，天然抗缓存计时） | SubBytes 查表（参考实现 16-entry S4，数据相关索引；规范计时声明仅覆盖优化实现） |
| 位切片友好度 | ★★★★★（χ/θ/ρ/π 全是逐位逻辑） | ★★★☆☆（S 盒可位切片，MDS/BytePerm 需要重排） |
| AES 指令复用 | 无（不相干） | **MDS = 标准 AES MixColumns → AESENCLAST/vpshufb 技巧直接适用**（本库 sm4 已趟过同路） |
| 多缓冲并行 | keccakx4 4-way AVX2 已工程化（本库 mlkem/mldsa 采样在用） | 2048-bit 状态 = 恰好 32×64-bit = 1 组 ZMM 或 8×YMM；AVX2/AVX-512 位切片是规范声称的优化方向（未经独立验证） |
| 常量时间实现难度 | 低（无查表） | 中（查表版有缓存计时面；位切片版 CT 但需要重写） |
| 代码体积/表 | 极小（24 个轮常数） | 小（S4 16 字节 + 轮常数表） |

---

## 6. Keccak 同类候选全景（安全筛选后）

JuziHash 不是赛道上唯一的"置换+海绵"路线。35 个杂凑候选逐个核对 pseudocode 后，可按"像 Keccak 的程度"分档；harness 安全发现已否决的先剔除（完整发现清单见 [security/vulnerabilities.csv](https://github.com/ngcc-dev/ngcc-harness/blob/main/security/vulnerabilities.csv)，hash 赛道 30+ 条）。

### 6.1 结构性否决的 Keccak 类候选（排除）

| 候选 | 发现 | 结论 |
|---|---|---|
| CHIME (hash-26) | 不变子空间区分器（confirmed, runtime） | 碰撞界坍缩到 64/160 bit，**结构级否决** |
| Eijen (hash-09) | 全实现平凡碰撞 + 跨实例三块关系（confirmed ×2） | **否决** |
| Megascon (hash-18) / Mozi (hash-20) | 短消息时 384-bit 摘要是 512-bit 摘要的前缀（confirmed）；Megascon 的 AVX-512 优化列表 S 盒非单射 | 模式层缺陷 + 优化实现缺陷，降级 |

### 6.2 第一档：结构级同源（lane 排列 + χ 步）

keccakx4 的位切片 AVX2 经验对这一档**几乎可以平移**——χ 是纯位逻辑、lane 级并行结构与 Keccak 同构：

| 候选 | 状态 | 轮数 | 与 Keccak 的异同 | 模式 | XOF | 64 KiB 实测 | 安全发现 |
|---|---|---|---|---|---|---|---|
| Laurus (hash-14) | 1600 = 5×5×64 | 16 | ι/χ/θ/π 四步齐全，**π 与 Keccak 完全相同**，χ 同为逐平面 5-bit 布尔方程；θ 换成逐平面带旋转参数，轮常数源换成 e | 变体 sponge（旋转反馈） | ✅ | 2.15 M (0.77×) | ⚠ c=1024 时丢失函数域分离（hash-14-1，-1024 实例受影响） |
| Litchi (hash-15) | 1600 = 5×5×64 | 16 | **与 Laurus 共用同一置换 P**（逐字节 diff 一致），仅模式不同（容量支路 DM 前馈） | Sponge-FP | ✅ | 2.06 M (0.74×) | ✅ 无 |
| Thunder (hash-33) | 1600 = 5×5×64 | 12 | 规范原文自称 **"Keccak-p-shaped"**：ψ∘π∘θ∘ρ∘ι，非线性层换成度 3 的 ψ，θ 改双列奇偶 | Sponge-F（c=h+64） | ✅ | 2.13 M (0.76×) | ✅ 无 |
| QILIN (hash-23) | 3136 = **7×7**×64 | 12–16 | Keccak 的 5×5 泛化到 7×7 lane，448 个 7-bit χ 型 S 盒位切片并行 | 纯海绵（c=2h） | ❌ | 3.12 M (1.12×) | ✅ 无 |

### 6.3 第二档：同门但有改动

- **ZC-DM / ZC-DMC / ZC-EDMC** (hash-30/31/32)：置换是 "scaled-up **Xoodoo**"（Xoodyak 同门，Daemen 学派），3-plane 状态（1280/1536 bit）、逐列 χ（5-bit/3-bit）、12 轮，海绵+Davies–Meyer 前馈。**全场最快的置换类候选**（0.16× pseudoXOF，约 2–3 cpB）。⚠ 但有三条发现：Lead 级"条件 2²⁸⁸ 碰撞估计"（DM/DMC/EDMC 各一条）+ ZC-1536 跨域区分器（confirmed），且轮常数表实现与规范不一致（6/12 位置错位，按规范写不出 KAT）。
- **Megascon/Mozi** 的模式骨架（前馈海绵）与 Litchi 同源，2048-bit 位切片布尔 S 盒（8-bit chichi / 4-bit S 盒 + MDS），哲学上与 Keccak 一致（全位逻辑、无查表），但见 6.1 的模式层缺陷。

### 6.4 第三档：仅海绵模式相似，轮函数不同

- **Dragon** (hash-07)：1600-bit 5×5 lane 排列形似，但轮函数是纯 ARX（mod-2⁶⁴ 加法+旋转，Diag/Col 双轮换），无 χ。Sponge-F 模式，**无任何发现**，XOF 齐备（唯一逐 bit 部分字节输入处理正确的候选之一）。
- **Duet** (hash-08)：双分支交替海绵（每块两次串行置换），无发现。

### 6.5 筛选后 survivors

**Litchi、Thunder、QILIN、Dragon、Duet**（外加无发现的 LLH——位切片超 S 盒、低延迟定位、无 XOF，路线自成一派；以及非 Keccak 类但同样零发现的 Cuishen、XRH-1/2）。若 NGCC 想要一个"中国的 Keccak"（海绵 + 位逻辑置换 + XOF 齐备 + SIMD 优化路径现成），**Thunder 和 Litchi 结构上最接近**——二者性能都在 pseudoXOF 的 0.75× 左右，离 Keccak 标量的 9–10 cpB 不远，且共享 5×5×64 lane 结构使 keccakx4 式多缓冲/位切片优化的迁移成本最低。

共性短板（相对 Keccak 本尊）：**轮数贴着论证需求设计**（12–20 轮 vs Keccak 24 轮的一倍冗余），且**普遍用容量前馈换速率**（c=h+64 而非 c=2h）——离开经典海绵证明界，依赖 Sponge-F/DM 类模式的专用归约。

---

## 7. 对 NGCC 选型的含义（简评）

1. **哈希赛道决定公钥赛道**，而 ICCS 占位 XOF（SM3 基）在 42.5 cpB（512-bit 输出）的实测水平说明"新 XOF"的替换动机不只是安全也是性能——JuziHash 若位切片优化兑现 2–4 cpB，反而比占位 XOF 快一个量级，这是它比"更慢的现标准"更强的卖点（占位函数细节见 7.1）。
2. JuziHash 的两个结构性短板在选型时都真实存在：**无 XOF 模式**（需标准方追加）和**短消息 2 次置换**（协议化使用场景的固定税）。
3. 对实现方（本库视角）：若 JuziHash 定标，Keccak 侧的 keccakx4 多缓冲经验不可平移（轮函数形状不同），需要的是"AES 轮函数 + 位切片"这条本库在 sm4/SM3 上都积累过的路——工程上可做，但要从头写。

### 7.1 什么是 ICCS 占位 XOF（pseudoXOF）

杂凑赛道未定标前，119 个公钥提交统一调用 ICCS 官方 API 包（`api/auxfunc.c`）的 SM3 基占位函数写规范、跑 KAT、测性能；定标后整体替换——届时所有公钥候选的 KAT、性能占比、安全证明都要重做。

| 占位函数 | 实际构造 | 实测 |
|---|---|---|
| `sm3hash(256,…)` | 标准 SM3（GB/T 32905-2016） | 21.1 cpB |
| `pseudohash(512/768/1024,…)` | HMAC-SM3 链式拉伸，源码内硬编码 64 字节密钥 = SM3("3.14159265358979")‖SM3("2.71828182845904")（π 和 e），域前缀 0x0200/0300/0400 | 42.7–43.1 cpB |
| `pseudoXOF(outlen,…)` | **SM2 标准的 KDF**（GB/T 32918.4-2016 §5.4.3）：output = SM3(msg‖ct₃₂) 逐计数器拼接，每 32 字节一次独立 SM3 调用 | 42.5 cpB @512 |

要点：pseudoXOF 是计数器模式 KDF 当 XOF 用——**输出长度必须一次给定，无 streaming 接口**，每 32 字节付一次完整 SM3 压缩，且无域分离设计。占位函数是逐位接口（`msg_len_bits`），候选必须把消息填到 bit 精度。

harness 统计的调用图可达性：**67 个候选 ICCS-only、7 个 bypass（自带 Keccak/SM3）、6 个混用**。典型：Aigis-Sig+ 规范写 SHA3/SHAKE，比赛构建下自带 `fips202.c` 编译了却不可达——签名耗时 **64% 花在占位函数上**（性能表里每个操作后的 `(xx%)` 就是这个份额）；OPS 的官方优化版 auxfunc 甚至自带 `pseudoXOF_4x` AVX2 四路并行——ICCS 自己也知道太慢。

**对相对排名的影响**：占位函数被替换后各候选会出现一次不均匀的"免费"跳变——hash 占比高的候选（CEDRUS 99%、Origami 100%、COMPASS 95%+）受益最大，占比低的（UVW 1%）几乎无感。这也定量化了候选的准入门槛：SHAKE 水平（标量 9–10 cpB）已是占位函数的 1/4，位切片新哈希（2–4 cpB）是 1/10；反过来若定标一个 348 cpB 的候选则是**恶化 8 倍**。

---

## 8. 参考

- [NGCC harness hash-13（JuziHash）](https://github.com/ngcc-dev/ngcc-harness/tree/main/hash-13)：spec PDF、逐行核对报告（实现与规范零偏差）、KAT、性能实测
- [FIPS 202: SHA-3 Standard: Permutation-Based Hash and Extendable-Output Functions](https://csrc.nist.gov/pubs/fips/202/final)
- 李铮等，基于MILP的JH-512杂凑函数中间相遇原像攻击：突破13轮，中国科学：信息科学 2026, 56(4): 868–883, [doi:10.1360/SSI-2025-0389](https://doi.org/10.1360/SSI-2025-0389)
- gmsm wiki：[国密PQC进展](https://github.com/emmansun/gmsm/wiki/国密PQC进展)
- 本库实现：`gmsm/sm3`（SM3 及多缓冲）、`gmsm/internal/keccakx4`（4-way Keccak AVX2，mlkem/mldsa 采样在用）

---

*最后更新：2026-10-12。性能数据随实现迭代会过时，引用前请重新实测。*
