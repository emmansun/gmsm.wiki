中国国家密码管理局[商用密码](https://www.oscca.gov.cn/sca/xxgk/bzgf.shtml)实现及优化系列。

总体而言，在AMD64架构下，SM2/3的性能已经和主流NIST P256 / SHA 256相差不大了（要是AMD64也实现了SHA指令扩展，那SM3/SHA256的性能差别就会显著扩大。注：[crypto/sha256: add sha-ni implementation](https://github.com/golang/go/commit/1a64574f42b95594cf9c8a12e9ca13d75585429c)，NI实现预计将于golang 1.21发布。[SHA extensions](https://en.wikipedia.org/wiki/Intel_SHA_extensions)）；而SM4，由于CPU指令级别的差距，AES具有无法比拟的性能优势。

不过，Intel CPU很快（大概2025年）也会支持SM3/SM4: [Intel CPU supports SM3 SM4](https://github.com/emmansun/gmsm/wiki/Intel-CPU-supports-SM3-SM4)。

* [SM2实现及优化](https://github.com/emmansun/gmsm/wiki/SM2%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM3实现及优化](https://github.com/emmansun/gmsm/wiki/SM3%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM4实现及优化](https://github.com/emmansun/gmsm/wiki/SM4%E6%80%A7%E8%83%BD%E4%BC%98%E5%8C%96)
* [SM9实现及优化](https://github.com/emmansun/gmsm/wiki/SM9%E5%AE%9E%E7%8E%B0%E5%8F%8A%E4%BC%98%E5%8C%96)
* [ZUC实现及优化](https://github.com/emmansun/gmsm/wiki/Efficient-Software-Implementations-of-ZUC)


**各算法架构优化表**：
|       | amd64 | arm64 | ppc64x(*1) | s390x | riscv64 | loong64(*3) |
| ----------- | ----------- | ----------- | ----------- | ----------- | ----------- | ----------- |
| **SM2**      | ✔      | ✔       | ✔       | ✔       | ✘       | ✘       |
| **SM3**   | ✔        | ✔       | ✔       | ✔       | ✘       | ✘       |
| **SM4**   | ✔        | ✔       | ✔       | ✘       | ✘       | ✘       |
| **SM9**   | ✔        | ✔       | ✔       | ✘（*2）   | ✘       | ✘       |
| **ZUC**   | ✔        | ✔       | ✔       | ✘       | ✘       | ✘       |

**注1**：ppc64x主要指ppc64le, 因为ppc64没有test/CI环境。  
**注2**：s390x的SM9优化基于现实需求没有实现。  
**注3**：loong64的test/CI环境还没有Ready，且loong64和riscv64类似，几乎没有CPU feature可以利用，SIMD/Vector（LSX/LASX）目前在Golang也不支持(从Golang 1.23.x开始，正在逐步支持)。

# 他人对比结果

* [ON THE DESIGN AND PERFORMANCE OF CHINESE OSCCA-APPROVED CRYPTOGRAPHIC ALGORITHMS](https://usercontent.one/wp/promisedu.se/wp-content/uploads/2020/07/ilie2020-design_and_performance_of_chinese_cryptographic_algorithms.pdf)
* [Performance Evaluation and Comparison of Standard Cryptographic Algorithms and Chinese Cryptographic Algorithms](http://www.diva-portal.se/smash/get/diva2:1332244/FULLTEXT01.pdf)