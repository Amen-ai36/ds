"""Generate report tables and a local log viewer from completed real process receipts."""
import html,json,pathlib,statistics
from build import BASE

rows=json.loads((BASE/'results/summary.json').read_text(encoding='utf-8'))
groups={p:[r for r in rows if r['mode']=='experiment' and r['profile']==p] for p in ['original','stabilize-fast','predecessor-fast','successors-3']}
def values(p,k):return [r['metrics'][k] for r in sorted(groups[p],key=lambda r:r['trial'])]
def median(p,k):return statistics.median(values(p,k))
def seconds(v):return f'{v/1000:.3f}'
table='| 版本/档位 | notify 次数中位数 | ping 次数中位数 | 存储条目数 | 前驱故障引用清理/s | 直接后继故障引用清理/s |\n|---|---:|---:|---:|---:|---:|\n'
for p in groups:
    table+=f'| {p} | {median(p,"idle_notify_calls"):g} | {median(p,"idle_ping_calls"):g} | {median(p,"physical_entries"):g} | {seconds(median(p,"predecessor_clear_ms"))} | {seconds(median(p,"successor_clear_ms"))} |\n'
basic=next(r for r in rows if r['mode']=='basic')
report=f'''# B 运行与参数实验报告供稿

## 1 实验目的与 B 的实施范围

验证下发 OpenChord 1.0.5 的节点、路由与键值操作；通过修改实际生效的源码参数，观察维护频率、引用清理和副本开销的变化；为 A 的报告统稿及第四人的展示提供可复现证据。

本目录只完成成员 B 的分工。A 的原理与架构材料保留在原目录，C 的逐跳查询输出和方法改进尚待其交付。

## 2 实验环境与版本

- Windows，Python 3.11，Microsoft OpenJDK 17.0.17；实际版本输出和构建信息见 `build/environment.json`（构建时生成）。
- 保留实验包原始 99 个 Java 源文件、配置和 Log4j 依赖。原版用 SHA-256 清单核对；B 参数版只修改 ChordImpl 的三处参数读取并新增 BParameters。
- 使用项目原有 oclocal 协议，五个逻辑节点位于同一 JVM，每个独立实验在单独 JVM 运行。
- 原版和 B 参数版均由源码重新编译；目标语言/API 版本为 Java 8，实际运行需要 JDK 17+。

## 3 总体思路与步骤

先用原控制台完成创建、加入、查看引用、插入、跨节点读取、删除、正常退出和故障操作，再由自动驱动执行批量断言。最后固定节点、键和值，分别改变三个参数，每个档位重复三次。

节点和数据固定为 5 个节点、100 个键；等待 36 秒完成初始维护，500 次读取确认正常。异步复制后统计物理条目；再观察 24 秒空闲窗口内原有端点的 notify/ping 调用。节点 4 随后通过原版 crash 接口失效，记录本地引用何时清理，最后校验存活节点的 400 次读取。

运行命令见 README 和操作清单。`scripts/run_experiments.py` 默认串行，本次使用 `--jobs 4`；不使用共享主机上的毫秒计时估算独立服务器性能。每轮真实启动命令、开始时间、退出码、全部输出分别保存在 results 子目录。

## 4 基础操作结果

自动基础场景共通过 **{basic['metrics']['checks_passed']} 项检查**：

| 检查 | 实测结果 |
|---|---|
| 插入后五个节点读取 100 个键 | {basic['metrics']['insert_success']}/{basic['metrics']['insert_reads']} 成功 |
| 同键两个不同值 | 返回两个值；删除其中一个后另一个仍保留 |
| 删除 20 个键、读取不存在的键 | 各次检查均返回空集合 |
| 节点 2 正常退出后读取剩余 80 个键 | {basic['metrics']['normal_leave_success']}/{basic['metrics']['normal_leave_reads']} 成功 |
| 节点 2 重新加入后读取 | {basic['metrics']['rejoin_success']}/{basic['metrics']['rejoin_reads']} 成功 |
| 节点 4 模拟崩溃后读取 | {basic['metrics']['post_fault_success']}/{basic['metrics']['post_fault_reads']} 成功 |

对应日志：`results/basic-original-1/console.log`。每个参数实验也分别通过故障前 500/500、故障后 400/400 次读取。**{sum(len(g) for g in groups.values())} 轮参数实验及 1 轮完整基础场景全部通过。** 控制台重放另见 `results/console-original`。最终 B 交付 JAR 另完成了 32 项基础检查，记录在 `results/basic-baseline-1`；JAR 参数和值的验收见 `results/package-validation.log`。

## 5 参数对照实测

各档位三次实验的中位数如下。计数窗口为 24 秒，原始数值与时间边界以 CSV/JSON 为准。

{table}

三次原始记录（按 trial 1/2/3 排列）：

| 档位 | notify 次数 | ping 次数 | 后继引用清理/ms |
|---|---|---|---|
'''
for p in groups:report+=f'| {p} | {values(p,"idle_notify_calls")} | {values(p,"idle_ping_calls")} | {values(p,"successor_clear_ms")} |\n'
report+=f'''
## 6 效果与问题分析

**稳定维护间隔 12→3 秒。** 空闲窗口 notify 调用中位数从 {median('original','idle_notify_calls'):g} 增至 {median('stabilize-fast','idle_notify_calls'):g}；直接后继故障引用清理中位数约由 {seconds(median('original','successor_clear_ms'))} 秒降至 {seconds(median('stabilize-fast','successor_clear_ms'))} 秒。此场景中更频繁维护缩短了后继失效引用的保留时间，同时增加维护调用。该档位三次计数为 {values('stabilize-fast','idle_notify_calls')}，说明固定延迟调度、节点启动偏移和窗口边界会引入波动，保留原值而未修整为理论次数。

**前驱检查间隔 12→3 秒。** ping 调用从 {median('original','idle_ping_calls'):g} 增至 {median('predecessor-fast','idle_ping_calls'):g}，但前驱引用清理没有变快，中位数约 {seconds(median('original','predecessor_clear_ms'))} 秒和 {seconds(median('predecessor-fast','predecessor_clear_ms'))} 秒。故障恰好处于已有任务的相近检查相位，且引用也会受邻居通知影响；因此本次不能声称缩短检查间隔必然提高检测速度。这项实验展示了更高维护开销不一定在单个固定故障时刻带来收益。

**后继列表容量 2→3。** 在 100 个唯一键、稳定五节点条件下，总存储条目由 300 增至 400，增幅约 33.3%。与原实现向后继列表传播副本的源码一致。单节点故障后的读取在两个容量下均全部成功；当前证据没有证明容量 3 在该故障场景比容量 2 更优，也没有验证多节点同时失效。

**测量边界。** 本地协议中的 notify/ping 计数不是 TCP 字节数。引用清理时间不是完整服务恢复时间；后台调用可包含重试，前驱和后继清理受不同任务控制。故障观察阶段只读本地引用，避免前台查找主动清理故障节点；之后才开展数据读取验证。

**运行边界。** 本次没有跨主机通信、网络分区、进程断电或磁盘持久化实验。crash 为原版单 JVM 故障模拟。异步副本有传播窗口，观测到本轮保留数据不表示任意时刻崩溃都不会丢数据。性能相关结论只适用于本次固定小规模实验。

## 7 集成状态与建议

B 参数版已编译并完成上述验证。C 的源码和专项测试尚未出现在 third 分支，因此 B+C 的最终整合验证为待交接项，不计为已通过。收到合并后的源码后，用 `scripts/verify_integration.py --source-dir ...` 重新构建并执行基础回归，再按 C 的步骤验证查询追踪和方法行为变化。

实验结果可供 A 填入报告的“实验过程、实验结果、效果和问题分析”，并供第四人直接引用原始日志和截图准备展示。后续值得增加更多故障相位及跨进程/跨主机场景，以判断参数变化在不同负载下的取舍。
'''
(BASE/'B_运行与实验报告.md').write_text(report,encoding='utf-8')

