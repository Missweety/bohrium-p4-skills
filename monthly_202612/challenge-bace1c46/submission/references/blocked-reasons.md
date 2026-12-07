# 拒绝码与措辞（文献研究质量评价）

`scripts/quality_appraise.py` 用退出码 + `result.json` 表达结论：
`0=ok`、`1=blocked/输入无效`、`2=partial`。下表把信号映射成稳定拒绝码，
`examples/selftest.py` 按表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `appraisal_rows_missing` | `--input` 中没有 .csv/.tsv/.json/.jsonl 评级表 | `blocked: <目录>: no .csv/.tsv/.json/.jsonl appraisal file found` |
| `explicit_file_missing` | `--rows` / `--overrides` 指向的文件不存在 | `error: [Errno 2] No such file or directory: <路径>` |
| `design_unrecognized` | `design` 无法映射到 rct/observational/diagnostic/systematic_review | 原始 design 值与行号；该研究标 `design_valid=false`，不猜域 |
| `judgement_invalid` | 等级不在 low/some_concerns/high/unclear | 原值、行号、允许集合；该行不进汇总 |
| `evidence_missing` | 缺 evidence_file / evidence_locator / quote，或 quote 在原文中找不到 | 文件名、定位符、缺失项；`evidence_ok=false` |
| `domain_not_applicable` | 给了该设计不适用的域 | 域名单与该设计适用域；写入 issues，不强行计入 |
| `override_without_reason` | `study_id` 有 overall 覆盖但 reason 为空 | 研究编号；覆盖被拒绝并降级为 `status=partial` |
| `unclear_must_not_be_low` | 把 unclear 当 low 处理 | 明确写出"证据不足不等于低风险" |

## 措辞要求

- 引用 `issues.csv` / `limits` 原文，不概括成"数据有问题"。
- 明确写出未生成哪些产物（`appraisal.csv`、`report.md`、`result.json`）。
- 区分"未报告（unclear）"与"低风险（low）"，这是本任务的核心红线。
- 不得在无原文时给等级；不得把两个 reviewer 的分歧合并成一个"平均等级"。
