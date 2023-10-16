## 主要涉及：
1. Keystream generator
> 1. SIMD + AES-NI

2. EIA
> 1. Carryless multiplication, 无进位乘法, Use instruction PCLMULQDQ (AMD64)

3. Multi-Buffer, 多路并行

## 参考：

1. [zuc sbox with aesni](https://gist.github.com/emmansun/ae4677d71c75ff8407d5f5b3a884f5d2), This is the pure golang code to study ZUC implementation with AESENCLAST/AESE instruction.
1. [Faster 128-EEA3 and 128-EIA3 Software](https://eprint.iacr.org/2013/428.pdf), Delayed modular reduction & Carryless multiplication
1. [Efficient Software Implementations of ZUC-256](http://www.jcr.cacrnet.org.cn/CN/abstract/abstract479.shtml), 这篇文章有ZUC S0 和 S1 的较详细介绍。
1. [Analyzing SNOW and ZUC Security Algorithms Using NIST SP 800-22 and Enhancing their Randomness](https://journals.riverpublishers.com/index.php/JCSANDM/article/view/2963/5091)
1. [Intel(R) Multi-Buffer Crypto for IPsec Library](https://github.com/intel/intel-ipsec-mb/)，在Intel CPU架构实现所有优化。
1. [Intel Carry-Less Multiplication Instruction and its Usage for Computing the GCM Mode](https://www.intel.com/content/dam/develop/external/us/en/documents/clmul-wp-rev-2-02-2014-04-20.pdf)
