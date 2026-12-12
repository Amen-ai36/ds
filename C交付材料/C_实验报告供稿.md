# 实验三成员 C 供稿

## 实验目的与内容

查询追踪用于确认一条键值读取请求如何从入口节点找到负责节点。前驱故障检测用于比较一次探测失败即移除引用与连续三次失败才移除引用的效果。实测中，原版在两组短暂失联里各误删一次前驱，C 版均保留引用。在 1 秒检查间隔的持续故障复测中，C 版移除时间的中位数为 3.052 秒，原版为 1.028 秒。

## 实验总体思路

先用固定节点 ID 的小环验证查询路径，再用真实控制台检查用户能看到的输出。故障实验分为三步。第一步让在线节点的代理暂时失效，统计误删次数。第二步关闭节点端点，隔离其他维护任务，测量前驱检查清除引用需要的时间。第三步将改进代码与 B 的参数修改合并，恢复完整维护流程，验证五节点下的跨节点读写与故障恢复。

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

对照 [C 版日志第 32–39 行](results/c-route-oclocal-1.log#L32-L39) 可看到完整的成功路径。第 57–70 行记录中间节点崩溃后的第二次查询。A 尝试转发给 C，失败后清理本地引用并改选 B。B 的表中仍有 C 的旧引用，因此再次出现 `route_retry`。B 在本地重新选路后定位到 D，A 读回一个值。两条重试记录属于同一个查询，各节点独立更新自己的路由表。

原版和 C 版查询日志由同一输入生成。C 版还覆盖了单节点空查询、跨过 ID 环起点的查询、删除后的空查询，以及中间节点崩溃时的 `route_retry`。在四 JVM 的 `ocsocket` 实验里，入口和中间节点的两份日志出现同一个 UUID，入口最终读到 `distributed`。 [原版查询日志](results/original-route-oclocal-1.log) · [C 版查询日志](results/c-route-oclocal-1.log) · [TCP 查询入口](results/c-route-ocsocket/peer-a.log) · [TCP 中间节点](results/c-route-ocsocket/peer-c.log)

![原版和 C 版的四节点查询日志节选](screenshots/lookup.png)

**五节点交互验证。** 在控制台通过节点名自动生成 ID。从 `n0` 写入、`n1` 查询。此次指表给出 `n2`（9B…），后继列表给出 `n3`（9C…），后者在目标 A5… 之前且更接近它。于是 `n1` 转发给 `n3`，后者定位到 `n4`（D0…）。从 `n2` 删除后再从 `n3` 查询，返回值数变为 0。 [原版控制台](results/original-console.log) · [C 版控制台](results/c-console.log)

![五节点控制台首次跨节点读取的输出节选](screenshots/console.png)

## 前驱故障检测方法

原版 `CheckPredecessorTask.run()` 读取当前前驱并调用一次 `ping()`。捕获 `CommunicationException` 时立即调用 `References.removeReference`。此方法会从指表、后继列表和前驱位置清理相应引用。一次通信失败也可能是短时不可达，立即移除会让在线的前驱暂时从路由状态中消失。

改进版每次检查只执行一次 `ping()`。每个任务实例记录同一前驱任期内的连续失败数。第 1、2 次通信失败保留引用，第 3 次调用原有清理方法。成功后把失败数清零。图中 `action=reset streak=2` 表示清零前累计了两次失败。

**为什么需要缩短复查间隔。** 初版将阈值改成 3，仍在每次检查结束后等 12 秒。故障发生到下一次探测的等待时间取决于故障时刻，三次失败要经历约 24–36 秒的调度等待。B 的原有回归只观察 30 秒。一次在 [29.996 秒](results/history/bc-fixed-delay-near-limit.log) 观察到清除，另一次 [超过观察窗口](results/history/bc-fixed-delay-timeout.log)，其中 `predecessor_clear_ms=-1` 表示窗口内没有观测到清除。

最终版由 [ChordImpl.createTasks](src/de/uniba/wiai/lspi/chord/service/impl/ChordImpl.java#L403) 启动 [CheckPredecessorTask.schedule](src/de/uniba/wiai/lspi/chord/service/impl/CheckPredecessorTask.java#L86)。上一次探测结束后才安排下一次。健康时沿用配置间隔，累计 1 或 2 次失败后等待 `min(配置间隔, 3 秒)`。第三次失败移除引用，探测成功或切换前驱后恢复常规间隔。节点退出或模拟崩溃时取消待执行的检查。

下列两处源码分别控制失败后的处理和下一次检查时间。

```java
// CheckPredecessorTask.run 中，前驱版本未变且本轮通信失败
streak = ++this.consecutiveFailures;
if (streak >= FAILURE_THRESHOLD) {
    this.references.removeReference(predecessor);
    this.consecutiveFailures = 0;
    action = "remove";
} else {
    action = "keep";
}

// CheckPredecessorTask.schedule 在本轮 run 结束后计算延迟
int delay = consecutiveFailures == 0 ? intervalSeconds
        : Math.min(intervalSeconds, RETRY_SECONDS);
```

对前驱的新增、替换或清理会更新 `References` 中的版本号。探测开始前在引用表锁内读取前驱及版本号，执行 `ping` 时释放锁。再次加锁时只处理仍属于当前版本的结果。即使同一个引用在探测期间被移除又加入，旧探测结果也会被丢弃，下一次探测从新的一轮计数开始。对应改动见 [CheckPredecessorTask.run](src/de/uniba/wiai/lspi/chord/service/impl/CheckPredecessorTask.java)、[References.setPredecessor / removeReference](src/de/uniba/wiai/lspi/chord/service/impl/References.java) 及 [补丁](changes.patch)。

## 归属区间的边界验证

原版单节点插入在前驱为空时尝试向空引用转发。另一处问题出现在键的哈希恰好等于负责节点 ID 时。路由按 `(前驱, 本节点]` 定位，而数据访问只调用了两端均不包含的 `ID.isInInterval`。在双节点环中，目标节点收到写入后再次转发，两个节点循环调用 `insertEntry` 直到栈溢出。

C 版通过 [NodeImpl.forwardingPredecessor](src/de/uniba/wiai/lspi/chord/service/impl/NodeImpl.java#L236) 统一写入、读取、删除的判断。只读一次前驱引用。前驱为空、键等于本节点 ID 或键在开区间内时，均在本地处理。查询入口恰好是负责节点时，`findSuccessor` 直接返回本节点，记录 `TARGET_EQUALS_CURRENT`。 [单节点控制台记录](results/ide-console.log) · [原版边界日志](results/original-boundary-1.log) · [C 版边界日志](results/c-boundary-1.log)

## 测试步骤与输入

Windows 上使用 Oracle JDK 17.0.20.1 编译和运行，编译目标为 Java 8。脚本在临时副本中反向应用补丁重建原版，按路径排序并统一换行后校验 99 个 Java 文件的汇总摘要。将补丁正向应用到课程原始工程也验证了全部 100 个 Java 文件与交付的 C 版一致。 [原版构建记录](results/build-original.log) · [C 版构建记录](results/build-c.log) · [测试驱动](experiments/de/uniba/wiai/lspi/chord/service/impl/CExperiment.java) · [复现命令](README.md)

1. **查询。** 按 `20 → 60 → A0 → E0` 的顺序加入四节点，驱动原有稳定维护任务并核对每个直接后继。插入并读取 `book:7 → distributed`，用哈希首字节为 `FC` 的键 `route` 验证跨环边界的定位与删除。崩溃中间节点 `trace-c` 后再次读取 `book:7`。
2. **正常与短暂失联。** 保持目标端点在线，先做三次健康探测。测试驱动在隔离的引用表中切换指向真实端点的 `ThreadProxy.isValid`，逐次调用前驱检查方法，输入为 `FAIL, FAIL, OK, FAIL, FAIL, OK`。原版移除引用后，对应的后续失败轮会因没有前驱而跳过。每组恢复轮在需要时重新挂回在线目标，以便观察第二组输入。
3. **持续故障与重入。** 创建双节点，等一次健康的调度探测完成后，调用原项目的 `ThreadEndpoint.crash()`。仅在该用例中让前驱检查每 1 秒调度一次，并延后稳定维护和指表刷新，用 10 毫秒轮询记录观察节点第一次看到前驱为空的时间。随后让该节点以相同 URL 和 ID 重新加入，等健康探测到达，写入并读取 `book:7 → after-rejoin`。原版和 C 版各运行三轮。
4. **并发变更。** 累计两次失败后，用测试驱动让一次新探测停在端点回调中。此时从引用表移除并挂回同一个前驱，释放探测。检查旧结果出现 `discard_stale_probe`，并核对新版本的第一次失败从 1 开始。
5. **区间右端点。** 让双节点环中第二个节点的 ID 等于键 `exact-owner` 的真实 SHA-1 值 `0F399551F469E80D659679FFAB44C7F559775CC1`。先检查定位结果，再从另一节点写入和读取，从负责节点本地读取，最后跨节点删除并核对结果为空。原版用例仅在确认 `NodeImpl.insertEntry` 重复出现在栈中时记录 `STACK_OVERFLOW`。C 和 B+C 必须通过全部读写断言。

![短暂失联前后的探测记录](screenshots/transient.png)

![第一轮崩溃检测和重新加入的结果](screenshots/crash-rejoin.png)

## 实测结果

| 场景及口径 | 原版 | C 版 |
| --- | --- | --- |
| 正常，3 次成功探测 | 0 次移除，前驱始终存在 | 0 次移除，前驱始终存在 |
| 两组短暂失联，每组连续 2 次失败输入后恢复 | 误删 2 次，人工恢复引用 2 次 | 误删 0 次，两次成功均将连续失败计数从 2 清零 |
| 持续故障，清除引用耗时 3 轮（毫秒） | 1029、1028、1015，中位数 **1028** | 3059、3042、3052，中位数 **3052** |
| 相同 URL、ID 重新加入后写读 | 3/3 轮通过 | 3/3 轮通过 |
| 查询 `book:7`，四节点，入口 `trace-a` | 返回 `distributed` | 返回相同值，记录 `trace-a → trace-c` 的转发和 `trace-d` 的负责节点定位 |
| 键哈希与节点 ID 完全一致 | 路由定位正确，写入时栈溢出 | 跨节点写入、远端读取、本地读取和删除均通过 |

[汇总数据 CSV](results/metrics.csv) · [原版短暂失联日志](results/original-transient-1.log) · [C 版短暂失联与并发变更日志](results/c-transient-1.log) · [原版崩溃与重入日志](results/original-crash-1.log) · [C 版崩溃与重入日志](results/c-crash-1.log)

B+C 版通过查询、短暂失联、持续故障、重入和区间右端点验证。`successors-3` 档实测后继列表容量为 3。五节点回归保留 B 的 30 秒观察窗口和其他维护任务。下表是各档一次实测，包含维护任务之间的影响，与上述隔离的双节点实验分开解读。 [B+C 路由及参数](results/bc-route-oclocal-1.log) · [B+C 边界测试](results/bc-boundary-1.log)

| 五节点整合版 | 前驱清除 | 直接后继清除 | 故障后读取成功 | 断言通过 |
| --- | ---: | ---: | ---: | ---: |
| [默认档](results/bc-b-basic-default.log) | 12.015 秒 | 12.015 秒 | 320/320 | 32/32 |
| [前驱加速档](results/bc-b-basic.log) | 6.225 秒 | 12.027 秒 | 320/320 | 32/32 |

## 效果、代价与局限

- **少误删，持续故障确认更慢。** 两组短暂失联均被容忍。1 秒间隔下持续故障确认的实测中位数增加 2.024 秒。默认健康检查间隔为 12 秒时，第一次失败后的两次复查合计等待 6 秒。仅计算调度等待，故障发生后约需 6–18 秒。探测耗时和调度抖动可能使实际耗时更长，稳定维护和查询转发也可能提前清理引用。
- **探测频率与额外开销。** 每轮探测一次。健康期间频率不变，前驱可疑时最多安排两轮间隔更短的复查，多个节点同时失联时短时探测负载会上升。每个任务额外保存前驱版本与计数，每张引用表保存一个前驱版本号。查询追踪需要格式化日志和传递关联字段，默认关闭。开启后会记录键文本，演示使用非敏感样例键。
- **结论适用范围。** 短暂失联由本地代理定点注入。崩溃由原项目的逻辑节点崩溃接口触发。重入实验验证了恢复后的新写读。TCP 实验验证了本机四 JVM 间的追踪上下文，采样耗时来自本机 `oclocal` 双节点。课程原版 `ocrmi` 在本次 JDK 环境启动时缺少静态 stub，本次跨 JVM 验证使用了 `ocsocket`。 [原版 RMI 启动日志](results/original-ocrmi-startup.log)

## 体会和建议

单看一次成功查询很难看出路由表如何选路。把相同查询编号下的候选、下一跳和负责节点连起来后，能解释故障时为什么会有两次重试。设置故障阈值时也需要同时考虑检查间隔。实测中，三次失败规则在 1 秒实验里表现稳定，恢复到 12 秒默认间隔后却出现过超时。建议保留原观察窗口，同时记录健康期探测频率、误删次数和持续故障清除耗时。后续可在不同故障发生时刻重复采样，检验调度相位和网络延迟的影响。

## 报告和答辩素材索引

| 展示内容 | 供稿或证据 |
| --- | --- |
| 一次读取如何定位到 D | 查询追踪一节与 [逐跳截图](screenshots/lookup.png)。按 `begin → visit → forward → resolve → read → complete` 展示 |
| 控制台实际选了哪个候选节点 | [五节点控制台快照](screenshots/console.png) 中比较 `n2` 和 `n3` 的 ID，再看 `n4` 的归属区间 |
| 为什么短时丢包会误判，成功后如何复位 | 前驱故障检测方法一节与 [两组短暂失联截图](screenshots/transient.png) |
| 持续故障的耗时，重入后如何验证 | [崩溃与重入截图](screenshots/crash-rejoin.png) 与 [三轮数据](results/metrics.csv) |
| 方法改动与实验体会 | 按 [补丁](changes.patch) 展示探测、版本校验和阈值分支。结合实测说明提高容忍度会推迟确认，需要同时检查误删次数和确认时延 |

四张结果图均节选自[实测日志](results)。查询图保留一次查询编号和完整键哈希，用节点地址标识每一跳。完整字段和时间记录见对应日志。按[复现说明](README.md)可重新生成各图。
