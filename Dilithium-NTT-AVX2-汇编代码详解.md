# Dilithium NTT AVX2 汇编代码详解

## 整体结构

```
┌─────────────────────────────────────────────────────────────┐
│                    Dilithium NTT 结构                       │
├─────────────────────────────────────────────────────────────┤
│  butterfly宏     - 核心蝶形运算                             │
│  levels0t1宏     - 处理Level 0和Level 1                    │
│  levels2t7宏     - 处理Level 2到Level 7                    │
│  ntt_avx入口     - 主函数，调用上述宏                       │
└─────────────────────────────────────────────────────────────┘
```

## 1. butterfly宏详解

### 宏定义

```asm
.macro butterfly l,h,zl0=1,zl1=1,zh0=2,zh1=2
```

**参数说明：**

| 参数 | 含义 | 默认值 |
|------|------|--------|
| `l` | 低索引系数寄存器（even） | - |
| `h` | 高索引系数寄存器（odd） | - |
| `zl0,zl1` | 用于乘h的QINV表索引 | 1, 1 |
| `zh0,zh1` | 用于乘h的ZETAS表索引 | 2, 2 |

### 蝶形运算数学原理

```
NTT蝶形运算：
  t = h * zeta mod Q
  new_l = l + t
  new_h = l - t
```

### 代码逐行解析

#### 第一步：计算 h * ZETAS_QINV

```asm
# 目的：计算 h * zeta 的低32位部分，用于Montgomery约简

vpmuldq     %ymm\zl0, %ymm\h, %ymm13    # ymm13 = h[偶] * ZETAS_QINV[偶]
vmovshdup   %ymm\h, %ymm12              # 复制h的奇数元素
vpmuldq     %ymm\zl1, %ymm12, %ymm14    # ymm14 = h[奇] * ZETAS_QINV[奇]
```

**YMM寄存器布局（8个32位元素）：**

```
索引:    0    1    2    3    4    5    6    7
       [d0, d1, d2, d3, d4, d5, d6, d7]

vmovshdup 复制奇数索引元素：
       [d1, d1, d3, d3, d5, d5, d7, d7]

vpmuldq 只乘偶数位置的64位块：
位置:    [0-1]    [2-3]    [4-5]    [6-7]
       作为64位有符号整数相乘
```

#### 第二步：计算 h * ZETAS

```asm
# 目的：计算 h * zeta 的高32位部分

vpmuldq     %ymm\zh0, %ymm\h, %ymm\h    # h = h[偶] * ZETAS[偶]
vpmuldq     %ymm\zh1, %ymm12, %ymm12    # ymm12 = h[奇] * ZETAS[奇]
```

#### 第三步：Montgomery约简

```asm
# 目的：计算 m = (h*zeta_low) * QINV，然后 m * Q

vpmuldq     %ymm0, %ymm13, %ymm13       # ymm13 = ymm13 * QINV（%ymm0存QINV）
vpmuldq     %ymm0, %ymm14, %ymm14       # ymm14 = ymm14 * QINV
```

**Montgomery约简原理：**

```
输入: x = h * zeta (64位乘积)
输出: x * 2^(-32) mod Q

步骤:
1. m = (x mod 2^32) * QINV mod 2^32
2. result = (x + m*Q) / 2^32
```

#### 第四步：合并结果

```asm
vmovshdup   %ymm\h, %ymm\h              # 提取h的高32位（相当于>>32）
vpblendd    $0xAA, %ymm12, %ymm\h, %ymm\h  # 混合偶数和奇数结果
```

**vpblendd $0xAA 的作用：**

```
$0xAA = 0b10101010

选择掩码：
位:     7  6  5  4  3  2  1  0
        1  0  1  0  1  0  1  0
        
结果 = [h[0], ymm12[1], h[2], ymm12[3], h[4], ymm12[5], h[6], ymm12[7]]
```

#### 第五步：计算蝶形结果

```asm
vpsubd      %ymm\h, %ymm\l, %ymm12      # ymm12 = l - t (临时存储)
vpaddd      %ymm\h, %ymm\l, %ymm\l      # l = l + t (新的even)
```

#### 第六步：完成Montgomery约简

```asm
vmovshdup   %ymm13, %ymm13              # 提取高32位
vpblendd    $0xAA, %ymm14, %ymm13, %ymm13  # 合并

vpaddd      %ymm13, %ymm12, %ymm\h      # h = (l-t) + montgomery_correction
vpsubd      %ymm13, %ymm\l, %ymm\l      # l = (l+t) - montgomery_correction
.endm
```

---

## 2. levels0t1宏详解

### 宏定义

