# dsh-token-audit

看看 DeepSeek Harness 这钱花哪了。

```bash
python report.py --hours 1
```

```
window=last 1h  hours=2  price=(0.04, 2.0, 8.0) (hit/miss/out per M)
--- top sessions
  session-9f3a                          1234567 (reqs=42  ) 修一下登录页的报错
--- sessions: 3 files  reqs=120  hit=900000  miss=120000  out=40000  total=1060000
=== GRAND: 1060000 (1.06 M)  est_cost=0.42 CNY  cache_hit=84.9%
```

它读的是 DSH 的会话日志（`*.jsonl.zstd`），每条 assistant 消息带的 `usage` 都在里面。七个文件也好七十个也好，扫完告诉你哪个会话最贵、哪一小时最贵。

只用 Python 标准库加 7-Zip，不联网，数据不出本机。

## 怎么跑

```bash
python collect.py                  # 先全量扫一次，十几秒
python report.py --hours 1         # 最近一小时
python report.py --day 2026-11-29  # 某一天
python report.py --all --top 20    # 全部，列前 20 个会话
python hourly.py 30                # 最近 30 分钟，不建缓存
```

`collect.py` 跑过一次之后就按 `size + mtime` 增量，没变的文件直接跳过，所以随手多跑几次也不心疼。

想让它定时报，扔进计划任务就行：

```bash
python collect.py && python report.py --hours 6
```

## 它会写三个文件

`session-cache.json` 记每个会话的 reqs / in / cache / out / total，按天按小时分桶。

`summary.json` 是总计，也是报告的数据源。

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

默认按 DeepSeek 的峰谷价填，换模型改这两行。`price_for()` 按「工作日 9 点到 24 点算峰价、其余算谷价」去取。

## 不准的地方

会话日志是拿 7-Zip 的 `e -so` 流式解压的，Windows 上快。Linux/macOS 换成 `zstd -dc`，改 `SEVEN` 那行。

`report.py --all` 会漏掉极少数没有时间戳的旧文件，大概 2%。

花费是「价格表 × token 量」算出来的，不是账单——真实扣费以服务商后台为准。我拿它做过一次对账，差在几毛以内，但别拿它当发票。

## License

MIT
