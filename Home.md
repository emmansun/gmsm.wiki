中国国家密码管理局[商用密码](https://www.oscca.gov.cn/sca/xxgk/bzgf.shtml)实现及优化系列。

总体而言，在AMD64架构下，SM2/3的性能已经和主流NIST P256 / SHA 256相差不大了（要是AMD64也实现了SHA指令扩展，那SM3/SHA256的性能差别就会显著扩大。注：[crypto/sha256: add sha-ni implementation](https://github.com/golang/go/commit/1a64574f42b95594cf9c8a12e9ca13d75585429c)，NI实现预计将于golang 1.21发布。[SHA extensions](https://en.wikipedia.org/wiki/Intel_SHA_extensions)）；  

而SM4，以往由于CPU指令级别差距，AES具有明显优势。但目前**随着主流 CPU 开始原生支持 SM4NI 扩展指令集**（如项目的 amd64-sm3sm4ni 分支），SM4 的硬件加速吞吐量已迎来质的飞跃。”

* [SM2实现及优化](https://github.com/emmansun/gmsm/wiki/SM2%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM3实现及优化](https://github.com/emmansun/gmsm/wiki/SM3%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM4实现及优化](https://github.com/emmansun/gmsm/wiki/SM4%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM9实现及优化](https://github.com/emmansun/gmsm/wiki/SM9%E5%AE%9E%E7%8E%B0%E5%8F%8A%E4%BC%98%E5%8C%96)
* [ZUC实现及优化](https://github.com/emmansun/gmsm/wiki/Efficient-Software-Implementations-of-ZUC)


**各算法架构优化表**：
|       | amd64 | arm64 | riscv64(*3) | loong64(*4) | ppc64x(*1) | s390x |
| ----------- | ----------- | ----------- | ----------- | ----------- | ----------- | ----------- |
| **SM2**      | ✔      | ✔       | ✔       | ✔       | ✔       | ✔       |
| **SM3**   | ✔        | ✔       | ✔       | ✔       | ✔       | ✔       |
| **SM4**   | ✔        | ✔       | ✔ (*6)   | ✔ (*5)   | ✔       | ✘       |
| **SM9**   | ✔        | ✔       | ✔      | ✔       | ✔       | ✘（*2）   |
| **ZUC**   | ✔        | ✔       | ✔ (*7)    | ✘       | ✔       | ✘       |
| **MLKEM**   | ✔        | ✔       | ✔       | ✔       | ✔       | ✘       |
| **MLDSA**   | ✔        | ✔       | ✔       | ✔       | ✘       | ✘       |

**注1**：ppc64x主要指ppc64le, 因为ppc64相对老旧。  
**注2**：s390x的SM9优化基于现实需求没有实现。  
**注3**：riscv64的SM2优化需要Zbb (Bitmanip), M (Multiply/Divide)。**SM3/SM4/ZUC**需要[RISC-V Cryptography Extension](https://github.com/riscv/riscv-crypto)指令支持。  
**注4**：loong64的SIMD支持（LSX/LASX），需要golang 1.25+，所以LSX/LASX支持将在以后版本（v0.44.0+）发布(代码实现可以参考https://github.com/emmansun/gmsm/tree/loong64)。  
**注5**：从v0.44.0开始支持LASX向量化查表方案，只对ECB/CBC解密/CTR等可并行的模式有效。  
**注6**： SM3-NI（`Zvksh` `Zvkb`）, SM4-NI（`Zvksed` `Zvkb`）实现，需要golang 1.27+。  
**注7**： EEA需要`Zvkned`, `Zbb`，EIA需要`Zvbc`，都需要golang 1.27+。  

**SM4架构优化表（以后重点关注riscv64）**：
|       | amd64 | arm64 | ppc64x | s390x | riscv64 | loong64 |
| ----------- | ----------- | ----------- | ----------- | ----------- | ----------- | ----------- |
| **AESNI**      | ✔      | ✔       | ✔       | ✘       | ✘       | ✘       |
| **GFNI**   | ✔        | ✘       | ✘       | ✘       | ✘       | ✘       |
| **SM4NI**   | ✔（*2）     | ✔       | ✘       | ✘       | ✔（*1）     | ✘    |
| **向量查表**   | ✘        | ✘       | ✘       | ✘   | ✘      | ✔       |

**注1**： SM4-NI实现，需要golang 1.27+，当然硬件也要支持`Zvksed`和`Zvkb`扩展。  
**注2**： SM4-NI实现，尚未合入主分支。[internal/sm4: amd64 sm4-ni](https://github.com/emmansun/gmsm/issues/514)

# 实现策略
## 算法用C语言实现，其它语言使用链接库绑定实现
C语言实现的话，大部分实现都修改、扩展、剪裁自[OpenSSL](https://github.com/openssl/openssl)。好处在于[OpenSSL](https://github.com/openssl/openssl)认可度高、社区活跃、功能完善。典型的例子如：
* [铜锁](https://github.com/Tongsuo-Project/Tongsuo)
* [北大GmSSL](https://github.com/guanzhi/GmSSL) // 后期版本脱离OpenSSL框架
* TASSL，天安版

[OpenSSL](https://github.com/openssl/openssl)本身也已经支持基本的SM2/SM3/SM4实现。

## 不依赖于链接库
优点在于：
* 不需要受限于依赖的链接库，使用方便；
* 易于维护；

缺点：
* 可能是重复造轮子，开发难度相对较大，密码软件不只是结果正确，其执行过程安全性非常重要；
* 纯Go语言（无汇编优化）实现的性能可能没有那么好；
