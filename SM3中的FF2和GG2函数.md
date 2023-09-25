# 定义
$FF2(X, Y, Z) = (X \land Y) \lor (X \land Z) \lor (Y \land Z)$  
$GG2(X, Y, Z) = (X \land Y) \lor (\lnot X \land Z)$

# 等价公式
$FF2(X, Y, Z) = (X \land Y) \bigoplus (X \land Z) \bigoplus (Y \land Z)$  
$GG2(X, Y, Z) = (Y \bigoplus Z) \land X \bigoplus Z$  
  
GG2等价公式初次见于[Intel® Integrated Performance Primitives Cryptography](https://github.com/intel/ipp-crypto)
# 应用
特别是GG2，其等价公式相比原来的公式，因其简单，具有一点点性能优势（不明显），也可以省一个寄存器，还有就是ANDN指令属于[BMI1](https://en.wikipedia.org/wiki/X86_Bit_manipulation_instruction_set#BMI1_(Bit_Manipulation_Instruction_Set_1))，有些老机器不支持。  
  
原公式：
```asm
	MOVL     f, y3;                              \
	ANDL     e, y3;                              \ // y3 = e AND f
	ANDNL    g, e, y1;                           \ // y1 = NOT(e) AND g
	ORL      y3, y1;                             \ // y1 = (e AND f) OR (NOT(e) AND g)
```
等价公式：
```asm
	MOVL     f, y1;                              \
	XORL     g, y1;                              \
	ANDL     e, y1;                              \
	XORL     g, y1;                              \ // y1 = GG2(e, f, g)
```

# 验证

|X|Y|Z|$(X \land Y) \lor (X \land Z) \lor (Y \land Z)$ |$(X \land Y) \bigoplus (X \land Z) \bigoplus (Y \land Z)$|$(X \land Y) \lor (\lnot X \land Z)$|$(Y \bigoplus Z) \land X \bigoplus Z$|
|----|----|----|----|----|----|----|
|0|0|0|0|0|0|0|
|0|0|1|0|0|1|1|
|0|1|0|0|0|0|0|
|0|1|1|1|1|1|1|
|1|0|0|0|0|0|0|
|1|0|1|1|1|0|0|
|1|1|0|1|1|1|1|
|1|1|1|1|1|1|1|

# 证明
Ask help https://math.stackexchange.com/questions/4775054/how-to-prove-below-two-logic-formulas