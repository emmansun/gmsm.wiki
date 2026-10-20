---

# RISC-V64 Cryptography Optimization Guide (gmsm)

This page summarizes the RISC-V64 optimization experience accumulated in the gmsm project: SM2/SM3/SM4/SM9/ZUC, ML-KEM, ML-DSA, Keccak-x4, XTS, bigmod, and the supporting runtime detection layer. It covers three distinct optimization "lanes" on this architecture:

| Lane | Extensions required | Used by |
|------|--------------------|---------|
| Scalar (GPR only, + Zbb/M) | base ISA, Zbb bitmanip, M multiply | SM2 P-256, SM9 gfP, bigmod, SM3 fallback |
| RVV 1.0 (generic vector) | `V` extension | ML-KEM, ML-DSA, XTS tweaks, Keccak-x4, ZUC, SM4 GCM GHASH |
| Vector crypto (Zvk*) | Zvbb/Zvkb/Zvksed/Zvksh/Zvkned/Zvkg/Zvbc | SM3, SM4 (+GCM), ZUC (core + EIA) |

---

## 1. Go Assembly on RISC-V64 — Fundamentals

### 1.1 No flags register → carry emulation via SLTU

RISC-V has no carry flag. Every multi-precision add/sub must materialize carries explicitly. The project uses a standard macro family (shared verbatim between `sm2ec/p256_asm_riscv64.s` and `sm9/bn256/gfp_riscv64.s`):

```asm
// res = a + b + carryIn;  carryOut = 0 or 1
#define ADCS(carryIn, a, b, res, carryOut, carryTmp) \
	ADD a, b, res        \
	SLTU a, res, carryTmp \
	ADD carryIn, res, res \
	SLTU carryIn, res, carryOut \
	OR carryTmp, carryOut, carryOut
```

- `SLTU a, res, carryTmp` detects the wrap of `a+b` (unsigned less-than).
- One chained add-with-carry costs ~4 instructions instead of 1 on AMD64 (`ADCQ`).
- The **last limb of a subtraction skips the carry check** (`SUB x3, const3, x3 // last one no need to check carry`) — a small but consistent win.
- For 128-bit `hi:lo = x*y`, use the `M` extension pair `MUL` (low) + `MULHU` (unsigned high).

### 1.2 Register and stack rules

- `X0` = hardwired zero, `X2` = SP, **`X4` is the thread pointer (TP) and must never be used as a scratch register**.
- One file notes **X31 is unusable in Go asm on riscv64** (assembler/linker constraint) — the SM3 scalar code reuses `X7` as helper instead: `#define hlp0 X7 // it seems we can't use X31 here`.
- **The first 8 bytes of a Go stack frame are reserved and must not be overwritten**: `#define stackaddress(index) ((index)*4+8)(RSP) // we CAN NOT overwrite the first 8 bytes space!`. Stack spills (message schedules, counter blocks, pack buffers) always start at offset 8.
- Sub-word ops: `MOVBU`/`MOVHU`/`MOVWU` for unsigned loads, `MOVB`/`MOVH`/`MOVW` for stores, and `ADDW`/`SLLW`/`RORW`/`SLTU` (32-bit) forms to avoid false dependencies on the upper 32 bits.
- Zbb gives scalar byte-swap (`REV8`) and both rotate forms (`ROR`, `RORW`) — used heavily by SM3 (rotations) and big-endian load/store.

### 1.3 WORD-encoded instructions (very important)

The Go assembler's RISC-V backend lags the vector-crypto ISA. Most Zvk instructions are emitted as raw words with explicit bitfields (opcode `0x77` = OP-P):

```asm
// vsm4r.vs Vd, Vs2  — OP-P(0x77) | funct6=101001,vm=1 → 0x53
#define VSM4R_VS(Vd, Vs2) \
	WORD $((0x53 << 25) | ((Vs2) << 20) | (0x10 << 15) | (2 << 12) | ((Vd) << 7) | 0x77)
```

Encodings used in this project (format: `funct7/funct6 | vs2 | vs1/imm | funct3=010 | vd | 0x77`):

