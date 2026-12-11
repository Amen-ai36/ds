# 实验3：成员 B 交付材料

本目录对应 `third` 分支《实验3_三人分工方案.md》中的 B：原版运行、节点与数据操作、源码参数修改、对照实验及最终集成验证准备。

## 快速使用

需要 **Python 3.9+ 和完整 JDK 17+**。已在 Windows、Microsoft OpenJDK 17.0.17 验证。优先设置 `JAVA_HOME`；依赖 `log4j.jar` 已随下发项目保留，构建和运行无需联网、Maven 或 Ant。

在本目录打开终端，依次执行：

```powershell
python scripts/build.py
python scripts/console_demo.py
python scripts/run_experiments.py --repetitions 3 --basic
```

已保存材料的完整性与最终 JAR 参数检查可运行 `python scripts/validate_package.py`。该检查也要求交付中保留最终 B 版的基础回归记录。

最后一条默认串行运行，耗时约 18 分钟；本次实测采用 `--jobs 4` 并行运行独立 JVM，约 5 分钟。并行运行共享主机资源，因此本材料不将毫秒级计时解释为独立机器上的性能基准。

## 文件说明

| 路径 | 用途 |
|---|---|
| `B_运行与实验报告.md` | 可供 A 直接整合的实验供稿，含真实结果和局限 |
| `B_参数修改说明.md` | 三个参数的源码读取、生效、对照方法及代码差异 |
| `B_操作清单.md` | 原版控制台的命令、观察位置和输出解释 |
| `B_集成验收与素材索引.md` | 已完成范围、C 待交接事项、报告/PPT 素材位置 |
| `openchord/src` | 下发的 99 个 Java 源文件，以及 B 新增的参数类；保留原许可 |
| `openchord/config`、`openchord/lib` | 原始配置、原项目自带依赖 |
| `baseline/ChordImpl.java` | 未修改的原版文件；构建原版时替换回该文件并排除 B 参数类 |
| `baseline/original-source-sha256.json` | 下发 99 个 Java 文件的原始字节校验值 |
| `baseline/parameter-changes.patch` | `ChordImpl.java` 的实际修改差异 |
| `experiments` | B 的测试驱动、原版控制台重放工具；不实现 C 的查询追踪或检测算法 |
| `scripts` | 离线编译、控制台重放、重复实验、B+C 接收后验收脚本 |
| `dist` | 从源码重新构建的原版与 B 参数版 JAR |
| `results` | 完整原始日志、每次执行参数与退出状态、JSON 和 CSV 结果 |
| `figures` | 基于实测数据生成的日志摘录图与结果表，明确标注为非截图 |

## 启动交互控制台

完成构建后：

```powershell
java --add-opens=java.base/java.util.concurrent=ALL-UNNAMED -cp "dist/openchord-original.jar;openchord/lib/log4j.jar" de.uniba.wiai.lspi.chord.console.Main
```

在 Linux/macOS 上，将 classpath 的 `;` 换成 `:`。节点与数据命令见 `B_操作清单.md`。

切换 B 参数版时使用 `dist/openchord-b.jar`，并在 `-cp` 前添加以下一项：

```text
-Dlab.b.profile=stabilize-fast
-Dlab.b.profile=predecessor-fast
-Dlab.b.profile=successors-3
```

不指定 `lab.b.profile` 时使用原配置值。每次切换必须重启 JVM，因为项目将参数读入静态常量。

## C 代码交接后的验证

C 交付后，先将其改动与 B 的参数改动合并成完整 `src`，再执行：

```powershell
python scripts/verify_integration.py --source-dir "合并后的src目录"
```

此脚本重新编译并执行 B 的基础场景。C 的查询追踪格式、方法行为变化和故障恢复专项测试，仍须按 C 实际交付的验收步骤核对。目前仓库尚无 C 实现，**本次没有声称已完成 B+C 集成验收**。

## 实验边界

- 使用 OpenChord 原有 `oclocal` 通信：单 JVM 内的五个独立逻辑节点，具有各自数据和路由状态。
- 崩溃通过下发源码原有 `ThreadEndpoint.crash()` 模拟；不是断电或跨主机网络分区实验。
- 没有新增 C 的逐跳查询追踪、故障检测算法，也没有实现 A 的 WAL/副本确认架构设计。
- 所有图表由 `results` 中的真实记录生成；日志查看页截图应与原始日志配合阅读。

下发 OpenChord 源码及依赖的许可按原项目随附文件保留，见 `openchord/license.txt`。
