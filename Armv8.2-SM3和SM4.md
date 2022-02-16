## SM3 arm64 plain asm on arm64-graviton2
    go test -v -short -bench . -run=^$ ./...
    goos: linux
    goarch: arm64
    pkg: github.com/emmansun/gmsm/sm3
    BenchmarkHash8Bytes
    BenchmarkHash8Bytes-2     	 2738724	       438.4 ns/op	  18.25 MB/s
    BenchmarkHash1K
    BenchmarkHash1K-2         	  192519	      6232 ns/op	 164.32 MB/s
    BenchmarkHash8K
    BenchmarkHash8K-2         	   24950	     48112 ns/op	 170.27 MB/s
    BenchmarkHash8K_SH256
    BenchmarkHash8K_SH256-2   	  223354	      5369 ns/op	1525.81 MB/s
    PASS
    ok  	github.com/emmansun/gmsm/sm3	5.857s

和CPU指令级别的差距基本上是10倍！

## SM4 with AES
AESE指令相当于：
1. AddRoundKey(state, RoudKey)	
1. ShiftRows(State)
1. SubBytes(State)

所以，如果RoundKey = 0, 那么AESE相当于执行了
1. ShiftRows(State)
1. SubBytes(State)

```
    go test -v -short -bench . -run=^$ ./...
    goos: linux
    goarch: arm64
    pkg: github.com/emmansun/gmsm/sm4
    BenchmarkEncrypt
    BenchmarkEncrypt-2   	 2145859	       559.1 ns/op	  28.62 MB/s
    BenchmarkDecrypt
    BenchmarkDecrypt-2   	 2145296	       559.4 ns/op	  28.60 MB/s
    BenchmarkExpand
    BenchmarkExpand-2    	 2064466	       581.2 ns/op
    PASS
    ok  	github.com/emmansun/gmsm/sm4	5.334s
```

## Reference
SM3和SM4 CPU指令实现，找不到相关CPU环境，mark先。
1. [Summary of A64 cryptographic instructions](https://developer.arm.com/documentation/100076/0100/a64-instruction-set-reference/a64-cryptographic-algorithms/a64-cryptographic-instructions?lang=en)
1. [Arm A64 Instruction Set Architecture](https://developer.arm.com/documentation/100076/0100/a64-instruction-set-reference/a64-cryptographic-algorithms/a64-cryptographic-instructions?lang=en)
1. [linux arm64 crypto](http://www.dydata.cc/Admin/NavFolder/%60linux%60kernel%60linux-5%7C0%60arch%60arm64%60crypto%60) / (https://github.com/torvalds/linux/tree/master/arch/arm64/crypto)
1. [A Quick Guide to Go's Assembler](https://go.dev/doc/asm)
1. [Golang arm instructions mapping](https://pkg.go.dev/cmd/internal/obj/arm64)
1. [A C/C++ header file that converts Intel SSE intrinsics to Arm/Aarch64 NEON intrinsics.](https://github.com/DLTcollab/sse2neon)
1. [asm2go](https://github.com/anonymouse64/asm2go)