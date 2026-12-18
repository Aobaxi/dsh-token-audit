# dsh-token-audit

按小时汇总 DeepSeek Harness 的本地会话，在终端查看用量最高的会话和估算费用。

```bash
python collect.py
python report.py --hours 1
```

```
window=last 1h  hours=2  price=by usage hour
--- top sessions
  session-9f3a                          1060000 (reqs=120 ) 修一下登录页的报错
--- sessions: 1 files  reqs=120  hit=900000  miss=120000  out=40000  total=1060000
--- fishpond: 0 rounds  0 tokens
=== GRAND: 1060000 (1.06 M)  est_cost=0.60 CNY  cache_hit=84.9%
```

`collect.py` 从 DSH 的 `*.jsonl.zstd` 会话日志提取用量，`report.py` 再按时间窗口读取缓存，按词元总量列出会话。

只用 Python 标准库加 7-Zip，不联网，数据不出本机。

## 怎么跑

```bash
python collect.py                  # 先全量扫一次，十几秒
python report.py --hours 1         # 最近一小时
python report.py --day 2026-11-29  # 某一天
python report.py --all --top 20    # 全部，列前 20 个会话
python hourly.py 30                # 最近 30 分钟，不建缓存
```

`collect.py` 按文件大小和修改时间做增量检查，只复用已确认解压成功的缓存。旧缓存没有这个标记，升级后会重新扫描一次。

若 7-Zip 解压失败，`collect.py` 会列出失败的文件并退出 `1`。缓存只保留成功的文件，`summary.json` 中的 `files_failed` 大于零时，统计不完整，`report.py` 会暂停出报表。修好日志或解压工具后重新运行 `collect.py`，即使文件未变也会重试。实时扫描 `hourly.py` 遇到解压失败也会退出 `1`。

想让它定时报，扔进计划任务就行：

```bash
python collect.py && python report.py --hours 6
```

## 它会写三个文件

`session-cache.json` 记每个会话的 reqs / in / cache / out / total，按天按小时分桶。

`summary.json` 保存全量统计。分时报告读取的是 `session-cache.json`。

`labels.json` 存会话 id 对应的人类标签——取首条用户消息，截到 26 字。看到「session-9f3a」和「修一下登录页的报错」的差别你就知道为什么了。

## 配置

| 环境变量 | 作用 | 默认 |
| --- | --- | --- |
| `DSH_HOME` | DSH 主目录 | `~/.dsh` |
| `DSH_EXEC_HOME` | 执行宿主目录 | `<DSH_HOME>-exec` |
| `SEVEN_ZIP` | 7-Zip 可执行文件 | PATH 里的 `7z`，找不到就用 `C:\Program Files\7-Zip\7z.exe` |

另有两个可选源，文件在才算，不在就跳过：`<DSH_HOME>/bili-duty/usage-log.jsonl`（独立 headless 进程的用量）、`<DSH_HOME>/.dshw-usage.json`（每日花费账本）。

## 价格怎么算的

`report.py` 里两行常量，单位是「元 / 百万 token」，顺序是（缓存命中、未命中、输出）：

```python
VALLEY = (0.02, 1.0, 4.0)
PEAK   = (0.04, 2.0, 8.0)
```

这两组数值仅作示例。`price_for()` 按用量所属的本地时间取价，工作日 09:00 至 24:00 用峰价，其他时间用谷价。请按实际服务价格调整。

## 读报告时要注意

- `--hours` 统计相交的整小时，不能精确到分钟。每个文件的输入、输出、命中和请求数按该时段占文件总用量的比例分摊。没有时间戳的记录不计入分时报告。
- 同一会话下的多个日志文件一起计入排名。额外来源 fishpond 计入 GRAND 的词元总量，估算费用只计算主会话。`cache_hit` 表示缓存命中量占会话总词元的比例。
- `labels.json` 可能含对话开头。报告和缓存请留在本地，服务商账单以实际扣费为准。

运行 `python -m unittest -v` 可用临时数据复测解压失败与重试、跨峰谷计价和多个文件归入同一会话。

## License

MIT
