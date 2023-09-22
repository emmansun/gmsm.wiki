# 定义
$FF2(X, Y, Z) = (X \land Y) \lor (X \land Z) \lor (Y \land Z)$  
$GG2(X, Y, Z) = (X \land Y) \lor (\lnot X \land Z)$

# 等价公式
$FF2(X, Y, Z) = (X \land Y) \bigoplus (X \land Z) \bigoplus (Y \land Z)$  
$GG2(X, Y, Z) = (Y \bigoplus Z) \land X \bigoplus Z$

# 应用
特别式GG2，其等价公式相比原来的公式，因其简单，具有一定的性能优势。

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
TODO