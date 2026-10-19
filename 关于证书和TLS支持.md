# 关于证书和TLS支持

本文介绍 gmsm 在**证书（smx509）** 与 **TLS** 两方面的支持现状与设计取舍。证书部分重点说明 smx509 的实现方式及其维护模式的演进。

## 证书：smx509

smx509 是 Go 标准库 `crypto/x509` 的**完整扩展实现**（clean fork），在保持标准库全部能力（证书/CSR/CRL 的解析、生成、链构建与验证、系统根证书加载等）的基础上，增加了国密与后量子算法支持，实现符合《GM/T 0015-2012 基于 SM2 密码算法的数字证书格式规范》。

### 支持范围

* **签名算法**：`SM2WithSM3`，以及标准库原有的 RSA / ECDSA / Ed25519 系列，并扩展了 PQC 签名 `MLDSA44/65/87`（FIPS 204）与 `SLHDSASHA2*` / `SLHDSASHAKE*`（FIPS 205）；
* **证书格式**：SM2 公钥证书的解析与生成，证书策略使用独立的 `OID` 类型表示（对应 golang issue #60665 引入的 `x509.OID` 设计）；
* **私钥与封装**：PKCS#8 中 SM2 / ML-DSA / SLH-DSA 密钥的编解码，SM4-CBC 的 PEM 加密（`PEMCipherSM4`）；
* **根证书**：各平台系统根证书加载（darwin/linux/windows 等，基于标准库 root 机制移植）；
* **国密特有扩展**（独立扩展文件）：
  * `csr_rsp.go` — 《GM/T 0092-2020 基于 SM2 密码算法的证书请求语法规范》中的 CSRResponse：签名证书 + 加密证书 + 加密私钥的**双证书**应答；
  * `cfca_csr.go` — 与 CFCA SADK 互操作的 CSR 生成与解析；
  * `explicit_curves.go`、`verify_digest.go` 等独立扩展；
* **测试**：标准库 x509 测试用例（patch 后同步），另引入 Netflix BetterTLS（pathbuilding、nameconstraints 套件）、PKITS、RFC 9881/9909 一致性测试等。

### 维护模式的演进

smx509 早期的实现方式是"寄生"于标准库：定义非别名类型覆盖标准库实现：

```go
// A Certificate represents an X.509 certificate.
type Certificate x509.Certificate

// CertificateRequest represents a PKCS #10, certificate signature request.
type CertificateRequest x509.CertificateRequest

type RevocationList x509.RevocationList
```

这种方式的优点是新类型可以覆盖旧方法、添加新方法，且无需立刻复制 `x509` 的完整实现。缺点也很明显：

* 需要显式转换才能在 smx509 类型与 `x509` 类型之间互操作；
* 若 `x509` 相应结构存在**私有字段**（直接或间接）而扩展实现必须访问，就会产生可访问性问题；
* 一旦标准库在相关结构中引入新字段（如 Go 引入 `Policies []OID`、`x509.OID` 类型后，`x509` 内部大量直接访问 `der` 字段），手工维护的 smx509 就很难跟上，逐字段同步的改动量和维护成本越来越大。

