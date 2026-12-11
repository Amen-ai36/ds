# 实验三成员 C 交付材料

在 OpenChord 1.0.5 中补充了按请求关联的查询追踪，并把前驱检查改为同一前驱连续三次通信失败才移除引用。原版与改进版都从源码重新编译，并用相同的节点、输入和故障步骤做了对照。

| 材料 | 用途 |
| --- | --- |
| [实验报告供稿](C_实验报告供稿.md) | 查询路径逐步解读、原方法和新方法、测试输入、数据对照、取舍及答辩素材索引 |
| [完整 C 版源码](src) 与 [统一补丁](changes.patch) | `src` 包含 100 个 Java 文件。补丁单独列出 10 个修改或新增文件，以 OpenChord 项目根目录为准 |
| [实验数据](results/metrics.csv) 与 [原始运行日志](results) | 包含原版、C 版和 B+C 版。TCP 的每个节点各保存一份进程日志 |
| [查询](screenshots/lookup.png)、[短暂失联](screenshots/transient.png)、[崩溃与重入](screenshots/crash-rejoin.png) | 实测日志回放截图，截图中的行号可定位到原始日志 |
| [C 版 JAR](dist/openchord-c.jar) 与 [B+C 集成 JAR](dist/openchord-bc.jar) | 从源码构建的控制台程序，依赖随工程放在 [lib](lib) |

## 在 VS Code 中打开

将 `C交付材料` 作为文件夹打开。Java 扩展通过 [.project](.project) 和 [.classpath](.classpath) 导入 `OpenChord-Lab3-C`，加载完整源码、`config` 资源和本地依赖。选择“OpenChord C 查询追踪”启动配置后按 F5，即可运行控制台。打开上级 `ds` 时，也可以从 Java Projects 中找到该工程并运行 `Main.java`。 [IDE 导入实测](results/ide-import.log) · [IDE 编译后的控制台实测](results/ide-console.log)

在 `ds` 根目录打开工作区时，[工作区设置](../.vscode/settings.json) 也会把 C 目录的 `log4j.jar` 加入 VS Code 自动推断的 Java 工程。 [类路径更新实测](results/ide-log4j-resolution.log)

如果旧窗口仍显示补齐源码之前的诊断，通过命令面板执行 `Developer: Reload Window`，让 Java 扩展重新导入工程。

在本目录运行下列命令，可独立重编译 C 版并验证查询、短暂失联、崩溃与重入。

```powershell
python -X utf8 scripts/run.py --suite standalone --repetitions 1 --jar-dir build/recheck-dist
```

## 复现对照实验

需要 JDK 17、Python 3.9+ 和 Git。本次验证使用 JDK 17.0.20.1。若电脑装有多套 JDK，可以在当前终端将 `JAVA_HOME` 指向 JDK 17。前后对照及集成实验使用同级的 `B交付材料`。脚本会直接编译 C 版工程，从 B 的源码与基线重建原版，应用补丁构建 B+C 版，并写出日志和 CSV。

```powershell
python -X utf8 scripts/run.py --suite all --repetitions 3 --output build/recheck --jar-dir build/recheck-dist
```

`--suite local` 运行原版和 C 版的本地对照。 `--suite transports` 运行四 JVM 的 TCP 查询和关闭追踪的对照。 `--suite integration` 运行 B+C 专项及 B 的五节点回归。全量复现通常需要数分钟。使用 PowerShell 7 可由重跑的原始日志生成三张回放截图。

```powershell
pwsh -NoProfile -STA -File scripts/capture-evidence.ps1 -Results build/recheck -Output build/recheck-screenshots
```

## 控制台演示

使用 JDK 17 的 `java` 启动。依次输入 [console-commands.txt](experiments/console-commands.txt) 中的命令，第二次查询在删除后执行。交互模式下输入 `exit` 后用 `y` 确认。 `openchord.lookup.trace` 控制查询追踪，`openchord.predecessor.trace` 可单独开启前驱检查日志。 [原版控制台实测](results/original-console.log) · [C 版控制台实测](results/c-console.log)

```powershell
java "-Dopenchord.lookup.trace=true" -cp "dist/openchord-c.jar;lib/log4j.jar" de.uniba.wiai.lspi.chord.console.Main
```

复现自动重放时，用 B 已提供的 `BConsoleReplay` 向真实控制台的 `Main.main(args)` 传入同一组命令。回放辅助类从 B 的 JAR 加载，控制台程序从类路径首位的 C 版 JAR 加载。

```powershell
$commands = Get-Content -LiteralPath experiments/console-commands.txt
$classPath = "dist/openchord-c.jar;../B交付材料/dist/openchord-original.jar;lib/log4j.jar"
java "-Dopenchord.lookup.trace=true" -cp $classPath de.uniba.wiai.lspi.chord.service.impl.BConsoleReplay @commands
```

## B 集成核对

交付中的 B+C 版已在独立构建目录应用补丁并通过专项验证。成员 B 合并时使用统一补丁，让 `ChordImpl.java` 保留 B 的参数读取和 C 的查询挂载点。从 `ds` 仓库根目录可以先校验补丁上下文。

```powershell
git apply --check --ignore-space-change --whitespace=nowarn --directory="B交付材料/openchord" "C交付材料/changes.patch"
```

核对 `profile=successors-3` 下后继列表容量实为 3 且查询成功。B 的五节点回归分别保留 [默认参数实测](results/bc-b-basic-default.log) 和 [前驱检查加速档实测](results/bc-b-basic.log)。
