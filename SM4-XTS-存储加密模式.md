# SM4 XTS：存储加密模式的实现与优化

XTS 是磁盘/扇区加密的事实标准工作模式：BitLocker、VeraCrypt、cryptsetup、TCG Opal 自加密盘都用它。gmsm 从 v0.20.0 起为 SM4 提供了完整的 XTS 支持——包括 IEEE 1619 与 GB/T 17964-2021 两个变体、五个架构的汇编优化，以及一批耐人寻味的历史 bug。本文基于 [cipher/xts.go](https://github.com/emmansun/gmsm/blob/main/cipher/xts.go)、[internal/cipher/xts](https://github.com/emmansun/gmsm/tree/main/internal/cipher/xts) 与 [internal/sm4](https://github.com/emmansun/gmsm/tree/main/internal/sm4) 的当前实现（2026-10），讲清楚标准差异、优化手段、测试体系与踩过的坑。

> **与官方使用文档的分工**：API 用法、密钥格式、其他工作模式（GCM/HCTR/BC 等）的介绍见 [docs/sm4.md](https://github.com/emmansun/gmsm/blob/main/docs/sm4.md)。本文聚焦 XTS 的**标准背景、实现与优化细节、测试覆盖和已知问题**。

## XTS 是什么

XTS = XEX 可调分组密码（tweakable block cipher）+ 密文挪用（CTS），源于 Rogaway 的 XEX 构造。对数据单元（扇区）的第 $i$ 个 16 字节块：

$$C_i = E_{K_1}(P_i \oplus T_i) \oplus T_i, \qquad T_i = T \cdot \alpha^i$$

其中 $K_1$ 是数据密钥， $K_2$ 是独立的 tweak 密钥， $T = E_{K_2}(\mathrm{tweak})$， $\alpha$ 是 $\mathrm{GF}(2^{128})$ 上的乘 $x$ 运算。tweak 逐块演化，使相同扇区内相同明文块产生不同密文；密文挪用让数据单元不必是 16 的整数倍。XTS **不提供完整性保护**——密文可被按块翻转/交换而解密者不可察觉，这是它的固有属性而非实现缺陷。

## 标准支持

| 标准 | 内容 | 与 gmsm 的关系 |
| --- | --- | --- |
| IEEE Std 1619-2007 | XTS-AES 原始定义 | `NewXTS*` 系列，向量取自其附录 B |
| IEEE Std 1619-2018 | 数据单元 ≤ $2^{20}$ 块由"建议"升为强制 | 实现天然满足（16 MiB 上限） |
| IEEE Std 1619-2025 | 引入 key scope（密钥管辖范围）概念 | 有争议，见下文 |
| NIST SP 800-38E（2010） | 认可 XTS-AES 用于存储设备 | 引用 1619-2007 |
| NIST SP 800-38E r1（草案，2026-09） | 改为引用 1619-2025，明确 key-scope、CTS 字节序等 | 草案评论期至 2026-10-16 |
| GB/T 17964-2021 | 国标分组密码工作模式，XTS 为其中之一 | `NewGBXTS*` 系列，向量取自附录 B.7 |

### 国际标准与国标的一个关键差异

两个标准使用**同一个**不可约多项式 $x^{128} + x^7 + x^2 + x + 1$，但 128 位 tweak 到字节的**位序约定相反**：

- IEEE 1619：每个字节内 LSB 在前（小端位序），乘 2 是整块**左移**，溢出回填 `0x87`；
- GB/T 17964-2021：每个字节内 MSB 在前（大端位序），乘 2 是整块**右移**，溢出回填 `0xE1`。

gmsm 在 [internal/cipher/xts/xts.go](https://github.com/emmansun/gmsm/blob/main/internal/cipher/xts/xts.go) 的 `mul2Generic` 中用 `isGB` 标志同时实现了两种位序。**两种变体的输出互不兼容**——同一密钥同一输入在两种约定下密文完全不同，选错构造函数不会报错，只会得到与对端不一致的密文。GB 版的乘 2 恰好与 GCM/GHASH 的 $x$ 乘法同形，这一点后来被汇编优化直接复用。

tweak 输入方面：IEEE 以扇区号作为 128 位小端整数（gmsm 的 `WithSector` 用 `LEPutUint64` 写入低 8 字节）；GB 标准直接接受 16 字节 tweak，gmsm 提供原始 tweak 字节的构造函数。

### 关于 IEEE 1619-2025 与 SP 800-38E r1

2025 年发布的 IEEE 1619-2025 引入了 **key scope**（限制同一密钥可加密的数据量）要求，cryptsetup 团队 2025 年的分析论文指出该变更会让绝大多数现有实现不合规且理由未充分披露；NIST 于 2026-09 发布 SP 800-38E r1 草案改为引用 1619-2025 并澄清 CTS 字节序约定。gmsm 目前实现的是经典 1619-2007/2018 语义，跟进新标准前 API 面预计会有变化。

## 实现结构

### API 面

`cipher` 包提供 8 个构造函数：GB/非 GB × 加密/解密 × 任意 tweak/扇区号，统一返回 `cipher.BlockMode`。两个密钥分开传入（不采用 IEEE 的 32/64 字节拼接格式）：

```go
enc, err := cipher.NewXTSEncrypterWithSector(sm4.NewCipher, key, tweakKey, sectorNum)
enc.CryptBlocks(ciphertext, plaintext) // 一个数据单元一次调用
```

内部通过 `xtsEncAble`/`xtsDecAble` 接口探测：若底层分组密码有汇编优化路径（SM4 有），则先用 $K_2$ 把 tweak 加密成 `encryptedTweak` 传下去—— $E_{K_2}$ 在构造时只算一次，之后整个数据单元的处理完全在汇编里完成。

### 双层架构

- **纯 Go 通用层** [internal/cipher/xts](https://github.com/emmansun/gmsm/tree/main/internal/cipher/xts)：任何 16 字节分组的密码都能用（测试里拿 AES 走这条路）。逐块 XEX、尾部 CTS、`mul2Generic` 双位序，以及支持批量预计算 tweak 的 `doubleTweaks`（amd64/arm64/riscv64/ppc64x/s390x 各有汇编版）。
- **SM4 专属汇编层** [internal/sm4](https://github.com/emmansun/gmsm/tree/main/internal/sm4)：`sm4_xts.go`（amd64/arm64 AESNI 内核）与 `sm4ni_xts.go`（arm64 SM4-NI / riscv64 ZVKSED），把 tweak 异或、分组加密、tweak 演化、CTS 挪用**全部融合**进一段汇编，Go 侧只剩参数校验。

### 平台覆盖

| 架构 | 内核 | 批大小 | 特点 |
| --- | --- | --- | --- |
| amd64 | SSE AESNI / AVX2 / GFNI | 4/8/16 块 | AVX2 路径复用 GCM 的 LE↔BE 翻转与转置宏 |
| arm64 | AESNI / SM4-NI | 4/8 块 | GB 变体用"延迟乘 2"优化（见下） |
| riscv64 | ZVKSED RVV | 向量长度自适应 | 对 VLEN > 128 有专门处理（曾是 bug 源） |
| ppc64x / s390x | 通用 `doubleTweaks` 汇编 + 纯 Go 主体 | — | tweak 预计算加速 |

## 性能优化方法

以 [xts_amd64.s](https://github.com/emmansun/gmsm/blob/main/internal/sm4/xts_amd64.s) 为例，核心手法有四类：

1. **tweak 表预计算**。每批开始前在栈上生成 4/8/16 个连续 tweak（`prepare8Tweaks`/`avxPrepare16Tweaks`），批内的乘 2 全部摊销；单块兜底路径才用内联 `mul2Inline` 逐块演化。
2. **融合批处理内核**。AVX2 路径一次处理 16 块：加载 → 异或 tweak → 字节翻转（LE→BE，SM4 是字节序敏感的）→ 4×4 字转置 → GFNI 或 AVX2 的 16 块 SM4 内核 → 逆变换 → 异或 tweak → 存储。翻转/转置宏与 GCM 实现共享。
3. **GB 变体的延迟乘 2**（arm64）。利用 GB 乘 2 与 GCM 同形的特点，连续两个块共用批处理，然后把两次 GF 倍增合并——提交 780202e1 的注释给出了不变式：进入时 `TW0=T[n], TW1=T[n+1]`，处理两块后 `TW0←MUL2(TW1)=T[n+2]`，`TW1←MUL2(TW0)=T[n+3]`。
4. **解密批的余量守卫**。解密的 CTS 尾部只能处理"0 块或恰好余 16..31 字节"，因此汇编在消费 128/64 字节大批之前先检查"扣掉这批后余量是否仍是 0 或 ≥16"，不满足就提前落到小批，避免产生无法处理的尾巴。

实测数据（i7-13700，Windows，Go 1.26.9，AVX2+GFNI 路径，`NewXTSEncrypterWithSector` + SM4）：

| 数据单元 | 512 B | 4 KiB | 64 KiB | 1 MiB |
| --- | --- | --- | --- | --- |
| 吞吐 | 605 MB/s | 467 MB/s | 513 MB/s | 574 MB/s |

典型 4 KiB 扇区下约 470 MB/s，瓶颈在 SM4 分组内核本身而非 XTS 包装（tweak 异或与演化约占一位数百分比）。注意 XTS 与 GCM 一样是逐数据单元的有状态 `BlockMode`，**非并发安全**，多扇区并行应各自构造或加锁。

## 测试覆盖

gmsm 对 XTS 的测试是全库最密集的模式之一，分五层：

1. **官方向量**：`TestXTSWithAES` 用 IEEE P1619/D16 附录 B 的 XTS-AES 向量走纯 Go 通用路径（借 `crypto/aes` 验证与分组算法无关的正确性）；`TestGBXTSSample` 覆盖 GB/T 17964-2021 附录 B.7 的全部官方向量（16..192 字节多种长度）。
2. **SM4 版同构向量**：与 IEEE 附录 B 同构的 XTS-SM4 向量（32 字节、512 字节数据单元、非整块长度等）。
3. **边界长度矩阵**：32 个精心挑选的长度（16, 17, ..., 127, 128, 129, 131, ..., 145），每个长度 × 两种 tweak 变体 × 非就地/就地/连续分块调用，且先用参考实现自检再与优化实现比对——这正是抓出下文并发 bug 的测试。
4. **tweak 单元测试**：`xts_tweak_test.go` 对边界 tweak（全 0、全 1、`0x8000…`、`…0001` 等）连续乘 2 共 256 步与通用实现比对，另用 `0xa5` 哨兵字节检查输出缓冲不越界。
5. **差分与 CI 矩阵**：`diff_xts_*_test.go` 把各平台内核纳入 difftest 框架互相校验；CI 用 `DISABLE_*` 环境变量矩阵覆盖每条分派路径。

本机（i7-13700）实测 `go test ./cipher -run XTS` 全部通过。

## 易错点与历史 bug

XTS 的状态机（tweak 演化 + CTS + 批处理边界）天然易错，gmsm 的修复史就是一部教材：

- **并发批吃掉 CTS 块**（87878be5，2026-09-30）。通用层解密路径在批处理后可能只余不足 16 字节，而 CTS 需要借用最后一个完整块的明文；修复是批处理前增加 `len < batchSize+blockSize && len % blockSize != 0` 的提前退出。
- **并发批大小越界**（fe5e24c8，2026-09-30）。`EncryptBlocks(ciphertext, ciphertext)` 在余量小于批大小时会把越界数据交给并发内核；修复为显式切片 `[:batchSize]`，并在测试里让假并发内核对批大小 panic 以防回归。
- **RVV 向量长度陷阱**（a179e573、1c704cca、7638bfa0，2026-09/10）。riscv64 的 `mul2Asm` 在 VLEN > 128 时，向量寄存器高位残留数据会参与异或导致 tweak 损坏；修复用 `VSETIVLI` 把有效元素数临时压到 1/4 再做归约异或。`doubleTweaksAsm` 也有同款修复（9282331b、bb271106）。
- **arm64 与缓冲区重叠**：c48fb3c6 修复 arm64 XTS bug；c8b400a1 修复入参缓冲区重叠判断。
- **过时的注释**：`xts.go` 的注释称"数据单元必须是 16 字节的倍数且小于 $2^{24}$ 字节"，但实现（及其测试）支持任意 ≥ 16 字节长度——前者是注释错误，后者正是 $2^{20}$ 块 = 16 MiB 的标准上限。

**使用者侧的易错点**：

- **tweak 复用**是 XTS 最危险的误用：同一 tweak 输入下，相同明文块得到相同密文，泄露模式与 ECB 类似。扇区号必须唯一且稳定（同一扇区重写用同一号是正确的，不同扇区共用就是错的）。
- **不提供认证**：需要防篡改时叠加独立的 MAC，或考虑 GB/T 17964-2021 中的 HCTR 宽块模式（注意其原论文规范与安全证明各有一个已知 bug，见 [docs/sm4.md](https://github.com/emmansun/gmsm/blob/main/docs/sm4.md) 的讨论）。
- **密钥不可复用**： $K_1$ 与 $K_2$ 必须独立，XTS 的安全证明依赖两密钥分离。
- **非并发安全**：一个 `BlockMode` 实例持有演化中的 tweak 状态。
- **缓冲区规则**：dst 与 src 必须完全重叠（就地）或完全不重叠。

## 参考

1. IEEE Std 1619-2007 / 1619-2018 / 1619-2025, *Standard for Cryptographic Protection of Data on Block-Oriented Storage Devices*
2. [NIST SP 800-38E](https://csrc.nist.gov/pubs/sp/800/38/e/final) 及 [r1 草案公告](http://csrc.nist.gov/News/2026/nist-releases-sp-800-38er1-for-comments)
3. GB/T 17964-2021《信息安全技术 分组密码算法的工作模式》附录 B.7
4. P. Rogaway, [Efficient Instantiations of Tweakable Blockciphers and Refinements to Modes OCB and PMAC](https://www.cs.ucdavis.edu/~rogaway/papers/xex.pdf)（XEX/XTS 的理论基础）
5. [XTS mode revisited: high hopes for key scopes?](https://arxiv.org/html/2502.18631v2)（cryptsetup 团队对 1619-2025 key scope 的分析）
6. M. Ball et al., *The XTS-AES disk encryption algorithm and the security of ciphertext stealing*, Cryptologia 36(1), 2012
