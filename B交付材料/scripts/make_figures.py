"""Produce explicitly labeled SVG excerpts from real logs; these are not screenshots."""
from pathlib import Path
import json,html,statistics
from build import BASE

fig=BASE/'figures';fig.mkdir(exist_ok=True)
rows=json.loads((BASE/'results/summary.json').read_text(encoding='utf-8'))
def svg(name,title,subtitle,lines):
    height=160+len(lines)*29
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="{height}" viewBox="0 0 1180 {height}">',
         '<rect width="100%" height="100%" fill="#f3f6fa"/>',
         '<style>text{font-family:Consolas,"Microsoft YaHei",monospace;fill:#172235}</style>',
         f'<text x="36" y="48" font-size="26" font-weight="bold">{html.escape(title)}</text>',
         f'<text x="36" y="82" font-size="15">{html.escape(subtitle)}</text>']
    for i,line in enumerate(lines):out.append(f'<text x="36" y="{128+i*29}" font-size="17">{html.escape(line)}</text>')
    out.append('</svg>');(fig/name).write_text('\n'.join(out),encoding='utf-8')

log=(BASE/'results/basic-original-1/console.log').read_text(encoding='utf-8')
lines=[s for s in log.splitlines() if 'PASS ' in s or 'RESULT ' in s]
svg('basic-log.svg','B 原版基础场景：真实日志摘录','来源 results/basic-original-1/console.log｜程序生成的摘录图，非运行窗口截图',lines)
lines=['profile                  notify/24s   ping/24s   entries   successor_clear/s']
for p in ['original','stabilize-fast','predecessor-fast','successors-3']:
    group=[r for r in rows if r['mode']=='experiment' and r['profile']==p]
    m=lambda k:statistics.median(r['metrics'][k] for r in group)
    lines.append(f'{p:24s} {m("idle_notify_calls"):>8g} {m("idle_ping_calls"):>11g} {m("physical_entries"):>9g} {m("successor_clear_ms")/1000:>16.3f}')
lines+=['','每组 3 次实测，以上为中位数。12/12 轮通过。','每轮：故障前 500/500 读取成功；故障后 400/400 读取成功。',
        '边界：oclocal 单 JVM、5 逻辑节点、100 键；不是跨主机网络性能。',
        '前驱检查频率提高后 ping 增多，但本次前驱清理没有加快。']
svg('parameter-results.svg','B 源码参数对照：真实结果表','来源 results/summary.json、metrics.csv｜数据图，非运行窗口截图',lines)
print('Generated two explicitly labeled SVG evidence figures.')
