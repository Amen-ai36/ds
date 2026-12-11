# B 集成验收与素材索引

## 完成情况

| B 分工项 | 当前状态 | 证据 |
|---|---|---|
| 原版环境配置、源码编译和运行 | 已完成 | README、构建脚本、原版 JAR、控制台日志 |
| 节点创建、加入、正常退出、模拟故障 | 已完成 | console-original 日志；basic-original-1 日志 |
| 数据插入、跨节点查询、删除及输出解释 | 已完成 | 操作清单；500/500 初始读取；多值和删除断言 |
| 源码参数修改 | 已完成 | ChordImpl、BParameters、参数差异文件 |
| 固定条件的参数对照 | 已完成 | 四组各三轮，metrics.csv 和 summary.json |
| B 参数版重新编译及验证 | 已完成 | openchord-b.jar；九轮 B 档位实验全部通过 |
| 原始日志、结果表、成文说明 | 已完成 | results、B_运行与实验报告.md |
| 运行窗口原生截图 | 待补 | 已提供日志查看 HTML 和明确标注“非截图”的日志摘录图；未冒充原生截图 |
| B+C 最终整合验证 | 待 C 交付 | 当前 third 没有 C 实现，已提供接收后构建与基础验收脚本 |

原生截图未自动取得：当前 Chrome 无控制连接，内置浏览器无法访问本机日志查看地址。可本地打开 `evidence-basic.html`、`evidence-parameters.html` 并截图，或按操作清单对交互终端截图。原始日志和可复现记录已保留。

## C 交接后的步骤

1. 接收 C 的源码版本、差异、逐跳查询示例、方法改进说明、正常/故障/恢复测试步骤。
2. 在单独目录合并 C 的改动与 B 的三处参数读取及 BParameters。特别核对双方是否同时修改 ChordImpl 和维护任务。
3. 执行 `python scripts/verify_integration.py --source-dir "合并后的src"`，从源码构建整合 JAR并执行基础回归。
4. 执行 C 的专项步骤，核对查询目标、当前节点、下一跳依据、负责节点等输出，核对正常/故障/恢复时的方法行为。
5. 若 C 修改维护频率或故障判定，重新运行参数对照，记录交互影响，不直接沿用原版计时结论。
6. 保留整合版本的源码、构建日志、JAR、全部运行日志和 C 专项结果，再由 B、C 共同确认冻结版本。

脚本的基础回归通过不能替代第 4 步的 C 专项验收。当前没有伪造该步骤的通过记录。

## 给 A 和第四人的素材索引

| 要讲的内容 | 文稿/数据 | 日志/图示 |
|---|---|---|
| 环境与运行 | README、B_操作清单.md | results/console-original/console.log |
| 五节点与数据操作 | B_运行与实验报告.md 第 4 节 | results/basic-original-1/console.log；figures/basic-log.svg |
| 三项参数如何生效 | B_参数修改说明.md | baseline/parameter-changes.patch；BParameters.java |
| 参数收益与开销 | B_运行与实验报告.md 第 5、6 节 | results/metrics.csv；figures/parameter-results.svg |
| 前驱检查不一定更快 | 同上第 6 节 | predecessor-fast 三轮原始日志及 CSV |
| 故障模拟及边界 | B_操作清单.md、报告第 6 节 | crash 标记、引用清理指标、故障后读取计数 |
| 可复现演示 | README 命令、操作清单 | scripts/console_demo.py、scripts/run_experiments.py |

图示均从真实记录生成；SVG 是数据/日志摘录图，不是运行窗口截图。A 可将 B 供稿整理到实验过程、结果、问题分析和体会建议。此交付不覆盖 A 的报告统稿和 C 的方法实现。
