# 实验三成员 C 供稿

## 实验目的与内容

查询追踪用于确认一条键值读取请求如何从入口节点找到负责节点。前驱故障检测用于比较一次探测失败即移除引用与连续三次失败才移除引用的效果。实测中，原版在两组短暂失联里各误删一次前驱，C 版均保留引用。在 1 秒检查间隔的持续故障复测中，C 版移除时间的中位数为 3.041 秒，原版为 1.017 秒。

## 查询追踪

控制台的 `retrieve` 调用 `ChordImpl.retrieve(Key)`。入口用已有的 SHA-1 方法计算键哈希，开启 `openchord.lookup.trace` 后生成本次查询的 UUID。 `findSuccessor` 在每一跳沿用该 UUID，并记录访问节点、分支理由和负责节点。读请求成功后记录返回的值数。输出写到标准错误流，交互控制台可以直接看到。

| 源码与方法 | 负责的输出 |
| --- | --- |
| [ChordImpl.java](src/de/uniba/wiai/lspi/chord/service/impl/ChordImpl.java) 的 `retrieve` | 目标键、完整哈希、入口、读取目标和返回值数。 `attempt` 从 1 开始，区分调用方重试 |
| 同文件的 `findSuccessor` | 当前节点与目标哈希、无后继或命中后继区间的定位、转发通信失败后的重新路由 |
| [References.java](src/de/uniba/wiai/lspi/chord/service/impl/References.java) 的 `getClosestPrecedingNode` | 指表、后继列表和合格前驱各自提供的候选节点，选中的下一跳及其来源 |
| [LookupTrace.java](src/de/uniba/wiai/lspi/chord/com/LookupTrace.java)、`NodeImpl.findSuccessor` 与传输层 | 管理查询 UUID、尝试编号和 RPC 跳数。 `oclocal` 直接传递上下文，`ocsocket` 通过同一 `FIND_SUCCESSOR` 请求的可选参数携带上下文 |

**以 `book:7` 为例。** 四个测试节点 `trace-a`、`trace-b`、`trace-c`、`trace-d` 的 ID 首字节分别是 `20`、`60`、`A0`、`E0`，其余字节为 0。从 `trace-a` 插入 `distributed` 后，再从该节点发起查询。

1. `begin` 记录键和 160 位哈希 `A5FD504C20F750E216241DE8A9CB2F66DE8056CE`。后续记录通过同一个 `query` 值关联。
2. `hop=0` 访问 `trace-a`。目标哈希落在其直接后继区间 `(20…, 60…]` 之外。指表和后继列表均给出 `trace-c`，合格的前驱候选为空。同一 ID 的引用按原有顺序合并，因此选中项的来源显示为 `successor_list`，理由是 `CLOSEST_PRECEDING`。
3. `hop=1` 访问 `trace-c`。目标满足 `A0… < A5FD… ≤ E0…`，所以 `resolve` 返回其直接后继 `trace-d` 为负责节点。
4. 入口收到负责节点引用后对 `trace-d` 发出数据读取，`read` 和 `complete` 记录负责节点与 `values=1`。控制台和实验断言均得到 `distributed`。这里的 `hop` 统计后继定位的转发深度，读取调用由入口另行发起。

原版和 C 版查询日志由同一输入生成。C 版还覆盖了单节点空查询、跨过 ID 环起点的查询、删除后的空查询，以及中间节点崩溃时的 `route_retry`。在四 JVM 的 `ocsocket` 实验里，入口和中间节点的两份日志出现同一个 UUID，入口最终读到 `distributed`。 [原版查询日志](results/original-route-oclocal-1.log) · [C 版查询日志](results/c-route-oclocal-1.log) · [TCP 查询入口](results/c-route-ocsocket/peer-a.log) · [TCP 中间节点](results/c-route-ocsocket/peer-c.log)

![原版和 C 版查询日志的回放截图](screenshots/lookup.png)

## 前驱故障检测方法