```asm
.macro levels0t1 off
```

处理NTT的前两层，参数`off`是偏移量（0, 1, 2, 3）。

### Level 0 结构

```
多项式索引配对（距离128）：
[0] ←→ [128]   [1] ←→ [129]   ...   [127] ←→ [255]

数据加载方式（off=0时）：
YMM4 = [0,  32, 64, 96, 128, 160, 192, 224]    ← 偶数索引
YMM8 = [128,160,192,224,256,288,320,352]       ← 奇数索引（距离128）
```

### Level 0 代码

```asm
/* level 0 */
vpbroadcastd    (_ZETAS_QINV+1)*4(%rsi), %ymm1   # 广播zeta[1]的QINV值
vpbroadcastd    (_ZETAS+1)*4(%rsi), %ymm2        # 广播zeta[1]

# 加载8个YMM寄存器，每个间隔32字节
vmovdqa         0+32*\off(%rdi), %ymm4      # 系数 0-7
vmovdqa         128+32*\off(%rdi), %ymm5    # 系数 32-39
vmovdqa         256+32*\off(%rdi), %ymm6    # 系数 64-71
vmovdqa         384+32*\off(%rdi), %ymm7    # 系数 96-103
vmovdqa         512+32*\off(%rdi), %ymm8    # 系数 128-135 (配对距离128)
vmovdqa         640+32*\off(%rdi), %ymm9
vmovdqa         768+32*\off(%rdi), %ymm10
vmovdqa         896+32*\off(%rdi), %ymm11

butterfly       4, 8    # 蝶形运算：YMM4和YMM8
butterfly       5, 9
butterfly       6, 10
butterfly       7, 11
```

**内存布局图：**

```
偏移量off=0时的内存访问：
地址:     0    128   256   384   512   640   768   896
          │     │     │     │     │     │     │     │
          ▼     ▼     ▼     ▼     ▼     ▼     ▼     ▼
         Y4    Y5    Y6    Y7    Y8    Y9   Y10   Y11
          │                       │
          └───── 配对距离128 ─────┘
```

### Level 1 结构

```
配对距离变为64：
[0] ←→ [64]   [1] ←→ [65]   ...   [63] ←→ [127]
```

### Level 1 代码

```asm
/* level 1 */
vpbroadcastd    (_ZETAS_QINV+2)*4(%rsi), %ymm1   # zeta[2]
vpbroadcastd    (_ZETAS+2)*4(%rsi), %ymm2
butterfly       4, 6    # YMM4和YMM6配对（距离64）
butterfly       5, 7

vpbroadcastd    (_ZETAS_QINV+3)*4(%rsi), %ymm1   # zeta[3]
vpbroadcastd    (_ZETAS+3)*4(%rsi), %ymm2
butterfly       8, 10
butterfly       9, 11
```

**配对变化图：**

```
Level 0后数据重排，Level 1配对：
Y4 ─┬─ Y6 (距离64)
Y5 ─┼─ Y7
Y8 ─┼─ Y10
Y9 ─┴─ Y11
```

---

## 3. levels2t7宏详解

### 宏定义

```asm
.macro levels2t7 off
```

处理Level 2到Level 7，需要复杂的数据重排。

### Level 2-7 配对距离

| Level | 配对距离 | zeta数量 |
|-------|---------|---------|
| 2 | 32 | 4 |
| 3 | 16 | 8 |
| 4 | 8 | 16 |
| 5 | 4 | 32 |
| 6 | 2 | 64 |
| 7 | 1 | 128 |

### 数据重排宏（shuffle.inc）

```asm
# shuffle8: 交换128位块
.macro shuffle8 r0,r1,r2,r3
vperm2i128  $0x20, %ymm\r1, %ymm\r0, %ymm\r2   # 取低128位
vperm2i128  $0x31, %ymm\r1, %ymm\r0, %ymm\r3   # 取高128位
.endm

# shuffle4: 交换64位块
.macro shuffle4 r0,r1,r2,r3
vpunpcklqdq %ymm\r1, %ymm\r0, %ymm\r2          # 交织低64位
vpunpckhqdq %ymm\r1, %ymm\r0, %ymm\r3          # 交织高64位
.endm

# shuffle2: 交换32位块
.macro shuffle2 r0,r1,r2,r3
vmovsldup   %ymm\r1, %ymm\r2
vpblendd    $0xAA, %ymm\r2, %ymm\r0, %ymm\r2
vpsrlq      $32, %ymm\r0, %ymm\r0
vpblendd    $0xAA, %ymm\r1, %ymm\r0, %ymm\r3
.endm
```

**重排示意图：**