| Instruction | Extension | funct7 (bits 31:25) | vs1 field | Source file |
|---|---|---|---|---|
| `vsm3c.vi vd, vs2, imm` | Zvksh | `0x57` | imm5 | `sm3block_zvksh_riscv64.s` |
| `vsm3me.vv vd, vs2, vs1` | Zvksh | `0x41` | vs1 | same |
| `vsm4k.vi vd, vs2, imm` | Zvksed | `0x43` | imm5 | `asm_zvksed_riscv64.s` |
| `vsm4r.vv vd, vs2` | Zvksed | `0x51` | `0x10` | same |
| `vsm4r.vs vd, vs2` | Zvksed | `0x53` | `0x10` | same |
| `vgmul.vv vd, vs2` | Zvkg | `0x51` | 0 | `gcm_zvksed_riscv64.s` |
| `vghsh.vv vd, vs2, vs1` | Zvkg | `0x59` | vs1 | same |
| `vaesef.vv / .vs` | Zvkned | `0x51` / `0x53` | `0x03` | `zuc/asm_riscv64.s` |

Reference for building these: `golang/go/src/cmd/internal/obj/riscv/inst.go`. **Note the operand-order gotcha documented in the GCM file**: for `vghsh.vv`, the hash subkey H goes in the *Vs2* slot and the data block in *Vs1* — swapped relative to intuition.

A practical pattern: keep a comment next to each `WORD` showing the intended mnemonic (`// VSM4RVS V16, V4`) — the macro-comment style doubles as documentation and aids future migration when the assembler gains mnemonics.

### 1.4 Scalar RVV usage conventions

- `VSETIVLI $n, E/sew, M/lmul, TA, MA, X0` for fixed sizes (most crypto blocks are 128/256-bit, so `VSETIVLI $4, E32, M1` or `$16, E8, M1` dominates).
- `VSETVLI` strip-mining only where data length is genuinely variable (see §4).
- Vector register naming via `#define` blocks (`V4` data, `V8/V10/.../V22` round keys, `V24` constant) keeps 800-line GCM files readable.

---

## 2. RVV Design Patterns (generic `V` extension)

These patterns recur across `mlkem`, `mldsa`, `zuc`, `keccakx4`, `xts`, and `sm4`:

### 2.1 Modulo-q reduction without compares

```asm
// Reduce x < 2q into [0, q)
#define REDUCE_ONCE_RVV(x, tmp) \
	VSUBVX Q, x, tmp;    // x - q
	VSRAVI $31, tmp, x;  // sign-extend (all-ones if negative)
	VANDVX Q, x, x;      // mask by q
	VADDVV x, tmp, x     // add back if negative
```

RVV has no `VPCMPGTD`-style all-ones-lane compare producing vector masks; the idiomatic replacement is **arithmetic-shift sign extraction + `VANDVX`**. The shift amount tracks SEW (`$31` for E32, `$15` for E16).

### 2.2 Montgomery multiplication — two kernel styles

**(a) Hi/lo split kernel** (ML-DSA E32, ML-KEM E16): RVV has no fused 32×32→64 multiply, so low and high halves are computed separately and — critically — **the carry from `low(a*b) + low(m*q)` must be fixed up**:

```asm
VMULVV   b, a, lo            // low(a*b)
VMULHUVV b, a, dst           // high(a*b), unsigned (operands are canonical residues)
VMULVX   QNEGINV, lo, m      // m = lo * (-q^-1) mod 2^sew
VMINUVX  ONE, lo, lo         // lo = carry bit (0 or 1)  ← the fixup
VMULHUVX Q, m, m             // high(m*q)
VADDVV   lo, dst, dst; VADDVV m, dst, dst
REDUCE_ONCE_RVV(dst, lo)
```

**(b) Widening kernel** (ML-KEM, `MONT_MUL_WIDE_VV`): uses widening multiply + narrowing to get an exact 5-instruction kernel — possible only when q fits E16 and widening to E32 is available:

```asm
VWMULUVV b, a, product        // a*b (E32)
VNSRLWI  $0, product, tmp     // low 16 bits
VMULVX   QNEGINV, tmp, tmp
VWMACCUVX Q, tmp, product     // accumulate m*q (no overflow since m < 2^16)
VNSRLWI  $16, product, dst    // high 16 bits
```

Lesson: **SEW choice is the single biggest lever**. ML-KEM q=3329 fits E16 (2× lane density, widening ops available); ML-DSA q=8,380,417 forces E32.

### 2.3 Segment load/store as interleave replacement