原版 `CheckPredecessorTask.run()` 读取当前前驱并调用一次 `ping()`。捕获 `CommunicationException` 时立即调用 `References.removeReference`。此方法会从指表、后继列表和前驱位置清理相应引用。一次通信失败也可能是短时不可达，立即移除会让在线的前驱暂时从路由状态中消失。

改进版在每次固定延迟的检查中仍只执行一次 `ping()`。每个任务实例记录同一前驱任期内的连续失败数。第 1、2 次通信失败保留引用，第 3 次调用原有清理方法。成功后把失败数清零。图中 `action=reset streak=2` 表示清零前累计了两次失败。

对前驱的新增、替换或清理会更新 `References` 中的版本号。探测开始前在引用表锁内读取前驱及版本号，执行 `ping` 时释放锁。再次加锁时只处理仍属于当前版本的结果。即使同一个引用在探测期间被移除又加入，旧探测结果也会被丢弃，下一次探测从新的一轮计数开始。对应改动见 [CheckPredecessorTask.run](src/de/uniba/wiai/lspi/chord/service/impl/CheckPredecessorTask.java)、[References.setPredecessor / removeReference](src/de/uniba/wiai/lspi/chord/service/impl/References.java) 及 [补丁](changes.patch)。

单节点控制台验收发现，原版插入在前驱为空时会尝试转发到空引用。C 版在 `NodeImpl.insertEntry` 中读取一次前驱，只有前驱存在且键落在本节点区间之外时才转发。前驱为空时写入本地。使用 IDE 编译出的控制台在单节点上验证了插入、读取和删除。 [NodeImpl.java](src/de/uniba/wiai/lspi/chord/service/impl/NodeImpl.java) · [单节点控制台记录](results/ide-console.log)

## 测试步骤与输入

Windows 上使用 Oracle JDK 17.0.20.1 编译和运行，编译目标为 Java 8。原版从课程源码的仓库镜像和 B 保留的原版 `ChordImpl.java` 重建。C 版完整源码包含统一补丁的改动，可独立编译或直接导入 VS Code。复现命令、JVM 开关和控制台命令见 [README](README.md)。

1. **查询。** 按 `20 → 60 → A0 → E0` 的顺序加入四节点，驱动原有稳定维护任务并核对每个直接后继。插入并读取 `book:7 → distributed`，用哈希首字节为 `FC` 的键 `route` 验证跨环边界的定位与删除。崩溃中间节点 `trace-c` 后再次读取 `book:7`。
2. **正常与短暂失联。** 保持目标端点在线，先做三次健康探测。测试驱动在隔离的引用表中切换指向真实端点的 `ThreadProxy.isValid`，逐次调用前驱检查方法，输入为 `FAIL, FAIL, OK, FAIL, FAIL, OK`。原版移除引用后，对应的后续失败轮会因没有前驱而跳过。每组恢复轮在需要时重新挂回在线目标，以便观察第二组输入。
3. **持续故障与重入。** 创建双节点，等一次健康的调度探测完成后，调用原项目的 `ThreadEndpoint.crash()`。仅在该用例中让前驱检查每 1 秒调度一次，并延后稳定维护和指表刷新，用 10 毫秒轮询记录观察节点第一次看到前驱为空的时间。随后让该节点以相同 URL 和 ID 重新加入，等健康探测到达，写入并读取 `book:7 → after-rejoin`。原版和 C 版各运行三轮。
4. **并发变更。** 累计两次失败后，用测试驱动让一次新探测停在端点回调中。此时从引用表移除并挂回同一个前驱，释放探测。检查旧结果出现 `discard_stale_probe`，并核对新版本的第一次失败从 1 开始。

![短暂失联前后的日志回放截图](screenshots/transient.png)

![节点崩溃和重新加入的日志回放截图](screenshots/crash-rejoin.png)

## 实测结果