```
shuffle8 (128位块交换):
输入: [A0 A1 | B0 B1]  [C0 C1 | D0 D1]
输出: [A0 A1 | C0 C1]  [B0 B1 | D0 D1]

shuffle4 (64位块交换):
输入: [A0 | A1 | B0 | B1]  [C0 | C1 | D0 | D1]
输出: [A0 | A1 | C0 | C1]  [B0 | B1 | D0 | D1]

shuffle2 (32位块交换):
输入: [a0 a1 a2 a3 | b0 b1 b2 b3]
输出: [a0 b0 a1 b1 | a2 b2 a3 b3]
```

### Level 2-7 代码流程

```asm
/* level 2: 配对距离32 */
vmovdqa     256*\off+0(%rdi), %ymm4
# ... 加载其他寄存器 ...

vpbroadcastd (_ZETAS_QINV+4+\off)*4(%rsi), %ymm1
vpbroadcastd (_ZETAS+4+\off)*4(%rsi), %ymm2

butterfly   4, 8
butterfly   5, 9
butterfly   6, 10
butterfly   7, 11

shuffle8    4, 8, 3, 8    # 重排为下一层准备
shuffle8    5, 9, 4, 9
shuffle8    6, 10, 5, 10
shuffle8    7, 11, 6, 11
```

```asm
/* level 7: 配对距离1，每个系数需要不同的zeta */
vmovdqa     (_ZETAS_QINV+168+8*\off)*4(%rsi), %ymm1    # 加载8个不同的zeta
vmovdqa     (_ZETAS+168+8*\off)*4(%rsi), %ymm2
vpsrlq      $32, %ymm1, %ymm10
vmovshdup   %ymm2, %ymm15

butterfly   9, 8, 1, 10, 2, 15    # 使用不同的zeta值
```

---

## 4. 主函数入口

```asm
.text
.global cdecl(ntt_avx)
cdecl(ntt_avx):
    vmovdqa     _8XQ*4(%rsi), %ymm0    # 加载Q的广播值

    levels0t1   0      # 处理第一组64个系数
    levels0t1   1      # 处理第二组
    levels0t1   2      # 处理第三组
    levels0t1   3      # 处理第四组

    levels2t7   0      # Level 2-7，第一组
    levels2t7   1
    levels2t7   2
    levels2t7   3

    ret
```

**调用流程图：**

```
ntt_avx()
    │
    ├─► levels0t1(0) ──► 处理系数 [0-63]
    ├─► levels0t1(1) ──► 处理系数 [64-127]
    ├─► levels0t1(2) ──► 处理系数 [128-191]
    ├─► levels0t1(3) ──► 处理系数 [192-255]
    │
    ├─► levels2t7(0) ──► Level 2-7 第一组
    ├─► levels2t7(1)
    ├─► levels2t7(2)
    └─► levels2t7(3)
```

---

## 5. 数据表结构

```c
// consts.h
#define _8XQ          0      // Q的广播值
#define _8XQINV       8      // QINV的广播值
#define _8XDIV_QINV  16
#define _8XDIV       24
#define _ZETAS_QINV  32      // zeta * QINV 表（296个元素）
#define _ZETAS      328      // zeta 表（296个元素）
```

**内存布局：**

```
qdata表:
偏移      内容
0         8个Q值（广播）
8         8个QINV值（广播）
16        8个DIV_QINV值
24        8个DIV值
32-327    ZETAS_QINV表（zeta * QINV）
328-623   ZETAS表（旋转因子）
```

---

## 6. 总结

| 组件 | 功能 | 关键点 |
|------|------|--------|
| `butterfly` | 蝶形运算 | Montgomery约简内联 |
| `levels0t1` | Level 0-1 | 广播zeta，简单配对 |
| `levels2t7` | Level 2-7 | 需要shuffle重排 |
| `shuffle*` | 数据重排 | 为下一层准备配对 |
| 双表设计 | ZETAS + ZETAS_QINV | 预计算优化 |

**核心设计思想：**

1. **预计算优化**：将 `zeta * QINV` 提前计算好存储，减少运行时的乘法次数
2. **宏抽象**：通过宏封装复杂操作，提高代码可读性
3. **分层处理**：Level 0-1 简单配对，Level 2-7 需要数据重排
4. **向量化**：充分利用AVX2的256位寄存器，每次处理8个系数

---

## 附录：函数签名

```c
// C语言接口
void ntt_avx(__m256i *a, const __m256i *qdata);

// 参数说明：
// a:     指向256个int32系数的数组（作为__m256i指针）
// qdata: 指向预计算常量表的指针
```
