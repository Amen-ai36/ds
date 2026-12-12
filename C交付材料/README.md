# 实验三成员 C 交付材料

在 OpenChord 1.0.5 中为每次查询记录逐跳路径。前驱检查容忍同一前驱的两次连续通信失败，第三次失败才移除引用。健康时沿用原有检查间隔，失败后最多等 3 秒再检查。另修复了单节点写入和键哈希恰好等于节点 ID 时的转发问题。

| 材料 | 用途 |
| --- | --- |
| [实验报告供稿](C_实验报告供稿.md) | 查询路径逐步解读、原方法和新方法、测试输入、数据对照、取舍及答辩素材索引 |
| [完整 C 版源码](src) 与 [统一补丁](changes.patch) | `src` 包含 100 个 Java 文件。补丁单独列出 10 个修改或新增文件，以 OpenChord 项目根目录为准 |
| [实验数据](results/metrics.csv) 与 [原始运行日志](results) | 包含原版、C 版和 B+C 版。TCP 的每个节点各保存一份进程日志 |
| [五节点控制台](screenshots/console.png) | 原版与 C 版首次跨节点读取的控制台输出节选 |
| [查询](screenshots/lookup.png)、[短暂失联](screenshots/transient.png)、[崩溃与重入](screenshots/crash-rejoin.png) | 逐跳选路、连续失败计数、首轮故障检测时间与恢复结果 |
| [C 版 JAR](dist/openchord-c.jar) 与 [B+C 集成 JAR](dist/openchord-bc.jar) | 从源码构建的控制台程序，依赖随工程放在 [lib](lib) |

## 在 VS Code 中打开

打开 `ds` 或 `C交付材料`，等 Java 扩展导入 `OpenChord-Lab3-C`。在“运行和调试”中选择以下启动配置，按 F5。

- **OpenChord C 四节点查询演示** 会自动建环并读写数据。用 `book:7` 找到第一次 `begin`，沿相同 `query` 看下一跳与负责节点，结尾应显示 `RESULT case=route status=PASS`。
- **OpenChord C 查询追踪** 启动交互控制台，等待 `oc >` 后逐条输入命令。

[工程配置](.project) 与 [类路径](.classpath) 包含源码、测试、`config` 资源和本地依赖。两个目录的启动配置均指向该工程，避免与同名入口混淆。 [IDE 导入实测](results/ide-import.log) · [IDE 编译后的四节点演示](results/ide-route.log) · [IDE 编译后的控制台](results/ide-console.log)

在 `ds` 根目录打开工作区时，[工作区设置](../.vscode/settings.json) 也会把 C 目录的 `log4j.jar` 加入 VS Code 自动推断的 Java 工程。 [类路径更新实测](results/ide-log4j-resolution.log)

如果旧窗口仍显示补齐源码之前的诊断，通过命令面板执行 `Developer: Reload Window`，让 Java 扩展重新导入工程。

## 只用 C 文件夹复现

以下命令均在 `C交付材料` 目录执行。使用 JDK 17 和 Python 3.9+。本次为 JDK 17.0.20.1。如果装有多套 JDK，将当前终端的 `JAVA_HOME` 指向 JDK 17。仅运行 C 版时，脚本直接编译 `src`，无需 Git 或其他成员的文件。

```powershell
python -X utf8 scripts/run.py --suite standalone --repetitions 1 --jar-dir build/recheck-dist
```

对照实验另需 Git。脚本在临时副本上反向应用 `changes.patch`，校验得到的 99 个原版 Java 文件与课程参考代码的 SHA-256 汇总值相同，再分别编译。临时目录中的操作不改变交付源码。

```powershell
python -X utf8 scripts/run.py --suite local --repetitions 3 --output build/recheck --jar-dir build/recheck-dist
```

`build/recheck/metrics.csv` 记录各场景结果。原版的 `exact_owner` 应显示 `STACK_OVERFLOW`，表示测试复现了原版在环区间右端点的递归转发。C 版同一行必须是 `PASS`。其他对照关注 `evictions`、`elapsed_ms` 和 `rejoin`。单独运行四 JVM 的 TCP 查询与关闭追踪对照时使用 `--suite transports`，建议指定另一输出目录以保留先前 CSV。

在 Windows 上使用 PowerShell 7，可从刚才的日志生成三张结果图。如果同一目录还有原版与 C 版的控制台日志，脚本也会生成五节点控制台图。直接使用随附的日志重建全部四张图时，将 `-Results` 改为 `results`。

```powershell
pwsh -NoProfile -STA -File scripts/capture-evidence.ps1 -Results build/recheck -Output build/recheck-screenshots
```

## 控制台演示

手动演示可直接启动随附的 C 版 JAR。等每次出现 `oc >` 后再输入 [console-commands.txt](experiments/console-commands.txt) 中的下一条命令。原项目每轮都会重新创建输入缓冲区，整段粘贴可能漏读。输入 `exit` 后用 `y` 确认。 `openchord.lookup.trace` 控制查询追踪，`openchord.predecessor.trace` 可单独开启前驱检查日志。

```powershell
java "-Dopenchord.lookup.trace=true" -cp "dist/openchord-c.jar;lib/log4j.jar" de.uniba.wiai.lspi.chord.console.Main
```

运行过上面的 `--suite local` 后，可用 [演示脚本](scripts/demo-console.py) 同时启动原版和 C 版的真实控制台。脚本等提示符出现再发下一条命令，包括等待建环的 36 秒。两版都应先读到 `distributed`，删除后结果为空。需要同时生成输出快照时，在命令末尾附加 `--capture build/recheck-screenshots`，需 Windows 和 PowerShell 7。 [原版实测](results/original-console.log) · [C 版实测](results/c-console.log)

```powershell
python -X utf8 scripts/demo-console.py --jar-dir build/recheck-dist --output build/recheck
```

## B 集成核对

同级有 `B交付材料` 时可运行全套检查。脚本在 B 源码副本上应用补丁，保留 B 的参数读取，构建原版、C 版、B+C 版，并使用 B 原有的 30 秒故障观察窗口依次跑默认档和前驱加速档。仅运行集成检查可将 `all` 换为 `integration`。全套检查需要数分钟。

```powershell
python -X utf8 scripts/run.py --suite all --repetitions 3 --output build/recheck --jar-dir build/recheck-dist
```

从 `ds` 仓库根目录可单独校验补丁上下文。

```powershell
git apply --check --ignore-space-change --whitespace=nowarn --directory="B交付材料/openchord" "C交付材料/changes.patch"
```

核对 [后继容量为 3 时的查询](results/bc-route-oclocal-1.log)、[五节点默认参数回归](results/bc-b-basic-default.log) 和 [五节点前驱加速档回归](results/bc-b-basic.log)。两份五节点日志均须包含 `METRIC checks_passed=32` 与 `RESULT PASS`。