| 场景及口径 | 原版 | C 版 |
| --- | --- | --- |
| 正常，3 次成功探测 | 0 次移除，前驱始终存在 | 0 次移除，前驱始终存在 |
| 两组短暂失联，每组连续 2 次失败输入后恢复 | 误删 2 次，人工恢复引用 2 次 | 误删 0 次，两次成功均将连续失败计数从 2 清零 |
| 持续故障，清除引用耗时 3 轮（毫秒） | 1015、1021、1017，中位数 **1017** | 3041、3055、3032，中位数 **3041** |
| 相同 URL、ID 重新加入后写读 | 3/3 轮通过 | 3/3 轮通过 |
| 查询 `book:7`，四节点，入口 `trace-a` | 返回 `distributed` | 返回相同值，记录 `trace-a → trace-c` 的转发和 `trace-d` 的负责节点定位 |

[汇总数据 CSV](results/metrics.csv) · [原版短暂失联日志](results/original-transient-1.log) · [C 版短暂失联与并发变更日志](results/c-transient-1.log) · [原版崩溃与重入日志](results/original-crash-1.log) · [C 版崩溃与重入日志](results/c-crash-1.log)

B+C 版通过查询、短暂失联、持续故障和重入验证。`successors-3` 档实测后继列表容量为 3。B 的五节点基础回归在默认档和 `predecessor-fast` 档各通过 32 项断言，覆盖跨节点读取、多值键、删除、正常退出、重入和崩溃后读取。首次集成使用默认档，在 29.996 秒时观察到前驱清除，接近 B 驱动的 30 秒观测窗口。自动复现选择检查间隔为 3 秒的 `predecessor-fast` 档，复测在 6.200 秒时观察到前驱清除。集成观测包含其他维护任务，表中的三轮双节点对照单独测量前驱检查。 [B+C 路由及参数](results/bc-route-oclocal-1.log) · [B+C 默认参数回归](results/bc-b-basic-default.log) · [B+C 加速档回归](results/bc-b-basic.log)

## 效果、代价与局限

- **少误删，持续故障确认更慢。** 两组短暂失联均被容忍。持续故障确认的实测中位数增加 2.024 秒。默认固定延迟为 12 秒时，从第一次失败到阈值判定需再经历两个固定延迟和后续探测耗时，两个调度间隔合计 24 秒。稳定维护和查询转发有各自的引用清理路径，整体路由恢复时间还取决于这些路径。
- **探测频率与额外开销。** 每次检查发送一次原有的 `ping`。每个任务额外保存前驱版本与计数，每张引用表保存一个前驱版本号。启用查询追踪会额外格式化日志及传递关联字段，因此实验用它解释路径，性能指标仅记录故障检测时间。
- **结论适用范围。** 短暂失联由本地代理定点注入。崩溃由原项目的逻辑节点崩溃接口触发。重入实验验证了恢复后的新写读。TCP 实验验证了本机四 JVM 间的追踪上下文，采样耗时来自本机 `oclocal` 双节点。课程原版 `ocrmi` 在本次 JDK 环境启动时缺少静态 stub，本次跨 JVM 验证使用了 `ocsocket`。 [原版 RMI 启动日志](results/original-ocrmi-startup.log)

## 报告和答辩素材索引

| 展示内容 | 供稿或证据 |
| --- | --- |
| 一次读取如何定位到 D | 查询追踪一节与 [逐跳截图](screenshots/lookup.png)。按 `begin → visit → forward → resolve → read → complete` 展示 |
| 为什么短时丢包会误判，成功后如何复位 | 前驱故障检测方法一节与 [两组短暂失联截图](screenshots/transient.png) |
| 持续故障的耗时，重入后如何验证 | [崩溃与重入截图](screenshots/crash-rejoin.png) 与 [三轮数据](results/metrics.csv) |
| 方法改动与实验体会 | 按 [补丁](changes.patch) 展示探测、版本校验和阈值分支。结合实测说明提高容忍度会推迟确认，需要同时检查误删次数和确认时延 |

截图由本次原始日志离屏回放生成，截图行号保留原始日志位置。
