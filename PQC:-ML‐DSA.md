全称：Module-Lattice-Based Digital Signature Standard。基于CRYSTALS-Dilithium，它是由IBM等机构开发的一种基于模块格（Module Lattice）的数字签名算法，属于后量子密码学（PQC）的一部分。

## 实现现状
- [BoringSSL](https://github.com/google/boringssl)，谷歌项目。
- [PQClean](https://github.com/PQClean)，一个专注于后量子密码学的开源项目，支持多种后量子算法。
- [OpenSSL](https://github.com/openssl/openssl/blob/master/doc/designs/ml-dsa.md)。
- [Go](https://github.com/golang/go), 计划在1.26（2026）版本中实现，主要是因为没有坚实的用例，譬如如何与X509等集成。
- [Cloudflare Circl](https://github.com/cloudflare/circl/sign/mldsa) Go语言，性能优秀。
- 本项目，实现了但还没找到用例。

## 参考
- [FIPS 204](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf)