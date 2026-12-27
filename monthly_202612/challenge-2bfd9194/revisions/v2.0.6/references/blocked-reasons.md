# 拒绝码与措辞（research-library-archive）

`status=blocked` 时必须写 `result.json.limits` 与 `failures`。本包入口不输出 `reason.code`
字段；下表第一列是 `examples/selftest.py` 依据「退出码 + `result.json.status` + `limits` 文本」
判定的归类码，`eval/metrics.py` 与人工复核使用同一口径。**这是本包自定的归类，不是平台字段。**

| code | 触发条件 | detail / limits 必须包含什么 | 可观测证据 |
|-|-|-|-|
| `case_missing_or_unparsable` | `case.json` 不存在，或顶层不是合法 JSON 对象 | 缺哪个路径；`kernel.py init` 的退出码 | `limits` 含 `kernel.py exited`，`status=blocked` |
| `materials_missing_or_empty` | `case.json` 的 `materials/files/inputs/...` 指向的路径都不存在，或目录内没有任何常规文件 | 实际尝试过的路径、扫描到的文件数（应为 0） | `limits` 含 `scan_library.py exited 2`，`inventory.counts.scanned=0` |
| `output_not_writable` | `--out` 目录无法创建或不可写 | 目标路径与 OS 错误原文 | 进程非 0 退出且无 `result.json` |
| `copy_verification_failed` | 复制后哈希不等于源哈希 | 哪个 `dest`、期望哈希、实际哈希 | `result.json:library[].verified=false`，`status=partial` |
| `destination_conflict` | 目标已存在且内容不同，或计划内同名冲突 | 冲突目标名与 `__conflictN` 实际落点 | `manifest.csv` 的 `__conflict` 行 + `operations.jsonl.reason=dest_hash_mismatch` |
| `source_mutated` | 索引后源文件被改动（哈希不再匹配快照） | 哪个源路径、快照哈希、当前哈希 | `checks.metrics.sources_untouched=false` |
| `metadata_provenance_missing` | 非空元数据字段没有 `field_sources` 记录 | 哪个 `dest` 的哪个字段 | `checks.metrics.metadata_provenance=false` |
| `rollback_incomplete` | 已入库文件未被 `rollback.sh` 覆盖 | 未覆盖的 `dest` 列表 | `checks.metrics.rollback_covers_ingested=false` |
| `evidence_insufficient` | 版本关系只能靠文件名/mtime 猜，或元数据来源相互冲突 | 是哪个 stem、依据为何不足 | `version_relations.chains[].basis=insufficient_evidence`、`uncertainty[]` |

## 措辞要求

- 引用 `limits` 原文，不概括成"运行失败"。
- 明确写出"未生成 library/"：`blocked` 时不得留下部分入库目录让人误以为已完成。
- 给出可执行的下一步：补 `case.json`、把 `materials` 指向真实目录、或先修 `output_contract`。
- 不得把 `partial` 写成 `ok`；`checks.metrics` 任一 false 时 `status` 必须是 `partial`。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `scripts/run_case.py` | 0 | 管线跑完且 `kernel.py check` PASS |
| `scripts/run_case.py` | 1 | 中途停止（`status=blocked` 或 `partial`），`result.json` 已写出 |
| `scripts/scan_library.py` | 2 | 一个文件都没扫到（材料缺失或全不可读） |
| `scripts/kernel.py init` | 1 | 找不到 / 读不了 `case.json` |
| `scripts/catalog.py` | 0 | 即使失败也写结果文件并把 `status` 置为 `failed`/`partial` |
