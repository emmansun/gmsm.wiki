即将推出的Arrow Lake和Lunar Lake处理器系列，将支持SHA512、SM3/SM4以及AVX-VNNI等指令集。
* https://cdrdv2-public.intel.com/819680/architecture-instruction-set-extensions-programming-reference.pdf
* https://github.com/intel/intel-ipsec-mb/commit/2b7458c8670e4f33789a89a4561d1bf5b11a9b7c
* https://github.com/intel/intel-ipsec-mb/commit/fae17fa2cc7629e16c98b6390224483e308ae528

![image](https://github.com/emmansun/gmsm/assets/7235232/3e74e357-44a6-452d-85c8-704d41a29bd8)

## SM3
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm3ni.go). 比ARM64-CE的SM3指令简单。

## SM4
[参考模拟实现](https://github.com/emmansun/simd/blob/main/amd64/avx/sm4ni.go). 和ARM64-CE的SM4指令类似。

## 指令
```asm
#define VEX_Rp(x)  (((~(x)) >> 3) & 1)
#define VEX_Bp(x)  (((~(x)) >> 3) & 1)
#define VEX_VVVV(x) ((~(x)) & 0xF)

#define MODRM_REG3(x) (((x) & 7) << 3)
#define MODRM_RM3(x)  ((x) & 7)

// VSM3MSG1 xmm1, xmm2, xmm3
#define VSM3MSG1(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x00) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM3MSG2 xmm1, xmm2, xmm3
#define VSM3MSG2(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM3RNDS2 xmm1, xmm2, xmm3, imm8
#define VSM3RNDS2(Xd, Xs1, Xs2, IMM8) \
    BYTE $0xC4; \
    BYTE $((0x43) | (VEX_Rp(Xs2) << 7) | (VEX_Bp(Xd) << 5)); \
    BYTE $((0x01) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDE; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2)); \
    BYTE $((IMM8) & 0xFF)

// VSM4KEY4 xmm1, xmm2, xmm3
#define VSM4KEY4(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x62) | (VEX_Rp(Xd) << 5) | (VEX_Bp(Xs2) << 7)); \
    BYTE $((0x02) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM4RNDS4 xmm1, xmm2, xmm3
#define VSM4RNDS4(Xd, Xs1, Xs2) \
    BYTE $0xC4; \
    BYTE $((0x62) | (VEX_Rp(Xd) << 5) | (VEX_Bp(Xs2) << 7)); \
    BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0xC0) | MODRM_RM3(Xd) | MODRM_REG3(Xs2))

// VSM4RNDS4_mem  offset(%base), xmm2, xmm3  (base 只用 %r10，rm=010)
#define VSM4RNDS4_MEM(Xs1, Xs2, OFFSET, HAS_DISP) \
    BYTE $0xC4; \
    BYTE $((0x42) | (VEX_Rp(Xs2) << 7)); \
    BYTE $((0x03) | (VEX_VVVV(Xs1) << 3)); \
    BYTE $0xDA; \
    BYTE $((0x02) | MODRM_REG3(Xs2) | ((HAS_DISP) << 6)); \
    BYTE $((OFFSET) & 0xFF)

```