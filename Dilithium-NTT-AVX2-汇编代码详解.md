# Dilithium NTT AVX2 汇编代码详解（修订版）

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
| `zl0,zl1` | ZETAS_QINV表的索引（%ymm1） | 1, 1 |
| `zh0,zh1` | ZETAS表的索引（%ymm2） | 2, 2 |

### 蝶形运算数学原理

```
NTT蝶形运算：
  t = h * zeta mod Q
  new_l = l + t
  new_h = l - t
```

### 寄存器用途

| 寄存器 | 内容 |
|--------|------|
| `%ymm0` | Q（模数） |
| `%ymm1` | ZETAS_QINV表指针 |
| `%ymm2` | ZETAS表指针 |

### 代码逐行解析

#### 第一步：计算 h * zeta_qinv

```asm
vpmuldq     %ymm\zl0, %ymm\h, %ymm13    # ymm13 = h[偶] * zeta_qinv[偶]
vmovshdup   %ymm\h, %ymm12              # 复制h的奇数元素
vpmuldq     %ymm\zl1, %ymm12, %ymm14    # ymm14 = h[奇] * zeta_qinv[奇]
```

**目的**：计算 `h * zeta_qinv`，其中 `zeta_qinv = zeta * QINV`

这是Montgomery约简的预计算部分。由于 `h * zeta_qinv = h * zeta * QINV = x * QINV`，而 `x * QINV mod 2^32` 正是Montgomery约简中需要的 `m` 值。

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

#### 第二步：计算 h * zeta

```asm
vpmuldq     %ymm\zh0, %ymm\h, %ymm\h    # h = h[偶] * zeta[偶]
vpmuldq     %ymm\zh1, %ymm12, %ymm12    # ymm12 = h[奇] * zeta[奇]
```

**目的**：计算 `h * zeta`，得到乘积 x = h * zeta

此时：
- `%ymm\h` = h * zeta（偶数索引乘积，64位）
- `%ymm12` = h * zeta（奇数索引乘积，64位）

#### 第三步：计算 (h * zeta_qinv mod 2^32) * Q

```asm
vpmuldq     %ymm0, %ymm13, %ymm13       # ymm13 = ymm13 * Q
vpmuldq     %ymm0, %ymm14, %ymm14       # ymm14 = ymm14 * Q
```

**目的**：计算 `(h * zeta_qinv mod 2^32) * Q`

由于 `%ymm0` 存储的是 **Q**（不是QINV），这一步计算的是：
- `(h * zeta_qinv mod 2^32) * Q = m * Q mod 2^32`

**Montgomery约简原理对比：**

```
传统Montgomery约简：
  输入: x = h * zeta
  步骤1: m = (x mod 2^32) * QINV mod 2^32
  步骤2: result = (x + m*Q) >> 32

Dilithium优化（预计算 zeta_qinv = zeta * QINV）：
  步骤1: h * zeta_qinv = x * QINV
  步骤2: h * zeta = x（得到x）
  步骤3: (h * zeta_qinv mod 2^32) * Q = m * Q
  步骤6: (x >> 32) + (m*Q >> 32) = (x + m*Q) >> 32
```

**第二步和第三步的区别：**

| 步骤 | 计算 | 得到什么 |
|------|------|---------|
| 第二步 | `h * zeta` | x（乘积本身） |
| 第三步 | `(h * zeta_qinv mod 2^32) * Q` | m*Q（Montgomery校正项） |

#### 第四步：提取并合并 h*zeta 的高32位

```asm
vmovshdup   %ymm\h, %ymm\h              # 提取h*zeta的高32位
vpblendd    $0xAA, %ymm12, %ymm\h, %ymm\h
```

**vmovshdup的作用**：

```
64位乘积布局（每个64位块）：
[低32位, 高32位]

vmovshdup 提取高32位（相当于 >> 32）：
h（原）= [h*z偶低, h*z偶高, h*z偶低, h*z偶高, ...]
h（后）= [h*z偶高, h*z偶高, h*z偶高, h*z偶高, ...]

ymm12（后）= [h*z奇高, h*z奇高, h*z奇高, h*z奇高, ...]
```

**vpblendd $0xAA 的作用**：

```
$0xAA = 0b10101010

选择掩码（1=从ymm12取，0=从h取）：
位:     7  6  5  4  3  2  1  0
        1  0  1  0  1  0  1  0

结果 = [h*z偶高, h*z奇高, h*z偶高, h*z奇高, h*z偶高, h*z奇高, h*z偶高, h*z奇高]
     = h*zeta 的 8 个高32位
     = (h * zeta) >> 32
```

#### 第五步：计算蝶形结果的中间值

```asm
vpsubd      %ymm\h, %ymm\l, %ymm12      # ymm12 = l - (h*z >> 32)
vpaddd      %ymm\h, %ymm\l, %ymm\l      # l = l + (h*z >> 32)
```

**注意**：这里使用的是 `(h*z >> 32)`，还不是完整的Montgomery约简结果。

