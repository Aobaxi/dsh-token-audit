# DSH Token 账房

![Language](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![CI](https://github.com/Aobaxi/dsh-token-audit/actions/workflows/ci.yml/badge.svg)

扫一遍 DeepSeek Harness 的会话日志，看看 token 到底花在哪儿了——按会话、按天、按小时。第一次全量扫十几秒，之后按 `size + mtime` 增量，秒级出结果。

只用 Python 标准库加 7-Zip，不联网，数据不出本机。

## 做这个的原因

DSH 的会话日志是 `*.jsonl.zstd`，每条 assistant 消息都带 `usage`。问题是它们散在一堆文件里，压着，还分成两个 home 目录。想回答一句「今天这五块钱花哪了」，靠手翻根本翻不出来。

所以拆成三个脚本：

- `collect.py` 增量扫全部会话，落 `session-cache.json` 和 `summary.json`
- `report.py` 按时间窗口出报告（最近 N 小时 / 某一天 / 全部），带估算花费
- `hourly.py` 不建缓存，直接看最近 N 分钟谁在烧 token

## 用法

```bash
python collect.py                  # 全量扫一次，之后自动增量
python report.py --hours 1         # 最近一小时
python report.py --day 2026-11-29  # 某一天
python report.py --all --top 20    # 全部，列前 20 个会话
python hourly.py 30                # 最近 30 分钟，不建缓存
```

## 输出

`report.py` 大概长这样：

```
window=last 1h  hours=2  price=(0.04, 2.0, 8.0) (hit/miss/out per M)
--- top sessions
  session-xxxx                           1234567 (reqs=42  ) 修一下登录页的报错
--- sessions: 3 files  reqs=120  hit=900000  miss=120000  out=40000  total=1060000
=== GRAND: 1060000 (1.06 M)  est_cost=0.42 CNY  cache_hit=84.9%
```

除了屏幕上的摘要，还会写三个文件：

- `session-cache.json`：每个会话的 reqs / in / cache / out / total，按天、按小时分桶
- `summary.json`：总计、按天、按小时、花费
- `labels.json`：会话 id 对应的首条用户消息（截到 26 字），第一次生成后一直复用

## 配置

| 环境变量 | 作用 | 默认 |
| --- | --- | --- |
| `DSH_HOME` | DSH 主目录 | `~/.dsh` |
| `DSH_EXEC_HOME` | 执行宿主目录 | `<DSH_HOME>-exec` |
| `SEVEN_ZIP` | 7-Zip 可执行文件 | PATH 里的 `7z`，找不到就用 `C:\Program Files\7-Zip\7z.exe` |

另外有两个可选数据源，文件在才算，不在就跳过：

- `<DSH_HOME>/bili-duty/usage-log.jsonl`：独立 headless 进程的用量
- `<DSH_HOME>/.dshw-usage.json`：每日花费账本

## 计价

`report.py` 里的 `VALLEY` / `PEAK` 是三个数，单位「元 / 百万 token」，顺序是（缓存命中、未命中、输出）。默认按 DeepSeek 的峰谷价填：

```python
VALLEY = (0.02, 1.0, 4.0)
PEAK   = (0.04, 2.0, 8.0)
```

换模型就改这两行。`price_for()` 按「工作日 9 点到 24 点算峰价，其余算谷价」去取。

## 限制

会话日志是用 7-Zip 的 `e -so` 流式解压的，Windows 上比较快。Linux/macOS 换成 `zstd -dc` 就行，改 `SEVEN` 那一行。

`report.py --all` 会漏掉极少数没有时间戳的旧文件，大概 2%。

估算花费是「价格表 × token 量」算出来的，不是账单。真实扣费以服务商后台为准。

## License

MIT