RVV lacks ARM `UZP`/LASX shuffle instructions. `VLSEG2E16V`/`VLSEG4E32V`/`VLSEG8E32V` de-interleave; `VSSEG2/3/4/5E8V` re-interleave. Uses:

- NTT bottom levels (len 4/2/1) in ML-DSA: one register holds the same butterfly position of 8/4/2 groups, one vector-zeta butterfly covers all of them.
- Bit packing/unpacking (4-bit, 6-bit, 20-bit packers store 3/5 byte vectors per iteration).

### 2.4 Mask registers for boolean output

```asm
// ML-KEM Compress1: 833 <= x < 2497  <=>  uint16(x-833) < 1664
VSUBVX    X7, V8, V8
VMSLTUVX  X8, V8, V0     // V0.mask[i] = V8[i] < 1664
VSMV      V0, (X5)       // store mask bits packed into bytes
```

`VMSLTU/VMSNE` write into mask register `V0`; `VSMV` serializes it; `VMERGE*` merges lanes under a mask (used by ML-DSA MakeHint to build 0/1 hint vectors). Comparisons that need per-lane arithmetic still use the sign-mask idiom from §2.1.

### 2.5 Narrowing / widening pipelines for packing

- Two-step narrowing via `VNSRLWX` (E32→E16→E8) turns packed 32-bit values into bytes with zero shuffles.
- Widening + narrowing implements `decompress(y,d) = (y*q + 2^(d-1)) >> d` exactly: `VWMULUVX q, v, wide; VADDVX bias; VNSRLWI $d` (ML-KEM ByteDecode5) — no 64-bit SEW needed.
- `VZEXTVF4` zero-extends byte vectors for the 20-bit unpack path.

### 2.6 Per-lane accumulators + single horizontal reduction

ML-DSA infinity norm: keep per-lane maxima across chunks with `VMAXUVV`, then one `VREDMAXUVS` at the end (result extracted with `VMVXS`). Do **not** call horizontal reduction per iteration.

### 2.7 VLEN-agnostic strip mining

RVV `VLEN` is implementation-defined. All generic loops compute `VL` via `VSETVLI` and advance pointers by `VL*sizeof(elem)`. Constraints that make strip mining exact:

