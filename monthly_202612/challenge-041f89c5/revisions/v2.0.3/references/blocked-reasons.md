# 拒绝码与措辞（feasibility-novelty-review）

本包 `run_case.py` **退出码恒为 0**，拒绝以 `result.json.status=blocked` 表达。
`reason_codes` 字典是脚本真实输出的字段（9 个码），下表其余码为自测与复算用的归类码。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `no_readable_sources`* | `--materials` 不是目录、不存在或目录内无可读文件 | `limits[0]="没有可读来源，无法产出评估结论。"`；矩阵为空；`feasibility=unknown` | `result.json:{status,limits,evidence_matrix}` |
| `case_unusable`* | `case.json` 不可读或不是 JSON 对象 | `summary="运行异常，未产出评估结论"`、`limits=["运行异常，结果不完整"]`、`uncertainty=["运行异常"]` | `result.json:{summary,limits,uncertainty}` |
| `IN_TOPIC_MATCH`* | 标题/摘要覆盖 ≥2 个问题概念词 | 纳入理由 | `screening[].reason_code` |
| `EX_YEAR_OUT_OF_WINDOW`* | 年份在检索窗口外 | 年份与窗口 | 同上 |
| `EX_EXCLUDE_TERM`* | 命中排除词 | 命中词 | 同上 |
| `EX_TYPE_MISMATCH`* | 文献类型不在范围内 | 实际类型 | 同上 |
| `EX_LANGUAGE_MISMATCH`* | 语种不在范围内 | 实际语种 | 同上 |
| `REV_YEAR_MISSING`* | 年份缺失，**不默认在窗内** | 缺失字段 | 同上 |
| `REV_WEAK_TOPIC_MATCH`* | 仅覆盖 1 个概念词 | 命中的概念词 | 同上 |
| `REV_NO_TOPIC_MATCH`* | 未命中概念词，**不直接排除** | 问题概念词表 | 同上 |
| `REV_METADATA_INCOMPLETE`* | 关键元数据缺失 | 缺失字段 | 同上 |
| `novelty_out_of_scope` | 创新判定缺 `scope` 或声称全局首创 | 该条判定原文 | `validation.checks:novelty_has_scope=false` |
| `feasibility_premise_missing` | 可行性结论非 `unknown` 却没有前提 | 结论与缺失前提 | `feasibility.premises=[]` |
| `conflict_unresolved` | 两来源结论冲突且未裁决 | 冲突来源与分歧点 | `conflicts[].unresolved=true` |
| `out_not_writable` | `--out` 无法创建 | 路径与 OS 错误 | 进程异常 |

## 措辞要求

- `blocked` 时只能写"没有可读来源，无法产出评估结论"，不得给出任何可行或创新判断。
- 创新性只在给定来源范围内判断：必须写 `scope`，**禁止**"首次""尚无人研究""领域空白"。
- `not_reported` ≠ 原文献没有做；这条必须写进 `limits`。
- 缺失问题要素写 `undefined/needs_input`，不代填。
- `partial` 必须逐条列 `uncertainty`，不得当成完成。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `scripts/run_case.py` | 0 | 恒为 0；状态看 `result.json.status`（`ok`/`partial`/`blocked`）与 stdout 的 `PASS`/`BLOCKED`/`CHECK_FAIL` |
