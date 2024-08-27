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
所以，两个数相加要同时使用多个指令。下面示例演示 T2||T1||T0 = T1||T0 + RED2||RED1。
```asm
	VADDCUQ  T0, RED1, CAR1       // VACCQ  T0, RED1, CAR1
	VADDUQM  T0, RED1, T0         // VAQ    T0, RED1, T0
	VADDECUQ T1, RED2, CAR1, CAR2 // VACCCQ T1, RED2, CAR1, CAR2
	VADDEUQM T1, RED2, CAR1, T1   // VACQ   T1, RED2, CAR1, T1
	VADDUQM  T2, CAR2, T2         // VAQ    T2, CAR2, T2
```
### 减法
- VSUBCUQ，对应s390x的VSCBIQ，计算借位
- VSUBUQM，对应s390x的VSQ，计算两数之差，结果是差值的低128位。
- VSUBECUQ，对应s390x的VSBCBIQ，带借位减，计算借位
- VSUBEUQM，对应s390x的VSBIQ，带借位减，计算结果的低128位。

下面示例演示 T2||TT1||TT0 = T2||T1||T0 - ZERO||PH||PL。T2是借位。  
```asm
	VSUBCUQ  T0, PL, CAR1       // VSCBIQ  PL, T0, CAR1
	VSUBUQM  T0, PL, TT0        // VSQ     PL, T0, TT0
	VSUBECUQ T1, PH, CAR1, CAR2 // VSBCBIQ T1, PH, CAR1, CAR2
	VSUBEUQM T1, PH, CAR1, TT1  // VSBIQ   T1, PH, CAR1, TT1
	VSUBEUQM T2, ZER, CAR2, T2  // VSBIQ   T2, ZER, CAR2, T2
```

## 算术乘法


