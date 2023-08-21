# 概述
参考Reference 1，Page 35 - 39
* The PCLMULQDQ + AES-NI combination for AES-GCM
  * AES-NI facilitate high performance AES encryption and decryption
  * PCLMULQDQ            ```64 x 64 -> 128 (carry-less)```
    * Binary polynomial multiplication; speed up computations in binary fields
  * Using it for AES-GCM:
  * To use it for GHASH computations: GF($2^{128}$) multiplication:
    1.  Compute ```128 x 128 -> 256``` via carry-less multiplication (of 64-bit operands)
    2.  Reduction: 256 -> 128 modulo $x^{128} + x^7 + x^2 + x + 1$ (done efficiently via software)

# 参考
* [Cryptographic Hardware and Software and useful architectures](https://www.esat.kuleuven.be/cosic/events/ecrypt-net-school-2018/wp-content/uploads/sites/23/2018/10/kos-school-gueron-2.pdf)
* [The Galois/Counter Mode of Operation (GCM)](https://csrc.nist.rip/groups/ST/toolkit/BCM/documents/proposedmodes/gcm/gcm-revised-spec.pdf)
* [Recommendation for Block 
Cipher Modes of Operation: 
Galois/Counter Mode (GCM) 
and GMAC](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38d.pdf)
* [Intel® Carry-Less 
Multiplication 
Instruction and its 
Usage for Computing 
the GCM Mode](https://www.intel.com/content/dam/develop/external/us/en/documents/clmul-wp-rev-2-02-2014-04-20.pdf)
* [Optimized Galois-Counter Mode implementation on Intel®
Architecture 
Processors](http://www.csit-sun.pub.ro/~cpop/Documentatie_SMP/Intel_Microprocessor_Systems/Intel_ProcessorNew/Intel%20White%20Paper/communications-ia-galois-counter-mode-paper.pdf)
* [Enabling High Performance 
Galois-Counter Mode on Intel®
Architecture 
Processors](https://www.intel.com/content/dam/www/public/us/en/documents/software-support/enabling-high-performance-gcm.pdf)



