# DSH Token 账房

![Language](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![CI](https://github.com/Aobaxi/dsh-token-audit/actions/workflows/ci.yml/badge.svg)
![Status](https://img.shields.io/badge/status-active-brightgreen)

扫一遍 DeepSeek Harness（DSH）的会话日志，算清楚 **token 花在哪了**：每个会话、每天、每小时。全量扫一次十几秒，之后按 `size + mtime` 增量，秒级出结果。

纯 Python 标准库 + 7-Zip，不联网、不上传任何东西。

## 为什么需要它

DSH 的会话日志是 `*.jsonl.zstd`，每条 assistant 消息都带 `usage`。但日志散在一堆文件里、压缩着、还跨两个 home 目录。想回答「今天这 5 块钱花哪了」，靠手翻是翻不出来的。

这个工具做三件事：

1. `collect.py` — 增量扫全部会话，落 `session-cache.json` + `summary.json`
2. `report.py` — 按时间窗口出报告（最近 N 小时 / 某一天 / 全部），带估算花费
3. `hourly.py` — 不建缓存，直接看最近 N 分钟谁在烧 token

## 用法

```bash
# 1. 全量扫一次（之后增量）
python collect.py

# 2. 看最近 1 小时
python report.py --hours 1

# 3. 看某一天
python report.py --day 2026-11-29

# 4. 看全部 + top 20 会话
python report.py --all --top 20

# 5. 最近 30 分钟（不建缓存）
python hourly.py 30
```

## 输出

`report.py` 打的是这样一份摘要：

```
window=last 1h  hours=2  price=(0.04, 2.0, 8.0) (hit/miss/out per M)
--- top sessions
  session-xxxx                           1234567 (reqs=42  ) 修一下登录页的报错
--- sessions: 3 files  reqs=120  hit=900000  miss=120000  out=40000  total=1060000
=== GRAND: 1060000 (1.06 M)  est_cost=0.42 CNY  cache_hit=84.9%
```

- `session-cache.json`：每个会话文件的 reqs / in / cache / out / total / 按天 / 按小时
- `summary.json`：总计、按天、按小时桶、花费
- `labels.json`：会话 id → 首条用户消息（最多 26 字），首次生成后复用

## 配置

| 环境变量 | 作用 | 默认 |
| --- | --- | --- |
| `DSH_HOME` | DSH 主目录 | `~/.dsh` |
| `DSH_EXEC_HOME` | 执行宿主目录 | `<DSH_HOME>-exec` |
| `SEVEN_ZIP` | 7-Zip 可执行文件 | PATH 里的 `7z`，否则 `C:\Program Files\7-Zip\7z.exe` |

可选数据源（存在才算，不存在自动跳过）：

- `<DSH_HOME>/bili-duty/usage-log.jsonl` — 独立 headless 进程的用量
- `<DSH_HOME>/.dshw-usage.json` — 每日花费账本

## 计价

`report.py` 里的 `VALLEY` / `PEAK` 是**元/百万 token** 的 `(缓存命中, 未命中, 输出)` 三档，默认按 DeepSeek 峰谷价写死。换模型改这两行就行：

```python
VALLEY = (0.02, 1.0, 4.0)
PEAK   = (0.04, 2.0, 8.0)
```

`price_for()` 按「工作日 9–24 点峰价、其余谷价」取。

## 已知限制

- 会话日志用 7-Zip 的 `e -so` 流式解压，Windows 上比较快；Linux/macOS 换 `zstd -dc` 即可（改 `SEVEN` 那行）。
- `report.py --all` 会漏掉极少数没有时间戳的旧文件（约 2%）。
- 估算花费是「按价格表 × token 量」，不是账单；真实扣费以服务商为准。

## License

MIT
