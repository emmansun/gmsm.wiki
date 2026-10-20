# gmsm Wiki

**[gmsm](https://github.com/emmansun/gmsm)** 是一个纯 Go 语言实现的中国商用密码（国密）算法库，覆盖 SM2/SM3/SM4/SM9/ZUC 及后量子密码（ML-KEM/ML-DSA/SLH-DSA）。无 CGO 依赖，无外部链接库，并针对 amd64 / arm64 / riscv64 / loong64 / ppc64x 等架构做了 SIMD 与密码扩展指令级的深度优化。

- 主仓库：<https://github.com/emmansun/gmsm>
- 本 Wiki 收录：各算法的实现与优化笔记、平台指令集适配、密码学数学基础、工程实践与安全专题。

---

## 总体性能现状

在 AMD64 架构下，SM2/SM3 的性能已经和主流 NIST P256 / SHA-256 相差不大（若 AMD64 全面启用 [SHA 指令扩展](https://en.wikipedia.org/wiki/Intel_SHA_extensions)，SM3 与 SHA-256 的差距会显著扩大，参见 [crypto/sha256: add sha-ni implementation](https://github.com/golang/go/commit/1a64574f42b95594cf9c8a12e9ca13d75585429c)）。

而 SM4，以往由于 CPU 指令级别差距，AES 具有明显优势。随着 Intel 最新 CPU（Lunar Lake/Arrow Lake、Xeon 6+ Clearwater Forest）开始原生提供 SM4-NI 指令（AMD 尚未跟进），SM4 的硬件加速吞吐量有望迎来质的飞跃；不过 gmsm 中对应的 amd64 实现尚在 [`amd64-sm3sm4ni` 分支](https://github.com/emmansun/gmsm/issues/514)，未合入主分支，arm64 的 SM4-NI 则已合入。

## 各算法架构优化总表

|         | amd64 | arm64 | riscv64 (*3) | loong64 (*4) | ppc64x (*1) | s390x |
| ------- | ----- | ----- | ------------ | ------------ | ----------- | ----- |
| **SM2**   | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| **SM3**   | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| **SM4**   | ✔ | ✔ | ✔ (*6) | ✔ (*5) | ✔ | ✘ |
| **SM9**   | ✔ | ✔ | ✔ | ✔ | ✔ | ✘ (*2) |
| **ZUC**   | ✔ | ✔ | ✔ (*7) | ✘ | ✔ | ✘ |
| **MLKEM** | ✔ | ✔ | ✔ | ✔ | ✔ | ✘ |
| **MLDSA** | ✔ | ✔ | ✔ | ✔ | ✘ | ✘ |

**注1**：ppc64x 主要指 ppc64le，因为 ppc64 相对老旧。  
**注2**：s390x 的 SM9 优化基于现实需求没有实现。  
**注3**：riscv64 的 SM2 优化需要 Zbb（Bitmanip）、M（Multiply/Divide）。SM3/SM4/ZUC 需要 [RISC-V Cryptography Extension](https://github.com/riscv/riscv-crypto) 指令支持。  
**注4**：loong64 的 SIMD 支持（LSX/LASX）需要 Go 1.25+，LSX/LASX 支持在 v0.44.0+ 发布（代码实现可参考 [loong64 分支](https://github.com/emmansun/gmsm/tree/loong64)）。  
**注5**：从 v0.44.0 开始支持 LASX 向量化查表方案，只对 ECB/CBC 解密/CTR 等可并行的模式有效。  
**注6**：SM3-NI（`Zvksh` `Zvkb`）、SM4-NI（`Zvksed` `Zvkb`）实现，需要 Go 1.27+。  
**注7**：EEA 需要 `Zvkned`、`Zbb`，EIA 需要 `Zvbc`，都需要 Go 1.27+。  

## SM4 架构优化表（以后重点关注 riscv64）

|             | amd64 | arm64 | ppc64x | s390x | riscv64 | loong64 |
| ----------- | ----- | ----- | ------ | ----- | ------- | ------- |
| **AESNI**   | ✔ | ✔ | ✔ | ✘ | ✘ | ✘ |
| **GFNI**    | ✔ | ✘ | ✘ | ✘ | ✘ | ✘ |
| **SM4NI**   | ✔ (*2) | ✔ | ✘ | ✘ | ✔ (*1) | ✘ |
| **向量查表** | ✘ | ✘ | ✘ | ✘ | ✘ | ✔ |

**注1**：SM4-NI 实现，需要 Go 1.27+，当然硬件也要支持 `Zvksed` 和 `Zvkb` 扩展。  
**注2**：SM4-NI 实现，尚未合入主分支（[internal/sm4: amd64 sm4-ni](https://github.com/emmansun/gmsm/issues/514)）。

---

## 算法导航

### SM2（椭圆曲线公钥密码）

| 页面 | 内容 |
| ---- | ---- |
| [SM2性能优化](SM2性能优化) | SM2 实现及优化总体思路 |
| [SM2性能优化（续）](SM2性能优化（续）) | 优化的后续演进 |
| [SM2加解密性能](SM2加解密性能) | 加解密路径的性能分析 |
| [SM2-WWMM](SM2-WWMM) / [SM2-WWMM (2)](SM2-WWMM-(2)) | Montgomery Friendly 模乘（MFMM）与域运算优化 |

### SM3（杂凑函数）

| 页面 | 内容 |
| ---- | ---- |
| [SM3性能优化](SM3性能优化) | SM3 实现及优化 |
| [SM3中的FF2和GG2函数](SM3中的FF2和GG2函数) | 布尔/置换函数的选择实现技巧 |

### SM4（分组密码）

| 页面 | 内容 |
| ---- | ---- |
| [SM4性能优化](SM4性能优化) | SM4 实现及优化总体思路 |
| [SM4-with-AESENCLAST](SM4-with-AESENCLAST) | 借助 AESNI/AESENCLAST 指令实现 SM4 S 盒 |
| [SM4-with-GFNI](SM4-with-GFNI) | 借助 GFNI 指令实现 SM4 |
| [GCM-for-SM4](GCM-for-SM4) | SM4-GCM 认证加密实现 |
| [SM4-XTS-存储加密模式](SM4-XTS-存储加密模式) | XTS 模式：标准差异、实现优化、测试与历史 bug |
| [SM4-的-Loong64-向量查表实现解析](SM4-的-Loong64-向量查表实现解析) | LASX 向量化查表方案解析 |
| [sbox-generation](sbox-generation) | SM4/AES S 盒的几种典型生成算法与数学结构 |

### SM9（标识密码）

| 页面 | 内容 |
| ---- | ---- |
| [SM9实现及优化](SM9实现及优化) | SM9 实现及优化 |
| [实现SM9所需的椭圆曲线和双线性对知识](实现SM9所需的椭圆曲线和双线性对知识) | SM9 实现者所需的椭圆曲线与双线性对数学基础 |

### ZUC（祖冲之序列密码）

| 页面 | 内容 |
| ---- | ---- |
| [Efficient-Software-Implementations-of-ZUC](Efficient-Software-Implementations-of-ZUC) | ZUC 高效软件实现综述（EEA/EIA） |
| [ZUC-Seekable-Stream](ZUC-Seekable-Stream) | ZUC 可寻址流（Seekable Stream）的实现与使用 |

## 后量子密码（PQC）

| 页面 | 内容 |
| ---- | ---- |
| [FIPS203-ML‐KEM](FIPS203-ML‐KEM) | FIPS 203（ML-KEM，原 Kyber）要点 |
| [FIPS204-ML‐DSA](FIPS204-ML‐DSA) | FIPS 204（ML-DSA，原 Dilithium）要点 |
| [FIPS205-SLH‐DSA](FIPS205-SLH‐DSA) | FIPS 205（SLH-DSA，原 SPHINCS+）要点 |
| [实现Kyber所需的多项式和线性代数知识](实现Kyber所需的多项式和线性代数知识) | ML-KEM 的数学基础 |
| [实现ML‐DSA所需的多项式和线性代数知识](实现ML‐DSA所需的多项式和线性代数知识) | ML-DSA 的数学基础 |
| [Dilithium-NTT-AVX2-汇编代码详解](Dilithium-NTT-AVX2-汇编代码详解) | Dilithium NTT 的 AVX2 汇编实现详解 |
| [Aigis‐Enc--与-ML‐KEM-算法对比](Aigis‐Enc--与-ML‐KEM-算法对比) | 国密 PQC 候选 Aigis-Enc 与 ML-KEM 对比 |
| [Aigis‐Sig--与-ML‐DSA-算法对比](Aigis‐Sig--与-ML‐DSA-算法对比) | 国密 PQC 候选 Aigis-Sig 与 ML-DSA 对比 |
| [JuziHash-与-Keccak-SHA‐3-算法对比](JuziHash-与-Keccak-SHA‐3-算法对比) | 国密 PQC 候选 JuziHash 与 Keccak/SHA-3 对比 |
| [国密PQC进展](国密PQC进展) | 国家商用密码后量子迁移（NGCC）进展追踪 |

## 平台与指令集

| 页面 | 内容 |
| ---- | ---- |
| [Intel-CPU-supports-SM3-SM4](Intel-CPU-supports-SM3-SM4) | 支持 SM3/SM4 硬件加速的 Intel CPU 清单 |
| [Armv8.2-SM3和SM4](Armv8.2-SM3和SM4) | Armv8.2 SM3/SM4 密码扩展 |
| [RISC‐V64-Cryptography-Optimization-Guide](RISC‐V64-Cryptography-Optimization-Guide) | RISC-V 64 密码扩展优化指南 |
| [Golang-ppc64x-asm-Reference](Golang-ppc64x-asm-Reference) | Go 汇编 ppc64x 速查 |
| [Golang-s390x-asm-Reference](Golang-s390x-asm-Reference) | Go 汇编 s390x 速查 |
| [sm2_z256_loong64.S-代码分析](sm2_z256_loong64.S-代码分析) | SM2 z256 Loong64 汇编代码分析 |

## 密码学数学基础

| 页面 | 内容 |
| ---- | ---- |
| [SM2-WWMM](SM2-WWMM) / [SM2-WWMM (2)](SM2-WWMM-(2)) | Montgomery Friendly 模乘（MFMM） |
| [无进位乘法和GHASH](无进位乘法和GHASH) | GF(2^n) 无进位乘法与 GHASH |
| [GHASH和POLYVAL算法](GHASH和POLYVAL算法) | GHASH 与 POLYVAL 的位表示、等价变形与相互转换（基于 gmsm 优化实现） |
| [High‐assurance-field-inversion-for-curve‐based-cryptography](High‐assurance-field-inversion-for-curve‐based-cryptography) | 高保证域求逆 |
| [High‐Throughput-Elliptic-Curve-Cryptography-using-AVX2-Vector-Instructions](High‐Throughput-Elliptic-Curve-Cryptography-using-AVX2-Vector-Instructions) | AVX2 高吞吐椭圆曲线运算（论文与实现） |

## 工程实践与安全

| 页面 | 内容 |
| ---- | ---- |
| [is-my-code-constant-time](is-my-code-constant-time) | 常量时间代码验证方法 |
| [go-crypto-and-BoringCrypto](go-crypto-and-BoringCrypto) | Go crypto 与 BoringCrypto/FIPS 兼容性 |
| [关于证书和TLS支持](关于证书和TLS支持) | smx509、TLCP 与 TLS 1.3（RFC 8998）支持 |
| [关于CTR模式](关于CTR模式) | CTR 模式使用注意事项 |

## 应用场景

| 页面 | 内容 |
| ---- | ---- |
| [stealth-addresses-(隐身地址)](stealth-addresses-(隐身地址)) | 区块链隐身地址方案与参考实现 |
| [门限签名](门限签名) | 门限签名概念与 ECDSA 门限化设计 |

---

## 实现策略

### 算法用 C 语言实现，其它语言通过链接库绑定

大部分实现修改、扩展、剪裁自 [OpenSSL](https://github.com/openssl/openssl)。OpenSSL 认可度高、社区活跃、功能完善，且本身已支持基本的 SM2/SM3 实现。典型项目如：

* [铜锁 Tongsuo](https://github.com/Tongsuo-Project/Tongsuo)
* [北大 GmSSL](https://github.com/guanzhi/GmSSL)（后期版本脱离 OpenSSL 框架）
* TASSL，天安版

### 不依赖于链接库（gmsm 的选择）

优点：

* 不需要受限于依赖的链接库，使用方便；
* 易于维护。

缺点：

* 可能是重复造轮子，开发难度相对较大——密码软件不只是结果正确，其执行过程的安全性同样重要；
* 纯 Go 语言（无汇编优化）实现的性能可能没有那么好。
