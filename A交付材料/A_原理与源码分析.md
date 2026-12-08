# A 分布式存储原理与 Chord 源码分析

## 分布式存储与 Chord 环

分布式存储把键值对（例如 `book:7` ）和它的值交给任意入口节点，入口判断该键应该由哪台机器保存。通过把数据分散到多个节点，分布式存储可以分摊容量和请求，同时放置副本使部分节点离线时也能保留数据。这种组织方式可用于分布式缓存、按内容标识定位文件以及 P2P 资源发现。节点之间要通过网络传输数据，因此通常要考虑通信失败、成员变化和副本更新不同步的情况。

DHT 是分布式哈希表，提供从键到负责节点的查找方式。Chord 是本实验使用的一种 DHT 定位算法。

算法首先给键和节点安排位置。SHA-1 的输出有 160 位，可以把它看成一个从 `0` 到 `2^160−1` 的整数。比如，把键 `book:7` 的字节送进 SHA-1，就得到这个键在环上的位置。节点也可以用自己的 URL 算出位置，或者直接指定一个 ID。把这些位置从小到大排好，再把最大值和 `0` 接起来，就得到一个逻辑上的环。（代码：`HashFunction` ）对于任意键哈希，从这个位置沿顺时针遇到的第一个节点就是负责节点，节点 `n` 的范围是 `(前驱, n]`。

![图 1 Chord 标识环与查询示例](figures/chord-ring.png)

图 1 给出了一个哈希值 0～63 的例子。哈希 35 落在 `(28,44]`，由节点 44 负责。哈希 2 看似小于最小节点 4，实际位于回绕区间 `(56,4]`，由节点 4 负责。如果节点 36 加入，`(28,36]` 转交给 36，哈希 35 随之改变归属，`(36,44]` 仍由 44 负责。从这个例子可以看出，一致性哈希在成员变化时主要调整邻接区间。

## Finger Table 与一次完整查询

从节点查询数据时，如果每一步只询问直接后继，查找可能绕环经过很多节点，效率较低。Finger Table 按指数间隔记录引用。节点 `n` 的第 `i` 个位置从 `(n + 2^i) mod 2^m` 开始，指向这个位置的后继。以图 1 的节点 4 为例，步长 1、2、4 对应位置 5、6、8，都指向 12。步长 16 对应位置 20，指向 28。环稳定且节点分布接近均匀时，经典 Chord 的期望路由跳数是 `O(log N)`。

![图 2 从查找负责节点到读取或写入](figures/lookup-flow.png)

与代码的关联如下：

1. 从节点 4 调用 `ChordImpl.retrieve`。它通过 `getHashKey` 计算键 ID，再调用 `findSuccessor`。这里使用图中的示例哈希 35。
2. 节点 4 的直接后继是 12，35 不在 `(4,12]`。在引用已稳定的条件下，`References.getClosestPrecedingNode` 从 Finger、后继列表和符合条件的前驱中选出目标之前最靠近目标的引用。示例中选到 28，通过远程 `findSuccessor` 继续查找。
3. 节点 28 发现 35 位于自己与后继 44 之间，直接返回 44 的引用。入口节点拿到引用后，才向 44 发送 `retrieveEntries(35)`。44 从 `Entries` 取得条目，入口再从条目中取出值，返回值集合。
4. 插入用同一套定位流程。入口构造 `Entry`，由 44 执行 `insertEntry`，写入本地后把复制任务交给线程池。删除也先定位负责节点，由其删除指定条目，再异步通知后继删除副本。原版接口支持一个键对应多个值，因此查询返回集合，删除时还需指定值。

当已有后继引用、目标又落在直接后继的负责区间时，路由会返回该引用。下一跳远程调用如果抛出通信异常，`findSuccessor` 会清理失败引用并重新定位。数据操作自身也有重新定位的循环，Chord 先找负责节点，再联系它读写数据。找到节点的地址时，并不确认它能响应，因此要区分“返回节点引用”和“从节点拿到数据”两个步骤。

## 节点变化与后台维护

- **创建和加入。** 单节点环没有后继引用，`findSuccessor` 返回本地节点。加入时，新节点通过引导节点查找自己 ID 的后继，再向后继获取相关引用和区间数据。以 36 加入为例，44 是它的初始后继，稳定后的负责区间为 `(28,36]`。
- **正常退出和通信失败。** `leave` 停止本节点的维护任务，条件满足时通知后继，再关闭连接及异步线程池。源码中没有退出前逐条交接并等待确认的流程，退出时其他节点能否读到数据与已有副本有关。突然离线时，其他节点靠通信异常和周期任务更新引用。
- **稳定与修复引用。** `StabilizeTask` 通知后继，接收后继的前驱和后继列表，必要时取得数据。 `FixFingerTask` 选取一个指数偏移并重新查找对应后继。 `CheckPredecessorTask` 调用前驱的 `ping` 并处理通信失败。后继列表提供近邻引用，也供副本写入使用。

## 源码对照

路径以 `OpenChord参考代码/src/de/uniba/wiai/lspi/chord/service/impl/` 为根。

| 功能 | 文件与方法 | 我们核对的行为 |
| --- | --- | --- |
| 标识生成 | `HashFunction.java` 的 `getHashKey` | 用 SHA-1 将键映射到环上 |
| 路由入口 | `ChordImpl.java:861` 的 `findSuccessor` | 无后继时返回本地，命中后继区间时返回后继，其余情况继续查找 |
| 下一跳 | `References.java`、`FingerTable.java` 的 `getClosestPrecedingNode` | 从本地引用中选取目标之前的节点 |
| 加入与退出 | `ChordImpl.java` 的 `join`、`leave` 和 `NodeImpl.java` 的 `notifyAndCopyEntries`、`leavesNetwork` | 获取引用及数据，退出时通知后继 |
| 本地读写和复制 | `NodeImpl.java` 的 `insertEntry`、`retrieveEntries`、`removeEntry`、`insertReplicas` | 执行实际数据操作及副本更新 |
| 周期维护 | `StabilizeTask.java`、`FixFingerTask.java`、`CheckPredecessorTask.java` 的 `run` | 更新邻居、刷新路由表、检查前驱 |

下面是 `NodeImpl.insertEntry` 复制部分的节选。循环里每个任务只联系一个后继。

```java
this.entries.add(toInsert); // 先保存到负责节点
for (final Node successor : this.references.getSuccessors()) {
    this.asyncExecutor.execute(new Runnable() {
        public void run() {
            try {
                successor.insertReplicas(mustBeFinal);
            } catch (CommunicationException e) {
                // 原版这里忽略本次通信异常
            }
        }
    });
}
```

> 图 1 和图 2 是我们用来走读源码的示例。图中的数字、跳转和区间用于解释算法，真实节点的 ID 和下一跳取决于当时的引用表。

