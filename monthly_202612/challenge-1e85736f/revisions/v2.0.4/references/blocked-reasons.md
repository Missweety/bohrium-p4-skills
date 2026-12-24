# 拒绝码与措辞（最新文献发现与追踪）

`scripts/increment_audit.py` 用异常退出表达拒绝；`kernel.py` 用 `status=blocked/refused`。
下表把两处信号映射成稳定拒绝码，`examples/selftest.py` 按这张表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `records_unreadable` | `--records` 任一文件不存在或无法按 JSONL 读取 | `No such file or directory: <路径>`；写明是哪个文件、第几行 |
| `window_missing` | `config.window.start` 或 `config.window.end` 为空 | `config.window.start/end required (YYYY-MM-DD, left-closed right-open)` |
| `config_unparsable` | 配置文件不是合法 JSON | 解析错误原文与文件路径 |
| `snapshot_unparsable` | 上一窗快照不是合法 JSON | 同上；不得把坏快照当"无基线"静默继续 |
| `no_baseline_refused` | 题面要求"新增"，但没有任何快照/水位 | 写明"无基线只能报 first_seen，不能称新增" |
| `network_refused` | 要求真实定时抓取或联网轮询 | 写明本 Skill 离线、只产出配置与单窗结果 |
| `empty_corpus` | 语料为空且无任何记录 | 已扫描的路径；不产出空"新增清单" |

## 措辞要求

- 引用 stderr 原文，不概括成"配置有问题"。
- 明确写出未生成哪些产物（`window_report.json`、`increment.jsonl`、`snapshot_next.json`）。
- 区分"没有新增"（窗口正常、增量为 0）与"无法判定"（缺窗口/缺记录/坏快照）。
- 不得在拒绝后手工补一份增量清单，也不得把 `first_seen` 写成"新增"。