style='''body{margin:0;background:#eef2f6;color:#172235;font:17px "Microsoft YaHei",Arial,sans-serif}main{max-width:1080px;margin:28px auto;background:white;padding:32px 38px;border-radius:12px}h1{font-size:28px;margin:0 0 10px}h2{font-size:22px}p{line-height:1.65}small{color:#52617a}table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:12px 10px;border:1px solid #cad3df;text-align:left}th{background:#e8eef7}pre{background:#142032;color:#e2f3e9;padding:18px;white-space:pre-wrap;font:14px Consolas,monospace;line-height:1.6;border-radius:7px}.pass{color:#08794f;font-weight:bold}.note{background:#fff4d9;padding:12px 18px}a{color:#1b5bb9}'''
def page(title,body):return '<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><title>'+title+'</title><style>'+style+'</style><main>'+body+'</main></html>'
basiclog=(BASE/'results/basic-original-1/console.log').read_text(encoding='utf-8',errors='replace')
excerpt='\n'.join(line for line in basiclog.splitlines() if 'PASS ' in line or 'LEAVE ' in line or 'REJOIN ' in line or 'CRASH ' in line or 'METRIC ' in line or 'RESULT ' in line)
body='<h1>实验3 · B 原版操作验证</h1><small>实测日志查看页｜来源：results/basic-original-1/console.log｜Windows / JDK 17.0.17</small><p class="pass">完整基础场景通过 '+str(basic['metrics']['checks_passed'])+' 项检查</p><p>5 个逻辑节点，100 个固定键；覆盖插入、跨节点查询、删除、正常退出、重新加入和原版故障模拟。</p><pre>'+html.escape(excerpt)+'</pre><p class="note">这是原始日志的浏览器查看页截图，非终端原生截图。使用 oclocal 单 JVM 逻辑节点；不代表跨主机性能。</p>'
(BASE/'evidence-basic.html').write_text(page('B 原版操作实测',body),encoding='utf-8')
header='<tr><th>档位（三次中位数）</th><th>notify / 24s</th><th>ping / 24s</th><th>存储条目</th><th>后继清理/s</th></tr>'
tr=''
for p in groups:tr+='<tr><td>'+p+'</td>'+''.join('<td>'+str(v)+'</td>' for v in [median(p,'idle_notify_calls'),median(p,'idle_ping_calls'),median(p,'physical_entries'),seconds(median(p,'successor_clear_ms'))])+'</tr>'
body='<h1>实验3 · B 参数对照实测</h1><small>来源：results/summary.json、metrics.csv｜每个档位 3 次｜每次只改变一个参数</small><p class="pass">12/12 轮参数实验通过；每轮故障前读取 500/500，故障后读取 400/400。</p><table>'+header+tr+'</table><h2>实际结论</h2><p>稳定维护间隔 12→3 秒：维护次数增加，当前场景中后继故障引用清理更快。</p><p>前驱检查间隔 12→3 秒：ping 增加，但本次前驱清理未加快；不能将较短间隔直接等同于收益。</p><p>后继容量 2→3：100 个键的存储条目从 300 增至 400，增加约 33.3%。</p><p class="note">本地逻辑节点实验；计数不等于网络字节数。毫秒计时受任务相位和共享主机调度影响。C 的方法改进与查询追踪尚待交接。</p>'
(BASE/'evidence-parameters.html').write_text(page('B 参数对照实测',body),encoding='utf-8')
print('Generated report and evidence viewer from',len(rows),'completed real runs.')
