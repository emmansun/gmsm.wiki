# 简介
This is the pure golang code to study SM4 implementation with AESENCLAST instruction.

[sm4 with AESENCLAST](https://gist.github.com/emmansun/ae4677d71c75ff8407d5f5b3a884f5d2)

We combine various linear operations into two affine transforms (one on 
each side), A1 and A2. Here affine transform consists of a multiplication 
with a 8x8 binary matrix M and addition of a 8-bit constant C.
```
SM4-S(x) = A2(AES-S(A1(x))
A1(x) = M1*x + C1
A2(x) = M2*x + C2
```

The combinations of (M1, C1, M2, C2) or (A1, A2) are not unique.

Known (M1, C1, M2, C2), please reference [sm4 with AESENCLAST](https://gist.github.com/emmansun/ae4677d71c75ff8407d5f5b3a884f5d2) and [AES 和 SM4 S盒複合域實現方法python code](https://gist.github.com/emmansun/9f8d449072f6048538add79bd146b661). In [AES 和 SM4 S盒複合域實現方法python code](https://gist.github.com/emmansun/9f8d449072f6048538add79bd146b661), we found 8 groups of (M1, C1, M2, C2). 其实按[A very compact Rijndael S-box](https://calhoun.nps.edu/bitstream/handle/10945/791/NPS-MA-04-001.pdf?sequence=1&isAllowed=y)，这八组对应**E All Possible Bases**的八组正规基：1 4 19 22 37 40 55 58，另外还有73 76 91 94 109 112 127 130八组正规基，其它都是混合基或者多项式基，共432组，它们都假设trace is unity。

```
{(M1, C1, M2, C2) | SM4-S(x) = A2(AES-S(A1(x)), A1(x) = M1*x + C1, A2(x) = M2*x + C2}
```

# 计算、收集的(M1, C1, M2, C2)列表：
```
//以下为计算获得
M1= 0x96 ,0x47 ,0xe9 ,0x3d ,0xde ,0x65 ,0xac ,0xa7
C1= 0x69
M2= 0xfa ,0x64 ,0xb4 ,0x0a ,0x41 ,0xdd ,0x01 ,0xc1
C2= 0x61

M1= 0x52 ,0xbc ,0x2d ,0x02 ,0x9e ,0x25 ,0xac ,0x34
C1= 0x65
M2= 0xcb ,0x9a ,0x0a ,0xb4 ,0xc7 ,0xac ,0x87 ,0x4e
C2= 0x2f

M1= 0x5d ,0x50 ,0x22 ,0x1a ,0xb9 ,0x7d ,0x28 ,0x4c
C1= 0x3e
M2= 0xd3 ,0xba ,0x1d ,0x65 ,0x47 ,0x4c ,0x0e ,0x48
C2= 0x6c

M1= 0xe6 ,0xab ,0x99 ,0x5a ,0x86 ,0x42 ,0x28 ,0x24
C1= 0x8e
M2= 0x2d ,0x8b ,0x65 ,0x1d ,0xc8 ,0xfb ,0x81 ,0xce
C2= 0xe9

M1= 0xd1 ,0x37 ,0xae ,0xce ,0x05 ,0x45 ,0xec ,0xdd
C1= 0x86
M2= 0x50 ,0x16 ,0x5b ,0x2a ,0x53 ,0x92 ,0x62 ,0x33
C2= 0x3c

M1= 0xee ,0xb3 ,0x91 ,0x75 ,0xc1 ,0x81 ,0xec ,0x8a
C1= 0xd6
M2= 0x19 ,0x56 ,0x2a ,0x5b ,0xa4 ,0xea ,0x95 ,0x0b
C2= 0x4d

M1= 0x4d ,0x1f ,0x32 ,0xfe ,0x8e ,0xb1 ,0x17 ,0xd5
C1= 0xce
M2= 0xe8 ,0x28 ,0x74 ,0xc3 ,0xfc ,0x32 ,0x02 ,0x6b
C2= 0x81

M1= 0x0d ,0x9b ,0x72 ,0x3a ,0x35 ,0x0a ,0x17 ,0x06
C1= 0x23
M2= 0xa8 ,0x61 ,0xc3 ,0x74 ,0xc4 ,0x8c ,0x3a ,0x9c
C2= 0x3b

//https://github.com/mjosaarinen/sm4ni
M1= 0x14, 0x2e, 0x16, 0x8a, 0x60, 0x0d, 0x9b, 0x66
C1= 0x01
M2= 0xfe, 0x54, 0xaf, 0xdd, 0xf7, 0xf9, 0xac, 0xe2
C2= 0x34
```

# Evolution path

sm4_box_aesenclast <-> sm4_box_aesbox_1 <-> sm4_box_aesbox_2 <-> sm4_box_aesbox_3 <-> sm4_box_aesbox_4

**We note that each affine transform can be constructed from XOR of two 4x8-bit table lookups, which we implement with constant time byte shuffle instructions (each 16-entry table is in a single 128-bit register).**

```golang
sm4_box_aesenclast
	y := mm_and_si128(x, const_0f)
	y = mm_shuffle_epi8(a1l, y)
	x = mm_srli_epi64(x, 4)
	x = mm_and_si128(x, const_0f)
	x = xor(mm_shuffle_epi8(a1h, x), y)

	x = mm_shuffle_epi8(x, shift_row_inv)
	x = mm_aesenclast_si128(x, const_0f)

	y = mm_andnot_si128(x, const_0f)
	y = mm_shuffle_epi8(a2l, y)
	x = mm_srli_epi64(x, 4)
	x = mm_and_si128(x, const_0f)
	x = xor(mm_shuffle_epi8(a2h, x), y)

sm4_box_aesbox_1 
	var y __m128i
	for i := 0; i < 16; i++ {
		y.bytes[i] = a1l.bytes[x.bytes[i]&0xf] ^ a1h.bytes[x.bytes[i]>>4]
	}
	x = y

	for i := 0; i < 16; i++ {
		x.bytes[i] = aes_sbox[x.bytes[i]] ^ 0xf
	}

	for i := 0; i < 16; i++ {
		y.bytes[i] = a2l.bytes[(^x.bytes[i])&0xf] ^ a2h.bytes[x.bytes[i]>>4]
	}

sm4_box_aesbox_2 
	for i := 0; i < 16; i++ {
		v := x.bytes[i]
		v = a1l.bytes[v&0xf] ^ a1h.bytes[v>>4]     // v = A1(x)
		v = aes_sbox[v] ^ 0xf                      // v = AES-S(A1(x)) XOR 0x0f
		v = a2l.bytes[^v&0xf] ^ a2h.bytes[v>>4]    // v = A2(AES-S(A1(x)))
		x.bytes[i] = v
	}

sm4_box_aesbox_3 
	for i := 0; i < 16; i++ {
		v := x.bytes[i]
		v = a1l.bytes[v&0xf] ^ a1h.bytes[v>>4]

		v = aes_sbox[v]

		v = a2l.bytes[v&0xf] ^ a2h.bytes[v>>4]

		x.bytes[i] = v
	}

sm4_box_aesbox_4
	for i := 0; i < 16; i++ {
		v := x.bytes[i]
		v = a1_table[v]

		v = aes_sbox[v]

		v = a2_table[v]

		x.bytes[i] = v
	} 
```
## How to calculate lookup table from M, C?
```golang
// {Mi+C | i>=0 && i<256}

// Generate lookup table based on M matrix and C
func gen_lookup_table(m [8]byte, c byte) {
	for i := 0; i < 16; i++ {
		for j := 0; j < 16; j++ {
			x := ((byte(bits.OnesCount8(byte(i*16+j)&m[0])) & 1) << 7) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[1])) & 1) << 6) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[2])) & 1) << 5) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[3])) & 1) << 4) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[4])) & 1) << 3) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[5])) & 1) << 2) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[6])) & 1) << 1) ^
				((byte(bits.OnesCount8(byte(i*16+j)&m[7])) & 1) << 0) ^ c
			fmt.Printf("0x%02X, ", x)
		}
		fmt.Println()
	}
}
```
Below python code is more intuitive:
```python
from pyfinite import genericmatrix

XOR = lambda x,y:x^y
AND = lambda x,y:x&y
DIV = lambda x,y:x


def to_matrix(x):
    m = genericmatrix.GenericMatrix(size=(8,8), zeroElement=0, identityElement=1, add=XOR, mul=AND, sub=XOR, div=DIV)
    for i in range(8):
        m.SetRow(i, [(x[i] & 0x80) >> 7, (x[i] & 0x40) >> 6, (x[i] & 0x20) >> 5, (x[i] & 0x10) >> 4, (x[i] & 0x08) >> 3, (x[i] & 0x04) >> 2, (x[i] & 0x02) >> 1, (x[i] & 0x01) >> 0]) 
    return m

def matrix_col_byte(c):
    return (c[0] << 7) ^ (c[1] << 6) ^ (c[2] << 5) ^ (c[3] << 4) ^ (c[4] << 3) ^ (c[5] << 2) ^ (c[6] << 1) ^ (c[7] << 0)

def gen_lookup(m, c):
    Mmatrix = to_matrix(m)
    table = []
    for i in range(256):
        Imatrix = genericmatrix.GenericMatrix(size=(8, 1), zeroElement=0, identityElement=1, add=XOR, mul=AND, sub=XOR, div=DIV)
        for j in range (8):
            Imatrix.SetRow(j, [(i >> (7 - j)) & 1])
        tmp = Mmatrix * Imatrix
        table.append(matrix_col_byte(tmp.GetColumn(0)) ^ c)    
    return table

def print_table(table):
    for i, s in enumerate(table):
        print(f'0x%02X'%s,',', end='')    
        if (i+1) % 16 == 0:
            print()

print_table(gen_lookup([0xfe, 0x54, 0xaf, 0xdd, 0xf7, 0xf9, 0xac, 0xe2], 0x34))
```

## How to calculate M, C from lookup table?

    1.The first element of the table, T[0] should be the C.
    2.Use T[1] XOR T[0], T[2] XOR T[0], T[4] XOR T[0], T[8] XOR T[0], T[16] XOR T[0], T[32] XOR T[0], T[64] XOR T[0], T[128] XOR T[0] to calculate matrix M.

Below is sample
```
               1          2        3         4         5         6        7         8         

               00000110   01110011 01110101  11100101  11100011  10010110 10010000  01010110  
0x00,          0x06,      0x73     0x75      0xE5      0xE3      0x96     0x90      0x56      
1 10100010
2 01001001
3 11111011
4 00001001
5 10101011
6 01000000
7 11100010
8 00010010
9 

00010010
00001001
01001001
10100010
01010110
11100101         
01110011
00000110

               1          2        3         4         5         6        7         8         

               00111100   10101001           11111010                               10110110     
0x00           0x3c       0xa9               0xfa                                   0xb6
1 11011100
2 10101111
3
4 11011101 
5 
6
7
8 10111111

10111111
11011101
10101111
11011100
10110110
11111010
10101001
00111100
```

```golang
// Generate matrix based on lookup table
func gen_matrix(lookup [256]byte) (m [8]byte) {
	c := lookup[0]
	m80 := lookup[0x80] ^ c
	m40 := lookup[0x40] ^ c
	m20 := lookup[0x20] ^ c
	m10 := lookup[0x10] ^ c
	m08 := lookup[0x08] ^ c
	m04 := lookup[0x04] ^ c
	m02 := lookup[0x02] ^ c
	m01 := lookup[0x01] ^ c

	m[0] = (m80 & 0x80) ^ ((m40 & 0x80) >> 1) ^ ((m20 & 0x80) >> 2) ^ ((m10 & 0x80) >> 3) ^ ((m08 & 0x80) >> 4) ^ ((m04 & 0x80) >> 5) ^ ((m02 & 0x80) >> 6) ^ ((m01 & 0x80) >> 7)
	m[1] = ((m80 & 0x40) << 1) ^ (m40 & 0x40) ^ ((m20 & 0x40) >> 1) ^ ((m10 & 0x40) >> 2) ^ ((m08 & 0x40) >> 3) ^ ((m04 & 0x40) >> 4) ^ ((m02 & 0x40) >> 5) ^ ((m01 & 0x40) >> 6)
	m[2] = ((m80 & 0x20) << 2) ^ ((m40 & 0x20) << 1) ^ (m20 & 0x20) ^ ((m10 & 0x20) >> 1) ^ ((m08 & 0x20) >> 2) ^ ((m04 & 0x20) >> 3) ^ ((m02 & 0x20) >> 4) ^ ((m01 & 0x20) >> 5)
	m[3] = ((m80 & 0x10) << 3) ^ ((m40 & 0x10) << 2) ^ ((m20 & 0x10) << 1) ^ (m10 & 0x10) ^ ((m08 & 0x10) >> 1) ^ ((m04 & 0x10) >> 2) ^ ((m02 & 0x10) >> 3) ^ ((m01 & 0x10) >> 4)
	m[4] = ((m80 & 0x08) << 4) ^ ((m40 & 0x08) << 3) ^ ((m20 & 0x08) << 2) ^ ((m10 & 0x08) << 1) ^ (m08 & 0x08) ^ ((m04 & 0x08) >> 1) ^ ((m02 & 0x08) >> 2) ^ ((m01 & 0x08) >> 3)
	m[5] = ((m80 & 0x04) << 5) ^ ((m40 & 0x04) << 4) ^ ((m20 & 0x04) << 3) ^ ((m10 & 0x04) << 2) ^ ((m08 & 0x04) << 1) ^ (m04 & 0x04) ^ ((m02 & 0x04) >> 1) ^ ((m01 & 0x04) >> 2)
	m[6] = ((m80 & 0x02) << 6) ^ ((m40 & 0x02) << 5) ^ ((m20 & 0x02) << 4) ^ ((m10 & 0x02) << 3) ^ ((m08 & 0x02) << 2) ^ ((m04 & 0x02) << 1) ^ (m02 & 0x02) ^ ((m01 & 0x02) >> 1)
	m[7] = ((m80 & 0x01) << 7) ^ ((m40 & 0x01) << 6) ^ ((m20 & 0x01) << 5) ^ ((m10 & 0x01) << 4) ^ ((m08 & 0x01) << 2) ^ ((m04 & 0x01) << 2) ^ ((m02 & 0x01) << 1) ^ (m01 & 0x01)
	return
}
```
Similar python code:
```python
from pyfinite import genericmatrix


def XOR(x, y): return x ^ y
def AND(x, y): return x & y
def DIV(x, y): return x


def matrix_from_cols(cols):
    m = genericmatrix.GenericMatrix(size=(8, 8), zeroElement=0, identityElement=1, add=XOR, mul=AND, sub=XOR, div=DIV)
    for i in range (8):
        k = 7 - i
        j = 1 << k
        m.SetRow(i, [(cols[0] & j) >> k, (cols[1] & j) >> k, (cols[2] & j) >> k, (cols[3] & j) >> k, (cols[4] & j) >> k, (cols[5] & j) >> k, (cols[6] & j) >> k, (cols[7] & j) >> k])    
    return m


def gen_matrix_based_table(table):
    return matrix_from_cols([table[0x80] ^ table[0], table[0x40] ^ table[0], table[0x20] ^ table[0], table[0x10] ^ table[0], table[0x08] ^ table[0], table[0x04] ^ table[0], table[0x02] ^ table[0], table[0x01] ^ table[0]])
```
# Reference
* [AES-NI used in SM4](https://github.com/mjosaarinen/sm4ni)
* [Advanced Encryption Standard (AES)](https://www.nist.gov/publications/advanced-encryption-standard-aes)
* [aes和sm4s盒复合域实现方法](http://zongyue.top:8090/archives/aes%E5%92%8Csm4s%E7%9B%92%E5%A4%8D%E5%90%88%E5%9F%9F%E5%AE%9E%E7%8E%B0%E6%96%B9%E6%B3%95)
* [A Very Compact S-box for AES](https://www.iacr.org/archive/ches2005/032.pdf)
* [A very compact Rijndael S-box](https://calhoun.nps.edu/bitstream/handle/10945/791/NPS-MA-04-001.pdf?sequence=1&isAllowed=y)