#### 第六步：完成Montgomery约简

```asm
vmovshdup   %ymm13, %ymm13              # 提取(m*Q)的高32位
vpblendd    $0xAA, %ymm14, %ymm13, %ymm13  # 合并

vpaddd      %ymm13, %ymm12, %ymm\h      # h = (l - x>>32) + (m*Q>>32)
vpsubd      %ymm13, %ymm\l, %ymm\l      # l = (l + x>>32) - (m*Q>>32)
.endm
```

**完整计算**：

```
Montgomery约简结果 = (x + m*Q) >> 32
                   = (x >> 32) + (m*Q >> 32)

蝶形运算：
  t = (h * zeta) mod Q = Montgomery约简结果
  new_l = l + t
  new_h = l - t

展开后：
  new_l = l + (x>>32) + (m*Q>>32)
  new_h = l - (x>>32) - (m*Q>>32)
       = (l - x>>32) + (m*Q>>32)  （注意符号）
```

---

## 2. levels0t1宏详解

### 宏定义

```asm
.macro levels0t1 off
```

处理NTT的前两层，参数`off`是偏移量（0, 1, 2, 3）。

### 基本单位

```
YMM寄存器 = 256位 = 32字节 = 8个int32（每个int32占4字节）
偏移量单位 = 字节
系数索引 = 字节偏移 / 4
```

### Level 0 代码

```asm
/* level 0 */
vpbroadcastd    (_ZETAS_QINV+1)*4(%rsi), %ymm1   # 广播zeta[1]的QINV值
vpbroadcastd    (_ZETAS+1)*4(%rsi), %ymm2        # 广播zeta[1]

# 加载8个YMM寄存器
vmovdqa         0+32*\off(%rdi), %ymm4      # 偏移 0+32*off 字节
vmovdqa         128+32*\off(%rdi), %ymm5    # 偏移 128+32*off 字节
vmovdqa         256+32*\off(%rdi), %ymm6    # 偏移 256+32*off 字节
vmovdqa         384+32*\off(%rdi), %ymm7    # 偏移 384+32*off 字节
vmovdqa         512+32*\off(%rdi), %ymm8    # 偏移 512+32*off 字节
vmovdqa         640+32*\off(%rdi), %ymm9    # 偏移 640+32*off 字节
vmovdqa         768+32*\off(%rdi), %ymm10   # 偏移 768+32*off 字节
vmovdqa         896+32*\off(%rdi), %ymm11   # 偏移 896+32*off 字节

butterfly       4, 8    # 蝶形运算：YMM4和YMM8
butterfly       5, 9
butterfly       6, 10
butterfly       7, 11
```

### off=0 时的精确加载

| 寄存器 | 字节偏移 | 字节范围 | 系数索引范围 |
|--------|---------|---------|-------------|
| YMM4 | 0 | 0-31 | **0-7** |
| YMM5 | 128 | 128-159 | **32-39** |
| YMM6 | 256 | 256-287 | **64-71** |
| YMM7 | 384 | 384-415 | **96-103** |
| YMM8 | 512 | 512-543 | **128-135** |
| YMM9 | 640 | 640-671 | **160-167** |
| YMM10 | 768 | 768-799 | **192-199** |
| YMM11 | 896 | 896-927 | **224-231** |

**每个YMM加载的是8个连续的系数：**

```
YMM4 = [系数0, 系数1, 系数2, 系数3, 系数4, 系数5, 系数6, 系数7]
YMM8 = [系数128, 系数129, 系数130, 系数131, 系数132, 系数133, 系数134, 系数135]
```

### off=1 时的精确加载

| 寄存器 | 字节偏移 | 系数索引范围 |
|--------|---------|-------------|
| YMM4 | 32 | **8-15** |
| YMM5 | 160 | **40-47** |
| YMM6 | 288 | **72-79** |
| YMM7 | 416 | **104-111** |
| YMM8 | 544 | **136-143** |
| YMM9 | 672 | **168-175** |
| YMM10 | 800 | **200-207** |
| YMM11 | 928 | **232-239** |

### Level 0 配对关系

```
butterfly(4, 8): YMM4 和 YMM8 配对

off=0: 系数 [0-7]   ←→ 系数 [128-135]   (距离128)
off=1: 系数 [8-15]  ←→ 系数 [136-143]   (距离128)
off=2: 系数 [16-23] ←→ 系数 [144-151]   (距离128)
off=3: 系数 [24-31] ←→ 系数 [152-159]   (距离128)

butterfly(5, 9): YMM5 和 YMM9 配对

off=0: 系数 [32-39]  ←→ 系数 [160-167]  (距离128)
off=1: 系数 [40-47]  ←→ 系数 [168-175]  (距离128)
off=2: 系数 [48-55]  ←→ 系数 [176-183]  (距离128)
off=3: 系数 [56-63]  ←→ 系数 [184-191]  (距离128)

butterfly(6, 10): YMM6 和 YMM10 配对

off=0: 系数 [64-71]  ←→ 系数 [192-199]  (距离128)
...

butterfly(7, 11): YMM7 和 YMM11 配对

off=0: 系数 [96-103] ←→ 系数 [224-231]  (距离128)
...
```

