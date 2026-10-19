# ZUC 可寻址流（Seekable Stream）

gmsm 的 ZUC 加密接口返回的不是标准的 `cipher.Stream`，而是扩展的 **`cipher.SeekableStream`**：在顺序 `XORKeyStream` 之外增加了 `XORKeyStreamAt(dst, src, offset)`，可以从密钥流的**任意字节偏移**开始加解密。本文基于 [zuc/eea.go](https://github.com/emmansun/gmsm/blob/main/zuc/eea.go) 与 [internal/zuc/eea.go](https://github.com/emmansun/gmsm/blob/main/internal/zuc/eea.go)，介绍它的用法、实现原理与取舍。

> **与官方使用文档的分工**：API 速查、密钥/IV 规格、EIA 完整性算法以及鉴别式加密（ZUC-GXM/ZUC-MUR，GM/T 0001.4-2024）的用法，请直接阅读 [docs/zuc.md](https://github.com/emmansun/gmsm/blob/main/docs/zuc.md)。本文不重复这些内容，聚焦三件事：**seekable 流背后的实现原理**、**什么场景该选它（以及怎么选参数）**、**选型时的安全与工程代价**。

```go
// github.com/emmansun/gmsm/cipher/stream.go
type SeekableStream interface {
	cipher.Stream
	// XORKeyStream XORs the given src with the key stream and writes the result to dst.
	XORKeyStream(dst, src []byte)
	// XORKeyStreamAt XORs the given src with the key stream at the given offset.
	XORKeyStreamAt(dst, src []byte, offset uint64)
}
```

## 为什么需要可寻址

流式密码的密钥流由初始状态唯一决定，但状态只能顺序演进。以下场景都要求"跳到密钥流第 N 字节"：

* **随机访问加密文件**：HTTP Range 请求、加密视频的任意拖动播放；
* **并行加密大文件**：把文件切成 N 段，多个 worker 同时处理不同段；
* **断点续传**：任务中断后从上次位置继续，而不是从头重放。

朴素做法要么重新初始化（只能回到偏移 0），要么从 0 开始逐字节 XOR 丢弃——代价 O(offset)。ZUC 每次初始化要跑 32 轮装载循环，大文件、多分段下开销显著。`XORKeyStreamAt` 把"跳转"变成 O(1) 到 O(bucketSize) 的操作。

## 核心数据结构

```go
type eea struct {
	zucState32            // 当前状态：16 个 LFSR 字 + R1/R2 + 位重组缓存 x0..x3
	x        [RoundBytes]byte // 上一次生成的 128 字节块中尚未用完的尾部
	xLen     int              // 尾部剩余字节数
	used     uint64           // 已消费的密钥流字节数（当前偏移）
	states   []zucState32     // 状态桶：各 bucket 起点处的状态快照
	stateIndex int
	bucketSize int              // 桶大小（字节），0 表示不开桶
}
```

两个关键常量：

* `RoundBytes = 128`（32 字 × 4 字节）：密钥流的最小生成单元，`genKeyStreamRev32` 一次生成 128 字节并把状态推进对应步数；
* `zucState32` 共 22 个 32 位字 = **88 字节**：16 个 LFSR 字 + 非线性部件 F 的 `R1/R2` + 位重组的 `x0..x3`。它完整决定了密钥流的后续走向，因此可以作为快照保存。

### 桶（bucket）机制

创建时指定 `bucketSize > 0`（向上取整到 128 的倍数）即开启状态桶：顺序生成密钥流的过程中，每当跨过一个桶边界，就把当前状态快照追加到 `states`。效果是把密钥流切成若干桶，**每个桶起点的完整密码状态都被记住**——回跳到桶起点是 O(1) 的，前向跳过已记录的桶也是 O(1) 的。

正确性依赖一个不变式：`used + xLen` 恒为 128 的倍数（尾部缓存保存的正是 128 字节块的剩余部分）。由于桶边界是 128 的倍数、块边界也是 128 的倍数，**状态快照恰好落在桶起点上**，`reset`/`fastForward` 恢复的状态与密钥流位置严格一致。`bucketSize` 强制对齐 128 正是为了保证这一点。

## seek 算法

`XORKeyStreamAt(dst, src, offset)` 就是 `seek(offset)` + `XORKeyStream(dst, src)`。`seek` 按序处理五种情形：

1. **前向快进（桶已存在）**：`fastForward` 计算 `n = offset / bucketSize`，若 `n` 大于当前桶序号且该桶已有快照，直接装载 `states[n]`，`used` 置为 `n * bucketSize`；
2. **回跳**：若 `offset < used`，`reset` 回退到 `floor(offset / bucketSize)` 号桶（未开桶时回退到初始状态 `states[0]`）；
3. **恰好相等**：无需动作；
4. **偏移落在尾部缓存内**：`gap <= xLen` 时直接消费缓存字节；
5. **需要快进**：先消费完缓存，再按 128 字节块"生成即丢弃"（过程中照常记桶），最后不足一块的部分同样生成后丢弃、余量进缓存。

因此任意 `seek` 的代价是：至多一次桶装载（O(1)）+ 至多一个桶长度的顺序生成——而不是 O(offset)。

## API 全景

| 构造函数 | 状态桶 | 说明 |
| --- | --- | --- |
| `NewCipher(key, iv)` | ✘ | 顺序用法；`seek` 回退需从头重放，前向需顺序生成 |
| `NewCipherWithBucketSize(key, iv, bucketSize)` | ✔ | 随机访问用法 |
| `NewCipherWithBucketSizeAndCapacity(key, iv, bucketSize, expectedBytes)` | ✔ | 按预期总长度预分配桶容量，避免 `states` 反复扩容 |
| `NewEEACipher(key, count, bearer, direction)` | ✘ | EEA（GB/T 33133.2-2021）IV 构造，ZUC-128 |
| `NewEEACipherWithBucketSize(...)` / `...AndCapacity(...)` | ✔ | EEA + 状态桶 |
| `NewEmptyEEACipher()` + `UnmarshalEEACipher(data)` | — | 空实例 + 从序列化数据恢复（配合 `MarshalBinary`） |

密钥/IV 规格：ZUC-128 为 16 字节密钥 + 16 字节 IV；ZUC-256 为 32 字节密钥 + 23 字节 IV。EEA 系列按规范仅用于 ZUC-128。

EEA 的 IV 由 `count`（32 比特计数器）、`bearer`（5 比特承载标识）、`direction`（1 比特方向位）构造（GB/T 33133.2-2021 附录 A.2）：

```go
func construcIV4EEA(count, bearer, direction uint32) []byte {
	iv := make([]byte, 16)
	byteorder.BEPutUint32(iv, count)
	copy(iv[8:12], iv[:4])
	iv[4] = byte(((bearer << 1) | (direction & 1)) << 2)
	iv[12] = iv[4]
	return iv
}
```

## 使用示例

### 顺序加密（与标准 cipher.Stream 无异）

```go
stream, err := zuc.NewCipher(key, iv)
if err != nil {
	panic(err)
}
stream.XORKeyStream(ciphertext, plaintext)
```

### 随机访问（如 HTTP Range 解密）

```go
stream, err := zuc.NewCipherWithBucketSize(key, iv, 64*1024)
if err != nil {
	panic(err)
}
// 解密文件 [1MB, 1MB+64KB) 这一段
buf := make([]byte, 64*1024)
stream.XORKeyStreamAt(buf, ciphertext[1<<20:1<<20+64*1024], 1<<20)
```

### 状态持久化

```go
// 暂停：序列化当前状态（含全部桶）
data, err := stream.(encoding.BinaryMarshaler).MarshalBinary()
save(data)

// 恢复：先建空实例再反序列化，之后 seek/XORKeyStreamAt 照常可用
stream := zuc.NewEmptyEEACipher()
err := stream.(encoding.BinaryUnmarshaler).UnmarshalBinary(data)
```

序列化格式为 `magic("zuceea") ‖ 当前状态 ‖ xLen ‖ used ‖ stateIndex ‖ bucketSize ‖ [尾部缓存] ‖ 全部桶状态`。

## 适用场景与选型

判断流程一句话版：**同一条密钥流上是否会出现“回退”或“跳跃”？** 不出现 → `NewCipher` 顺序用即可；出现但频率低 → SeekableStream 开桶；无状态随机访问、重度并发 → ChunkedCipher。

### 场景速查

| 场景 | 推荐方案 | 关键参数 |
| --- | --- | --- |
| 一次性顺序加密（消息、帧） | `NewCipher` / `NewEEACipher` | 不需要桶 |
| 大文件加密存储 + HTTP Range 读 | SeekableStream 分桶 | `bucketSize` ≈ 典型 Range 尺寸 |
| 视频点播、播放器拖动（前/后向 seek 频繁） | SeekableStream 分桶 | `bucketSize` ≈ 分段/关键帧间隔 |
| 数据库页、归档索引的页级随机读写 | SeekableStream 分桶 | `bucketSize` = 页大小 |
| 大文件加密写路径并行 | ChunkedCipher | `chunkSize` 对齐业务单元 |
| 少量分段并行读、偏移不大 | 每 worker 独立 SeekableStream 实例 | 区间互斥，见下 |
| 长任务断点续传、进程迁移 | SeekableStream + MarshalBinary | — |
| 海量并发小文件、无状态微服务 | ChunkedCipher | `chunkSize` 对齐业务单元 |
| 5G/LTE 协议栈 EEA | `NewEEACipher` 系列 | count/bearer/direction 按规范 |

### 场景详解

**1. 加密对象存储 / 网盘：一次顺序写，多次随机读**

写入侧用 `XORKeyStream` 顺序加密（无 seek、无桶开销）；读取侧对同一 `(key, iv)` 新建实例，用 `XORKeyStreamAt` 服务 Range 请求。两个工程要点：

* **预热**：新实例的桶是空的，首次命中远距离偏移要从偏移 0 生成丢弃——服务启动时可主动 `XORKeyStreamAt(dst[:0], src[:0], fileSize)` 空转一遍完成全量预热，此后任意 Range 都是“跳桶 + 至多一个 bucketSize”的代价；
* **越用越快**：每次 seek 沿途自动记桶，热区附近的后续请求几乎零成本；可预估访问总量时用 `NewCipherWithBucketSizeAndCapacity` 预分配。

**2. 视频点播 / 播放器拖动**

播放是“顺序为主 + 随机跳转”的混合负载：向前快进、向后回退都频繁。开桶后两个方向的 seek 都是 O(1)（前向跳桶、后向 reset 到桶），这是少数“**单实例内反复往返**”的场景。`bucketSize` 取关键帧/分段间隔（如 HLS 分片或 4–64KB），拖动响应时间与桶密度直接挂钩。

**3. 数据库页 / 记录级随机访问**

把 `bucketSize` 设为页大小（如 InnoDB 的 16KB）并保持偏移按页对齐，则每次页读取都恰好落在桶起点上，seek 退化为一次 O(1) 状态装载——这是本设计最理想的访问模式。内存按“已触碰页数 × 88 字节”增长。

**4. 多 worker 分段并行**

单实例非并发安全；同一 `(key, iv)` 建多个实例、各负责**互不重叠**的偏移区间在密码学上是安全的（密钥流确定性，不同实例在同一偏移产生相同密钥流；区间互斥则无复用）。但要清醒：worker i 首次 seek 到其起点需要从 0 生成丢弃 i·seg 字节，前置成本随分段序号线性增长。因此：

* 加密**写路径**并行 → 选 ChunkedCipher，各 chunk 独立、零前置成本；
* 或流水线化：单实例顺序推进并记桶（`bucketSize` = 分段大小），完成的分段交给下游 worker；
* 少量分段、偏移不大的并行**读** → 每 worker 独立实例 + `XORKeyStreamAt` 可接受。

> **误用警告**：多个实例或多次会话若处理**重叠**区间，等于同一段密钥流用两次（two-time pad），`c1 ⊕ c2 = m1 ⊕ m2` 直接暴露明文关系。区间划分必须先于并行确定且互斥。

**5. 断点续传 / 任务迁移**

长任务（如 TB 级迁移加密）中断后重启，重新初始化并重放全部进度不可接受：`MarshalBinary` 把当前状态连同已积累的桶一并落盘，重启后 `UnmarshalBinary` 恢复，seek 能力原样保留。注意 blob 敏感级别等同密钥。

**6. 5G / LTE 协议栈 EEA**

LTE 的 EEA2（3GPP TS 33.401）基于 ZUC-128，5G 的 NEA1（TS 33.501）基于 ZUC-256。`NewEEACipher(key, count, bearer, direction)` 把 32 位 COUNT、5 位 bearer、1 位方向位按 GB/T 33133.2-2021 附录 A.2 组装成 IV。协议上每条新 COUNT 就是新实例、顺序加解密；seekable 能力主要用于重传/测试需要回放同一密钥流的特定区段，以及把实例状态随上层实体一起序列化迁移。ZUC-256（key 32B/IV 23B）走 `NewCipher`/`NewCipherWithBucketSize` 即可，但 EEA IV 构造仅定义于 ZUC-128。

### bucketSize 内存速查

桶内存 ≈ `ceil(流总长 / bucketSize) × 88 字节`，以 1 GB 流为例：

| bucketSize | 桶数 | 内存 | 命中桶后的最大生成量 |
| --- | --- | --- | --- |
| 4 KB | 262,144 | ≈ 22 MB | ≤ 4 KB |
| 64 KB | 16,384 | ≈ 1.4 MB | ≤ 64 KB |
| 1 MB | 1,024 | ≈ 88 KB | ≤ 1 MB |

经验值：`bucketSize` 取“典型访问单元”（Range 尺寸、页大小、分片间隔）与 4KB–64KB 区间的交叠处；只读头部/索引类访问可以放宽到 1MB 以上。

### 反模式清单

* 同一 `(key, iv)` 在**重叠偏移区间**上使用多个实例或多次会话——密钥流复用，等同失去保密性；IV 必须每条流唯一；
* 把 seekable 当认证机制——XOR 加密不提供完整性，须配合 EIA/HMAC 或上层的 ZUC-GXM/MUR（见官方使用文档）；
* 共享一个实例并发调用 `XORKeyStream`/`XORKeyStreamAt`；
* `bucketSize` 远小于访问粒度（如 1KB 粒度访问 100GB 文件）——桶数组本身成为内存瓶颈；
* 顺序一次性场景开大桶——除了浪费内存没有任何收益。

## 性能

* 密钥流生成内核在 amd64/arm64/ppc64x/riscv64 上有 SIMD 汇编实现（参考 Intel Multi-Buffer Crypto for IPsec，S-box 借助 AES 指令仿射等价完成，思路同 [SM4-with-AESENCLAST](SM4-with-AESENCLAST)）；i5-9500 上 EEA 吞吐约 **363 MB/s**，纯 Go 约 38–43 MB/s（见 [zuc/README.md](https://github.com/emmansun/gmsm/blob/main/zuc/README.md)）；
* seek 本身：桶内跳转 O(1)；顺序生成部分每 128 字节一次内核调用；
* 桶内存开销：**每桶 88 字节**，即每字节省 1 字节偏移需要 `88 / bucketSize` 字节内存——`bucketSize` 越小随机访问粒度越细，内存越多。

## 优缺点

**优点**

* 单一密钥流、EEA 规范兼容：与顺序 `XORKeyStream` 严格等价（测试覆盖任意偏移/长度组合）；
* 桶机制让回跳与前向跳过均为 O(1)，随机访问成本从 O(offset) 降为 O(bucketSize)；
* 不 seek 时零额外开销（只多一次桶边界判断）；
* 状态可序列化，支持任务暂停/恢复与跨进程迁移；
* 可用 `expectedBytes` 预分配，避免运行期切片抖动。

**缺点 / 代价**

* 内存换时间：桶越多内存越大；
* 跳到**尚未记录**的区域仍需顺序生成（ZUC 本质是状态机，无法真正随机跳）；不开桶时回跳退化为 O(offset) 重放；
* 序列化 blob 包含内部密码状态，**敏感级别等同密钥**，须保密存储；
* 实例非并发安全，`XORKeyStream`/`XORKeyStreamAt`/`seek` 混用需外部同步或严格串行。

## 与 ChunkedCipher 的对比

zuc 包还提供无状态的 [ChunkedCipher](https://github.com/emmansun/gmsm/blob/main/zuc/chunked.go)：数据按 `chunkSize` 分块，每块用 `SM3(masterKey ‖ chunkIndex)` 派生的独立子密钥加密；接口除 `XORKeyStreamAt` 外还有按块操作的 `XORChunk(dst, src, chunkIndex)` 与 `ChunkSize()`。官方使用文档给出的连续吞吐对比：SeekableStream 约 460 MB/s，ChunkedCipher 约 410 MB/s——差额即每次调用的 SM3 派生开销。

| | SeekableStream（本文） | ChunkedCipher |
| --- | --- | --- |
| 密钥流结构 | 单一连续密钥流（EEA 兼容） | 每 chunk 独立密钥（非规范密钥流） |
| 状态 | 有状态（+可序列化） | 无状态 |
| 随机访问 | O(1) 桶跳 / O(bucketSize)；未覆盖区域需生成丢弃 | O(1)，任意 chunk 独立解密，零前置 |
| 并发 | 单实例非并发安全；同 (key,iv) 多实例需区间互斥 | 天然并发安全 |
| 内存 | 桶数组（88 字节/桶） | 仅主密钥 + IV |
| 连续吞吐 | 更高（官方文档约 460 MB/s） | 略低（约 410 MB/s，SM3 派生开销） |
| 适用 | 单一密钥流约束（如 5G EEA）；顺序为主、偶发 seek；单实例内反复往返 | HTTP Range、视频点播等重度随机访问；无状态服务；写路径并行 |

## 验证

`zuc/eea_test.go` 系统地验证了正确性：

* 任意 `XORKeyStreamAt(dst, src, offset)` 的结果与"顺序 XOR 到 offset 再加密"逐字节一致（含回跳、跨界、尾部缓存命中等各种情形）；
* 开桶与不开桶、不同 `bucketSize` 下的等价性；
* `MarshalBinary`/`UnmarshalBinary` 往返后行为一致，并有针对非法 magic、超短数据、非法 `xLen`/桶状态等畸形输入的专门测试；
* `internal/zuc` 的差分测试框架保证 SIMD 内核与纯 Go 内核输出一致。

## 参考

* GB/T 33133.1-2016《信息安全技术 祖冲之序列密码算法 第1部分：算法描述》
* GB/T 33133.2-2021《第2部分：保密性算法》（EEA，附录 A.2 IV 构造）
* [docs/zuc.md](https://github.com/emmansun/gmsm/blob/main/docs/zuc.md) — 官方使用文档（API 速查、EIA、ZUC-GXM/MUR）
* [cipher.SeekableStream](https://github.com/emmansun/gmsm/blob/main/cipher/stream.go)
* [Efficient-Software-Implementations-of-ZUC](Efficient-Software-Implementations-of-ZUC) — 内核性能优化综述
