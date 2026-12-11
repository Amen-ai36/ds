# B 参数修改说明

## 修改范围

原来的 99 个 Java 源文件中，仅 `service/impl/ChordImpl.java` 改变参数读取表达式；另新增同包 `BParameters.java`。节点发现、路由、维护任务内部实现、故障检测策略和数据复制流程均沿用下发代码。

所有相对源码路径以 `openchord/src/de/uniba/wiai/lspi/chord/` 为根。

| 位置 | 原有行为 | B 的变化 |
|---|---|---|
| `service/impl/ChordImpl.java` 的 `STABILIZE_TASK_INTERVAL` | 从配置读取 StabilizeTask.interval | 通过 BParameters 读取，按实验档位选择原值或 3 秒 |
| 同文件 `CHECK_PREDECESSOR_TASK_INTERVAL` | 从配置读取 CheckPredecessorTask.interval | 通过 BParameters 读取，按实验档位选择原值或 3 秒 |
| 同文件 `NUMBER_OF_SUCCESSORS` | 从配置读取 successors，至少为 1 | 保留至少为 1 的约束，按档位选择原值或 3 |
| `service/impl/BParameters.java` | 原版不存在 | 三个明确的源码参数改动，以 JVM 属性选择单项实验 |

`baseline/parameter-changes.patch` 保存 ChordImpl 的实际差异；新增参数类包含三个可直接检查的源码改动。

## 参数原值、新值和生效路径

以下配置键均以前缀 `de.uniba.wiai.lspi.chord.service.impl.ChordImpl.` 开头。

| profile | 配置键后缀 | 原值 | 本实验新值 | 其他参数 |
|---|---|---:|---:|---|
| baseline / 原版 | 全部 | 原配置 | 原配置 | 不变 |
| stabilize-fast | StabilizeTask.interval | 12 秒 | 3 秒 | 不变 |
| predecessor-fast | CheckPredecessorTask.interval | 12 秒 | 3 秒 | 不变 |
| successors-3 | successors | 2 | 3 | 不变 |

原有 `PropertiesLoader.loadPropertyFile()` 将 classpath 中的 `chord.properties` 放入系统属性；之后 ChordImpl 初始化静态常量。BParameters 在此处读取实验 profile，再决定单个参数值。`createTasks()` 仍通过 `scheduleWithFixedDelay(..., TimeUnit.SECONDS)` 启动任务。因此“3 秒”是一次任务完成后到下次执行的延迟，并非无条件的精确固定频率。

三个 profile 分开运行，未同时改变多个参数。`start` 参数没有改变：稳定维护首次启动 12 秒、前驱检查首次启动 6 秒、Finger 修复首次启动 0 秒；Finger 修复间隔始终为 12 秒。

项目把参数保存为静态常量，修改 profile 后须重启 JVM。原始配置文件保留不变，避免被配置覆盖而误判源码修改未生效。

## 对照实验方法

- 固定五个节点，其 160 位 ID 的首字节分别为 `10/40/70/A0/D0`，其余字节为零。
- 固定 100 个键 `book:000` 至 `book:099` 和对应值；入口轮流为五个节点。
- 每组先等待 36 秒，使原版维护任务完成多轮；校验 500 次跨节点读取。
- 再等待异步复制 3 秒，读取各节点存储条目数和后继引用数。
- 观察 24 秒无前台请求窗口，通过原版 `InvocationListener` 统计远程 notify 和 ping 调用。
- 使用原版 `ThreadEndpoint.crash()` 关闭节点 4，50 毫秒轮询一次本地引用；故障观察期间不主动发出查询或 ping，避免前台操作加速引用清理。
- 记录节点 0 前驱中的故障引用清理时间、节点 3 直接后继中的故障引用清理时间；之后验证四个存活节点的 400 次读取。
- 原版及三个参数档位各重复三次，原始日志和每轮实际指标全部保留。

## 如何解释结果

- notify、ping 是原有本地通信端点观测到的调用计数，不是网络字节数，也不等于全部维护 CPU 开销。
- 存储条目数统计包含副本；观察到 300/400 份条目只能说明本次稳态复制结果，不能直接证明任意多节点故障容错性。
- 故障清理时间受任务启动相位和其他节点的通知影响。较短的前驱检查间隔不保证每次故障都更快被发现。
- 本次原版和 B 参数版均未新增检测算法，方法改进由 C 负责。

具体实测数值、重复波动和局限见 `B_运行与实验报告.md`。