### 内存布局图

```
多项式系数在内存中的布局（256个int32，共1024字节）：

字节偏移:  0    32   64   96   128  160  192  224  256  288  ...
           │    │    │    │    │    │    │    │    │    │
           ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼
系数索引:  0-7  8-15 16-23 24-31 32-39 40-47 48-55 56-63 64-71 72-79 ...
           │                              │
           └─── YMM4 (off=0) ─────────────┘
           
                    │                              │
                    └─── YMM5 (off=0) ─────────────┘
                    
                                                     │
                                                     ...
                                                     
           512  544  576  608  640  672  704  736  768  800  ...
           │    │    │    │    │    │    │    │    │    │
           ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼    ▼
系数索引: 128-135 ...                      160-167 ...
           │                              │
           └─── YMM8 (off=0) ─────────────┘
           
                    │                              │
                    └─── YMM9 (off=0) ─────────────┘

Level 0 配对示意 (off=0):
           
           YMM4: [0-7]                      YMM8: [128-135]
                 │                               │
                 └─────── 配对距离128 ───────────┘
                 
           YMM5: [32-39]                     YMM9: [160-167]
                 │                               │
                 └─────── 配对距离128 ───────────┘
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

**Level 1 配对示意 (off=0)：**

```
butterfly(4, 6): 
  YMM4: [0-7]    ←→  YMM6: [64-71]    (距离64)
  
butterfly(5, 7):
  YMM5: [32-39]  ←→  YMM7: [96-103]  (距离64)
  
butterfly(8, 10):
  YMM8: [128-135] ←→  YMM10: [192-199]  (距离64)
  
butterfly(9, 11):
  YMM9: [160-167] ←→  YMM11: [224-231]  (距离64)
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

### butterfly宏执行流程

```
输入: l (even系数), h (odd系数), zeta

步骤1: 计算 h * zeta_qinv（用于Montgomery约简）
       ymm13 = h[偶] * zeta_qinv[偶]
       ymm14 = h[奇] * zeta_qinv[奇]

步骤2: 计算 h * zeta = x（乘积本身）
       h = h[偶] * zeta[偶]
       ymm12 = h[奇] * zeta[奇]

步骤3: 计算 (h * zeta_qinv mod 2^32) * Q = m * Q
       ymm13 = ymm13 * Q
       ymm14 = ymm14 * Q

步骤4: 提取 x >> 32（乘积高32位）
       h = (x >> 32) 的8个值

步骤5: 计算蝶形中间值
       ymm12 = l - (x >> 32)
       l = l + (x >> 32)

步骤6: 完成Montgomery约简
       ymm13 = (m * Q) >> 32
       h = ymm12 + ymm13 = l - (x>>32) + (m*Q>>32)
       l = l - ymm13 = l + (x>>32) - (m*Q>>32)

输出: new_l, new_h（蝶形运算结果）
```

### 核心设计思想

| 设计 | 说明 |
|------|------|
| **双表预计算** | ZETAS + ZETAS_QINV，减少运行时乘法 |
| **Montgomery内联** | 约简步骤融入蝶形运算 |
| **分层处理** | Level 0-1 简单配对，Level 2-7 需要shuffle |
| **向量化** | 每次处理8个系数 |

### 精妙的加载策略
```
┌─────────────────────────────────────────────────────────────┐
│                    加载/存储策略                            │
├─────────────────────────────────────────────────────────────┤
│  Level 0-1 (levels0t1):                                     │
│    - 加载一次（8个YMM）                                     │
│    - 处理两层蝶形运算                                       │
│    - 存储一次                                               │
│                                                             │
│  Level 2-7 (levels2t7):                                     │
│    - 加载一次（8个YMM）                                     │
│    - 处理六层蝶形运算                                       │
│    - 存储一次                                               │
│                                                             │
│  总计：8层处理，只加载2次、存储2次！                        │
└─────────────────────────────────────────────────────────────┘  
```

关键技巧：寄存器内重排
Level 2-7 不需要重新加载，因为：

```
Level 2 后: shuffle8 重排 → 为 Level 3 准备好配对
Level 3 后: shuffle4 重排 → 为 Level 4 准备好配对
Level 4 后: shuffle2 重排 → 为 Level 5 准备好配对
Level 5 后: 内部重排     → 为 Level 6 准备好配对
Level 6 后: 内部重排     → 为 Level 7 准备好配对
Level 7 后: 最终重排存储
```

所有重排都在寄存器内完成，无需内存访问！

---

## 附录：函数签名

```c
// C语言接口
void ntt_avx(__m256i *a, const __m256i *qdata);

// 参数说明：
// a:     指向256个int32系数的数组（作为__m256i指针）
// qdata: 指向预计算常量表的指针
```