- Choose LMUL so `VL` divides the polynomial length (e.g., E32/M4 gives VL ∈ {16,…,256}, all divide 256).
- When switching SEW mid-loop, reuse the previous `VL` as AVL (`VSETVLI X13, E8, M1, ..., X0` — `X0` keeps AVL) so element counts are preserved; EMUL alignment rules must be respected for narrowing ops.
- Code that depends on a specific VL (e.g., ML-KEM ByteEncode5's GPR packing of 8/16 lanes) **probes VL once and branches to a specialized path** — still correct on any VLEN.

### 2.8 In-place/aliasing safety

Functions that may be called with `out == h` load all inputs **before** any store (documented in ML-DSA UseHint). Make this an explicit contract in comments.

---

## 3. Vector Crypto Extensions in Practice

### 3.1 SM3 — scalar + Zvksh

Two complete implementations:

**Scalar (`sm3block_riscv64.s`)**: 64 rounds fully unrolled with a two-register rotating alias set (A–H / A1–H1), message schedule W[0..67] on a 272-byte stack frame, `REV8`+`SRL $32` for big-endian 32-bit loads, all rotations via `RORW`. Portable to any RISC-V64 with Zbb.

**Zvksh (`sm3block_zvksh_riscv64.s`)**: state in an E32/M2 group (V16–V17). The two instructions do all the hard work:
- `vsm3me.vv` — message expansion (W[16..71])
- `vsm3c.vi vd, vs2, imm` — 4-round compression with round constant index `imm`

The loop slides 4-word windows through the W registers with `VSLIDEDOWNVI $2` / `VSLIDEUPVI $4`, alternating two W groups; `VREV8V` handles byte order; state feedback is a single `VXORVV`. 64 rounds ≈ 32 `vsm3c` + 8 `vsm3me` + slides.

### 3.2 SM4 — Zvksed ("SM4-NI")

`asm_zvksed_riscv64.s`:

- **Key schedule is one instruction per round**: `vsm4k.vi` computes round keys *including the CK constants in hardware*. The FK constants still come from RODATA. Decryption round keys are produced in reverse order by storing each group with reversed element order (`VSSE32V Vd, X15, (X16)` with stride `-4`).
- **`vsm4r.vs` broadcasts**: the key register's element group 0 is broadcast to every element group of the data register — so with **LMUL=2 one `vsm4r.vs` chain encrypts 2 blocks** (8 data words) with the same 8 key loads. This is the core throughput trick; the generic path also handles the odd-block tail by keeping LMUL=2 and just setting vl=4.
- Byte order: `VREV8V` after load / before store (Zvbb); the ciphertext word reversal `Y[i] = X[35-i]` is a `VRGATHERVV` with a precomputed 16-entry index table (`riscv64ZvksedRev`).

### 3.3 SM4-GCM — the dual-path GHASH (Zvkg vs Zvbc)

`gcm_zvksed_riscv64.s` selects GHASH strategy at runtime via `hasGHASH = HasZvkg`:

**Path A — Zvkg (`vghsh.vv`)**: GHASH becomes a single instruction per block:

```asm
VGHSH_VV(9, 1, 10)   // ACC = (ACC ^ data) * H
```

No 256-byte product table needed (just H in a register); partial-block tails are assembled in GPRs and fed through the same instruction.

**Path B — Zvbc only (`vclmul/vclmulh`)**: classic Karatsuba over two 64-bit halves, but organized as **2-lane E64/M1 vectors with a `[1,0]` swap mask** so both halves multiply simultaneously:

```asm
VCLMULVV  X, T1, ACC0      // low halves
VCLMULHVV X, T1, ACC1      // high halves
VCLMULVV  T0, T2, ACCML    // Karatsuba middle, both lanes
VCLMULHVV T0, T2, ACCMH
// fold with VSLIDEDOWNVI/VSLIDEUPVI $1
// then two rounds of fast reduction by the GCM polynomial 0xc2...1:
VCLMULVX  XPOLY, a, T0; VCLMULHVX XPOLY, a, ACCMH; ... // reduceRound(a)
```

- Init builds the 256-byte product table with precomputed Karatsuba middles (powers of H), using vectorized Karatsuba in the loop.
- A **special 13-byte TLS payload path** (record MTU) skips loop setup.
- The main loop processes 8 blocks (`dataOctaLoop`) between product-table loads.
- Counter encryption shares the SM4-NI structure: 2 blocks per pass, counters incremented in GPRs with `SLTU` carry onto the stack, partial blocks copied through a stack buffer. For decryption, **GHASH runs before decryption** (`// Auth MUST before decryption!!!`).

### 3.4 ZUC — the most creative reuse: AES instructions for S-boxes

**Core (`asm_riscv64.s`)** — hybrid GPR/RVV per-32-bit-word generation:

- LFSR update, bit reorganization (BRC), and nonlinear function F's linear layer run in GPRs (the LFSR taps `<< 8/15/17/20/21` and `2^31`-mod reductions are cheap scalar ops).
- The two S-box lookups are computed **in vector registers**:
  - **S0** = three 256-entry nibble-table lookups (P1/P2/P3) via `VRGATHERVV` + XOR-fold (values ≤ 8 bits, so no Zvk needed).
  - **S1** = affine transform into the AES S-box domain (matrix M1 via two nibble gathers), **then `vaesef.vv` (Zvkned AES final round, with round key 0) performs the AES S-box**, then affine transform back (matrix M2). A `VRGATHERVV` with the inverse-ShiftRows mask cancels the ShiftRows that `vaesef` performs.
- Both S-box inputs (S0 on V5, S1 on V4) are computed **in one 2×64-bit vector** by concatenating `U` and `V` into X19 and inserting with `VMVSX` — amortizing the `VSETIVLI`/config churn.
- Fallback bit-reversal and constant tables live in one 176-byte `RODATA` blob, loaded once per call.
- Keystream output loops are unrolled ×16/×8/×4/×2 with the LFSR state rotated in memory via 16-byte vector loads/stores (`RESTORE_LFSR_n`), and `REV8` produces the byte-reversed stream (`genKeyStreamRev32Asm`) that CTR/EEE modes want.

**EIA (`eia_asm_riscv64.s`)** — ZUC integrity:

- Tag accumulation uses **`VCLMULVV` (64-bit carry-less multiply, Zvbc)**: keystream words and data words are arranged into shifted 64-bit lanes via strided loads `VLSE64V` + `VSLLVX`/`VSRLVX $32` + `VORVV`, then multiplied; the low 32 bits of the XOR-folded product is the tag contribution (extracted with `VMVXS` + `SRL $32`).
- Data bit-reversal uses `VBREV8V` (Zvbb) when available, otherwise a two-level nibble table (`0x0f` mask + two `VRGATHERVV`s).
- Tag4/Tag8/Tag16 variants pipeline the KS windows by sliding them (`VSLIDEDOWNVI $1` / `VSLIDEUPVI $1`) instead of reloading.

Dispatch: core needs `HasZvkned && HasZbb`; EIA needs `HasZvbc` (+ Zvbb/Zvkb for the fast bit-reverse).

### 3.5 "AES native" summary

- **No scalar AES path exists on riscv64** (`HasAES = false`).
- Zvkned's `vaesef.vv/.vs` is the only AES primitive, used directly by ZUC's S-box trick.
- If an AES-GCM-style implementation is ever needed, mirror the SM4-GCM dual-path: `vghsh` (Zvkg) for GHASH, `vclmul/vclmulh` (Zvbc) Karatsuba otherwise.

---

## 4. Scalar Big-Integer Crypto (SM2 P-256, SM9 gfP, bigmod)

Both elliptic-curve files share the same framework (headers are byte-identical):

- **SM2 P-256** (`sm2ec/p256_asm_riscv64.s`): Montgomery multiplication with the special-form prime p = 2²⁵⁶ − 2²²⁴ + 2¹⁹² + 2⁹⁶ − 1. Since there is no `MUL`/`ADD` with flags, each 64×64 limb product (`MUL` + `MULHU`) is folded with the `ADCS`/`ADDS`/`ADC` macros; the per-limb shift trick (split each accumulator into `SLL $32`/`SRL $32` halves, subtract, re-add) implements the fast p-reduction in 4 steps. Final conditional subtraction is constant-time via `mask = -cond` built from `SLTU` + `XOR $-1` + `AND`/`OR` select.
- Constant-time primitives: `p256Select`/`p256SelectAffine` (table lookup), `p256NegCond`, `p256MovCond` all use the mask-select idiom — no branches.
- Scalar Montgomery arithmetic over the group order uses precomputed `p256ordK0` for division by 2²⁵⁶.
- **SM9 bn256 gfP** (`gfp_riscv64.s`): same macro framework but a *generic* Montgomery reduction (modulus in RODATA, no special form), plus constant-time zero detection before conditional assignment (`OR`-fold all limbs → `SLTU` → `SUB` from zero → mask).
- **bigmod** (`nat_riscv64.s`, inherited from Go stdlib): scalar `addMulVVW` with 4-word unrolling, `MULHU`+`MUL`+`SLTU` carry chains.

Takeaway: on RISC-V64 the scalar bignum path is ~2–3× more instructions per limb than AMD64 (no ADC/flags). If the algorithm can be expressed with vectors (PQC, hash-to-field, batch ops), prefer RVV; keep scalar asm for constant-time EC where lane-parallelism doesn't apply.

---

## 5. Post-Quantum: ML-KEM & ML-DSA

### ML-KEM (`mlkem/field_riscv64.{go,s}` — `go1.26`)

- **SEW=16 everywhere** (q=3329). NTT with both Montgomery kernels (§2.2); `nttMul` processes adjacent coefficient pairs with `VLSEG2E16V` de-interleave and a γ-table.
- **Compress**: the reciprocal-high trick shared with the AMD64 backend — `t = (mulhu16(x, 20159) + 32) >> 6 & 15` where 20159 = ⌈2²⁶/q⌉ (Compress4/5/10/11).
- **ByteEncode1**: mask-register output (`VMSLTUVX` + `VSMV`) — one instruction pair per 16 coefficients.
- **ByteEncode5/Decode5**: 5-bit packing crosses byte boundaries; the vector part compresses to E16 values on the stack, GPR macros (`PACK5_8_RVV`/`UNPACK5_8_RVV`/`LOAD5_RVV`) do the bit alignment; decompression widens back with `VWMULUVX` + `VNSRLWI $5`.
- **samplePolyCBD2/3**: bit-popcount of CBD bits via shift/mask/add trees in E8, then widening subtraction `a−b mod q` with strided `VSSE16V` stores; η=3 uses `VLSE8V` strided loads for 3-byte groups.
- **Rejection sampling stays scalar** (`rejUniformAsm`) — a tight branchy 3-byte-group loop — but is batched in Go over 24-byte chunks fed by **SHAKE128x4** (`internal/keccakx4`, itself RVV-accelerated) to amortize XOF overhead.

### ML-DSA (`mldsa/field_riscv64.{go,s}` — `go1.26`)

Covered in detail in [mldsa/README.md](https://github.com/emmansun/gmsm/blob/main/mldsa/README.md): E32 hi/lo Montgomery kernel with carry fixup, segment-load NTT bottom levels, mask-register MakeHint (`VMSNEVV`+`VMERGEVIM`), branchless UseHint, `VREDMAXUVS` norm, 4/6-bit packing with two-step `VNSRLWX` narrowing + `VSSEG3E8V`, hybrid GPR 18-bit path vs fully-vectorized 20-bit path.

---

## 6. Keccak-f[1600] x4 (`internal/keccakx4/keccak_riscv64.s` — `go1.27`)

- 4-way parallelism achieved by **one V register per "column", holding 4×64-bit lanes** (E64, VL=4); the 25-lane states live in memory with a 800-byte scratch on the stack.
- **`VROLVX` (variable per-register rotate by GPR scalar) is the killer feature**: RVV is the only mainstream SIMD ISA here with a true 64-bit rotate instruction. ρ-step rotations are `MOV $ROT, X14; VROLVX X14, ...` — no shift/shift/or triples.
- θ: C/D registers computed via 16-byte lane loads (`LOAD_LANE` with 32-byte stride) and XOR folds; ρ+π fused into the B-register loads (destination register selection implements π, "no vector gather is required").
- χ uses `VANDN.VV`, with the documented semantics trap: **`vd = vs2 & ~vs1`** — operand order is reversed from the mathematical form `A ^ (~B & C)`.

---

## 7. XTS Tweak Generation (`internal/cipher/xts/xts_riscv64.s`)

GF(2¹²⁸) doubling with plain RVV (no Zvbc needed):

```asm
VSETIVLI $4, E32, M1
VSLLVI $1, V1, V2          // shift left whole block
VSRLVI $31, V1, V3         // per-word carry bits
VSLIDE1UPVX ZERO, V3, V4   // carry into next word
VORVV  V2, V4, V2
VSRAVI $31, V1, V3; VSLIDEDOWNVI $3, V3, V5   // MSB of the 128-bit block
VANDVX X11($0x87), V5, V5; VXORVV V2, V5, V2    // reduction
```

The GB variant (SM4-XTS, polynomial 0xE1) re-runs the same skeleton in E8 with per-byte shifts. `doubleTweaksAsm` stores-then-shifts in one loop so N tweaks are produced without re-reading the source tweak.

---

## 8. Lessons Learned Checklist

1. **Detect bundles, not single extensions** (`Zvksed && (Zvbb || Zvkb)`), and provide env kill switches.
2. **Expect WORD encodings for every Zvk instruction**; centralize them in macros with the bitfield derivation comment and mnemonic comment.
3. **Never use X4 (TP) or X31**; never touch the first 8 frame bytes.
4. Emulate carries with `SLTU` macros; skip the check on the last limb.
5. Pick SEW by modulus (E16 for q<2¹⁶ unlocks widening kernels and 2× lanes).
6. Replace compares with `VSRAVI $sew-1` + `VANDVX` sign masks; use mask registers (`VMSLTU/VMSNE` + `VSMV`/`VMERGE`) for boolean outputs.
7. Use `VLSEG`/`VSSEG` instead of shuffles for interleave; `VRGATHERVV` tables for word/nibble permutations; `VSLIDE1UP`/`VSLIDEUP`/`VSLIDEDOWN` for cross-word carries and window sliding.
8. Keep horizontal reductions out of loops (per-lane maxima + one `VREDMAXU`).
9. Make strip-mined loops exact: choose LMUL so VL divides the data length; when VL must be known (GPR bit-packing), probe once and branch to sized paths.
10. Load-before-store for in-place contracts; constant-time selects via `-cond` masks.
11. Cross-algorithm reuse pays: AES final-round instruction computes ZUC S-boxes; Zvbc `VCLMUL` serves both GHASH and ZUC-EIA; `VREV8` (Zvbb) everywhere big-endian.
12. Keep a scalar path as fallback and as the constant-time EC baseline; spend vector effort where data is lane-parallel (PQC, hashes, stream modes).

---