随着 gmsm 还要在证书中支持 PQC 签名算法，这条路线难以为继。[Issue #527](https://github.com/emmansun/gmsm/issues/527)（2026 年 6 月，随 v0.44.0 完成）对 smx509 做了**维护模式重构**，核心思想是：

> 把 `smx509/` 目录下的常规 `.go` 文件视为**构建产物**；把补丁文件、基线快照和构建脚本视为真正的**源代码**。

即抛弃"类型别名 + Fallback 调用标准库公开方法"的模式，转向"标准库纯净分支 + 自动化 Patch"的工业化模式。

#### 新架构：clean fork + 声明式 patch

新 smx509 是一个**完全自闭环的标准库变体**：直接拷贝某个 Go 版本的 `crypto/x509` 作为基线，并把国密/PQC 逻辑直接融入其内部（`verify.go`、`parser.go` 等），不再调用标准库公开方法兜底。标准库依赖的 internal 包（如 `internal/godebug`）拷贝到 gmsm 仓库的 `internal/` 目录并重写 import 路径。

维护基础设施位于 [scripts/smx509/](https://github.com/emmansun/gmsm/tree/main/scripts/smx509)：

| 内容 | 说明 |
| --- | --- |
| `baseline/` | Go 标准库基线快照（`.go.txt`，提交到 git，与 CI runner 的 Go 版本解耦） |
| `patches/` | 源码补丁，由 `gen_patches.go` 自动生成：`001-root-platform`（平台 root 桩）、`010-sm2-pqc-core`（SM2 + PQC 核心集成）、`020-pkcs-keys`（PKCS#8 国密密钥）、`030-sm4-pem`（SM4 PEM 加密）、`100-extensions`（cfca_csr、csr_rsp、explicit_curves、verify_digest 等扩展文件） |
| `test-patches/` | 测试补丁（testenv 桩、pkix Name.String 格式兼容等），由 `gen_test_patches.go` 生成 |
| `sync.ps1` | 同步脚本：stdlib → baseline / smx509，支持 `-NoPatch`、`-TestOnly`、`-DryRun` |

**patch = `smx509/` 与 `baseline/` 的 diff**。任何时候运行 `gen_patches.go`，输出都应与 `patches/` 目录一致，CI 在每次 PR 时自动检查该一致性。

日常维护有三种工作流：

1. **直接修改**：编辑 `smx509/` 下的源文件 → `go build` → 重新生成补丁 → 提交（开发者像普通 Go 代码一样开发，补丁由工具反向生成，绝不手写 `.patch` 文件）；
2. **Go 小版本升级**：更新 baseline → 重新同步 → 补丁通常无冲突直接重放 → 重新生成并验证；
3. **Go 大版本升级**：更新 baseline → 分析标准库变化 → `sync.ps1` 同步并逐个解决补丁冲突（context shift / semantic overlap / 重构等，处理指南见其 README）→ 重新生成源码与测试补丁 → 全平台编译 + 全量测试。

冲突解决时必须保留的"不变量"（SM2/PQC/SM4 逻辑清单）已在脚本 README 中显式列出，例如 `oidSignatureSM2WithSM3`、`SM2WithSM3` 签名分支、`MLDSA*`/`SLHDSA*`、`PEMCipherSM4`、PKCS#8 各国密分支、`CheckSignatureWithDigest` 的 SHA1 拒绝逻辑等。

#### 兼容性变化

重构后 smx509 的类型**不再是**标准库 `x509` 类型的别名。若外部模块需要与标准库 `crypto/x509` 交互，应通过序列化/反序列化（DER、PEM）或显式转换函数处理，这是有意的 breaking change。

### 周边包

* **pkcs7** — 基于 mozilla-services/pkcs7（已归档）扩展，符合 RFC 2315，支持国密算法的加密消息语法；
* **pkcs8** — 基于 youmark/pkcs8 扩展，符合 RFC 5208 / RFC 5958 的国密私钥封装；
* **cfca** — 与 CFCA SADK 的互操作：SM2 私钥和证书封装（PKCS#12_SM2 格式）、信封加密与数字签名、CSR 生成与解析、私钥解密；
* [go-pkcs12](https://github.com/emmansun/go-pkcs12)（独立仓库）— SSLMate/go-pkcs12 的国密分支；
* [mksmcert](https://github.com/emmansun/mksmcert)（独立仓库）— mkcert 的国密分支，用于生成 SM2 私钥和开发测试证书。

## TLS

gmsm 本身**不提供完整的 TLS 协议栈**，而是两条互补的路线：传输层密码协议 TLCP 走第三方实现，TLS 1.3（RFC 8998）提供可嵌入标准库风格的密码原语。

### TLCP（GB/T 38636-2020）

推荐使用第三方实现 [Trisia/TLCP (gotlcp)](https://github.com/Trisia/gotlcp)，其底层大量复用 gmsm。

其中 `ECC_SM4_GCM_SM3`、`ECC_SM4_CBC_SM3` 套件经过互操作测试；`ECDHE_SM4_GCM_SM3`、`ECDHE_SM4_CBC_SM3` 套件没有通过互操作测试——目前没有可信的互操作测试目标，规范对相关细节的描述也不够清晰。

### TLS 1.3（RFC 8998）

[ShangMi (SM) Cipher Suites for TLS 1.3](https://www.rfc-editor.org/rfc/rfc8998) 方面，gmsm 提供的是**密钥交换与密码套件原语**，设计目标是可以像标准库那样融入 Go `crypto/tls`：

* **SM4-GCM / SM4-CCM**：`cipher` 包提供 RFC 8998 附录 A 测试向量验证的 SM4-GCM、SM4-CCM 实现；
* **curveSM2 命名组**：`ecdh` 包提供类似 Go 标准库 `crypto/ecdh` 的接口，支持 SM2 曲线的 ECDH 与 SM2MQV 密钥协商（无 `big.Int` 依赖）；
* **tls13 包**：提供 TLS 1.3 named group 的密钥交换原语（`KeyExchange` 接口），包括：
  * 纯 ECDH 组：X25519、P-256/384/521，以及 **curveSM2（0x0029，RFC 8998）**；
  * 混合后量子组（[draft-ietf-tls-hybrid-design](https://datatracker.ietf.org/doc/draft-ietf-tls-hybrid-design/)）：`X25519MLKEM768`（0x11ec）、`SecP256r1MLKEM768`（0x11eb）、`SecP384r1MLKEM1024`（0x11ed），以及国密 **`SM2MLKEM768`（0x11ee）**——SM2 ECDH 与 ML-KEM-768 的混合密钥交换。

之所以维持"原语而非完整协议栈"的路线：单独维护一个完整 TLS 实现成本太大，而使用范围不广；以原语形式提供，则基于 Go 1.19+ `crypto/tls` 结构裁剪定制 TLS 1.3 协议栈（如 gotlcp 的做法）可以直接取用。

## 参考

* [Issue #527: smx509: 维护模式重构](https://github.com/emmansun/gmsm/issues/527)
* [scripts/smx509 维护工具 README](https://github.com/emmansun/gmsm/tree/main/scripts/smx509)
* [RFC 8998: ShangMi (SM) Cipher Suites for TLS 1.3](https://www.rfc-editor.org/rfc/rfc8998)
* GB/T 38636-2020《信息安全技术 传输层密码协议》（TLCP）
* golang issue [#60665 crypto/x509: introduce new robust OID type](https://github.com/golang/go/issues/60665)
