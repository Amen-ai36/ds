# B 原版操作清单与输出解释

## 环境和版本

本次使用 Windows、Python 3.11、Microsoft OpenJDK 17.0.17。`scripts/build.py` 将原项目的 Latin-1 源码按 Java 8 语言/API 目标编译，运行使用 JDK 17。原始配置和 Log4j 依赖保持下发内容。

原版源码由 `openchord/src` 加 `baseline/ChordImpl.java` 重建，排除 B 新增参数类。B 的实验驱动与产品类分包文件保存，驱动调用真实 OpenChord API，不替换其数据和路由实现。

## 控制台操作

运行 `python scripts/console_demo.py` 可重放以下控制台命令。也可以按 README 启动交互控制台后逐条输入。

| 顺序 | 命令 | 观察和解释 |
|---|---|---|
| 1 | `create -names n0` | 创建单节点环 |
| 2 | `create -names n1_n2_n3_n4 -bootstraps n0` | 四个节点通过 n0 加入；下划线分隔节点名 |
| 3 | `wait -millis 36000` | 等待原版维护任务多轮运行 |
| 4 | `show` | 列出现有逻辑节点；命令名称是 show |
| 5 | `refs -node n0` | 查看 Finger Table、后继列表和前驱 |
| 6 | `successors -node n0` | 查看 n0 保存的后继引用 |
| 7 | `insert -node n0 -key book:7 -value distributed` | 从 n0 发起插入；实际归属由键哈希决定 |
| 8 | `retrieve -node n3 -key book:7` | 从其他入口节点查询；期望找到 distributed |
| 9 | `entries` | 查看各节点存储条目；含原版异步复制产生的副本 |
| 10 | `remove -node n2 -key book:7 -value distributed` | 删除指定键下的指定值 |
| 11 | `retrieve -node n1 -key book:7` | 验证删除后的查询返回空集合 |
| 12 | `shutdown -names n2` | 正常退出，调用 leave |
| 13 | `wait -millis 24000`、`show` | 等待引用更新，确认在线节点 |
| 14 | `crash -names n4` | 调用原版故障模拟，不执行正常 leave |
| 15 | `wait -millis 24000`、`refs -node n0` | 观察故障后的引用 |
| 16 | `shutdown -all`、`exit` | 退出演示 |

控制台真实输出在 `results/console-original/console.log`，重放命令在同目录 `commands.txt`。`BConsoleReplay` 使用原控制台已经提供的 `Main.main(args)` 命令数组入口；仅负责阻止旧控制台在 stdin EOF 时空转，以及在宏结束后关闭本次 JVM。

## 自动验证补充

`BExperiment basic` 另覆盖以下断言，并保留完整输出：

- 100 个键从不同节点插入，每个键从五个节点分别查询。
- 同一个键插入 red、blue 两个值；删除 red 后保留 blue。
- 删除 20 个键，并逐个验证为空；查询不存在的键也为空。
- 节点 2 正常退出后，从其他四个节点读取剩余 80 个键。
- 节点 2 使用相同 URL/ID 重新加入后，五个节点读取剩余键。
- 节点 4 崩溃后观察前驱/后继清理，并从存活节点读取剩余键。

## 输出阅读注意点

1. 控制台的节点名对应入口或实例；它不等于数据一定存放的节点。
2. ID 默认只显示前四个字节，完整 ID 是 160 位；实验驱动另记录完整十六进制 ID。
3. `Entries` 既包含负责区间的数据，也可能包含副本。多个节点出现同一条目不是重复插入的直接证据。
4. 原接口是一个键对应一个值集合，`remove` 必须同时给键和值。
5. `oclocal` 是下发项目支持的单 JVM 逻辑节点通信。这里验证算法和操作，不据此声称验证了跨主机网络时延、断电恢复或网络分区。
6. 控制台重放中，n2 正常退出后仍可能暂留在其他节点的非直接后继引用里；实际日志中就出现了该现象。维护任务并不在每轮主动探测所有缓存引用，不能把演示描述成“所有列表立即清除全部离线节点”。

## 本次遇到的问题及处理

- 下发部分源码注释使用 Latin-1；构建明确指定该编码，保持原文件字节。
- Windows 中文目录可能影响 javac 参数文件；参数文件使用相对 ASCII 路径。
- JDK 17 执行原版 crash 反射需要 `--add-opens=java.base/java.util.concurrent=ALL-UNNAMED`；只对本次 JVM 指定，未改故障检测算法。
- 原控制台在向 stdin 一次性管道输入多行后可能丢失后续输入并在 EOF 空转；使用原有命令数组入口重放，交互使用仍按正常终端逐条输入。
