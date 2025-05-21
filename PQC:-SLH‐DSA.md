全称：Stateless Hash-Based Digital Signature Standard。基于Sphincs+算法。

## 算法特点
* 无状态：SLH-DSA（Sphincs+）是一种无状态的签名算法，意味着签名过程不需要维护任何状态信息，适合资源受限的环境。
* 基于哈希函数：算法通过哈希函数构建签名，不依赖于传统数学难题（如大数分解或椭圆曲线离散对数问题）。
* 签名大小：Sphincs+生成的签名较大，但公钥和私钥相对较小，适合某些特定场景。

## 应用场景
适用于需要长期安全性的场景，例如数字证书、代码签名、物联网设备等。

## 实现现状
- [BoringSSL](https://github.com/google/boringssl/tree/main/crypto/slhdsa)
- [OpenSSL](https://github.com/openssl/openssl/blob/master/doc/designs/slh-dsa.md)
- [PQClean](https://github.com/PQClean)，一个专注于后量子密码学的开源项目，支持多种后量子算法。
- 本项目，实现了但还没找到用例。

## 参考
- [FIPS 205](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf)