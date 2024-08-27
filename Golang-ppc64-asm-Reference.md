# Reference
- https://golang.google.cn/cmd/internal/obj/ppc64/

# 向量指令
## 算术加减、减法
### 加法
- VADDCUQ，对应s390x的VACCQ，计算进位。
- VADDUQM，对应s390x的VAQ，计算两个数之和的低128位。
- VADDECUQ，对应s390x的VACCCQ，带进位加，计算进位。 
- VADDEUQM，对应s390x的VACQ，带进位加，两个数和进位的总和的低128位。

（中间的Q代表位宽）
### 减法
- VSUBCUQ，对应s390x的VSCBIQ，计算借位
- VSUBUQM，对应s390x的VSQ，计算两数之差，结果是差值的低128位。
- VSUBECUQ，对应s390x的VSBCBIQ，带借位减，计算借位
- VSUBEUQM，对应s390x的VSBIQ，带借位减，计算结果的低128位。


