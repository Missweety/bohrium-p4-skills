# 拒绝码与措辞（文献筛选与智能排序）

入口 `scripts/run_case.py` 不写 `reason.code`；它把结论写在 `result.json.summary` / `limits`。
下表把 `summary` 原文映射成稳定拒绝码，`examples/selftest.py` 按这张表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_missing` | `--case` 指向的文件不存在，且默认路径也找不到 | `summary=case.json 缺失或不可读`；写明实际检查过的路径 |
| `case_unparsable` | case.json 不是合法 JSON 或顶层不是对象 | 解析错误原文与文件路径 |
| `corpus_empty` | 材料目录中没有可解析的候选记录（无 CSV/TSV/JSON/JSONL 或全部行缺标题） | `summary=候选集为空或不可读`；列出已扫描目录与不可读文件 |
| `corpus_unreadable` | 材料文件存在但全部读取失败（编码/权限/坏文件） | 逐个文件的错误摘要；不得用 0 条当"无相关文献" |
| `rank_failed` | `scripts/rank.py` 非 0 退出或未产出 `draft.json` | `summary=筛选脚本未能产出 draft`；附 rank.py 的 stderr 摘要 |
| `output_unwritable` | 输出目录无法创建 | 目录路径与 OS 错误 |

## 措辞要求

- 引用 `summary` / `limits` 原文，不概括成"输入有问题"。
- 明确写出未生成哪些产物（`ranked_candidates.csv`、`screening_report.md`）。
- 给出可执行的下一步：补 `case.json`、补候选集导出、或修正材料编码。
- 不得在 blocked 后手工补一个排序结果；不得把 0 条候选写成"没有相关文献"。
