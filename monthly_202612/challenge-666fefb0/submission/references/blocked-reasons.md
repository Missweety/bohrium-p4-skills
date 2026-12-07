# 拒绝码与措辞（research-library-organizer）

`validate-plan` 与 `apply` 会给出结构化错误码；`report`/`check` 只给 `problems` 文本。
下表是本包全部可出现码、触发条件与必须写明的信息。第一列中有 `*` 的，是脚本输出里的
官方字段（`errors[].code`）；其余为本包依证据归类的码（见"归类规则"）。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `source_missing`* | `plan.files[].source` 在 inventory 里不存在 | 具体源相对路径与目标路径 | `validate-plan` JSON `errors[].code` |
| `source_unreadable`* | 源文件存在但不可读（权限/IO） | 路径与 OS 错误 | 同上 |
| `source_symlink`* | 计划里把符号链接当源 | 路径与真实目标 | 同上 |
| `duplicate_target`* | 两个计划项指向同一 `target` | 冲突的两个 source 与同一 target | 同上 |
| `target_conflict`* | 目标已存在且内容不同 | 目标路径、已有哈希、计划哈希 | 同上 |
| `target_invalid`* | `target` 为绝对路径、含 `..`、命中保留名 | 原始 target 与拒绝原因 | 同上 |
| `evidence_missing`* | 计划项缺 `evidence` | 哪个 source | 同上 |
| `reason_missing`* | 计划项缺 `reason` | 哪个 source | 同上 |
| `not_in_plan` | 已盘点文件没有任何计划项 | 文件名与 `unplanned` 计数 | `result.json:skipped[]`、`index.json:coverage` |
| `interrupted_partial`* | 目标存在残缺文件且无操作记录 | 目标路径与建议动作（删除或改名） | `apply` 输出 |
| `plan_validation_failed` | `apply` 严格模式遇到任何计划错误 | 首个错误原文 + "nothing was written" | `apply` stderr |
| `contract_missing_or_unparseable` | `report` 读不到 `output_contract` | 用了哪个回退契约，`status` 已降为 `partial` | `result.json:field_notes._contract` |
| `encoding_fallback` | 文本按非 UTF-8 回退解码 | 文件路径、实际编码、置信度 | `result.json:uncertainty[]` |
| `no_text_layer` / `not_a_pdf` / `encrypted` | PDF 无文本层 / 非 PDF / 加密 | 文件路径与 `pdf_status` | `index.json:files[].pdf_status` |
| `unanswered_query` | 检索无命中 | 问题原文、尝试过的词、覆盖文件数 | `result.json:unanswered[]` |

## 归类规则（非官方字段的码）

`scripts/library.py apply` 的输出是纯文本，没有 `code` 字段。`examples/selftest.py` 用下面的
确定性规则判定，并把判定结果与 `references/blocked-reasons.md` 对照：

- 退出码非 0 且输出含 `plan validation failed` → `plan_validation_failed`
- `validate-plan` 退出 1 → 取 `errors[0].code`（官方字段）
- `check` 退出 1 → 取 `problems[0]` 原文，不做二次归类

## 措辞要求

- 引用错误原文，不概括成"计划有问题"。
- 明确写出"没有写入任何文件"（`apply` 严格模式）或"哪些项被跳过"（`--allow-partial`）。
- `status=partial` 时必须说明是哪一类降级：未计划文件、不可读文件、未映射契约字段、未答问题。
- 不得把 `partial` 写成 `ok`；不得在 `result.json` 里写未实际执行的动作。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `inventory` | 0 | 盘点完成并写出 `inventory.json` |
| `validate-plan` | 0 / 1 | 计划通过 / 有计划错误（`errors[]` 非空） |
| `apply` | 0 / 1 | 复制完成 / 严格模式下拒绝且未写任何文件 |
| `dupes` / `search` / `report` | 0 | 写出 `relations.json` / `queries.json` / `result.json` |
| `check` | 0 / 1 | 契约与磁盘一致 / 有 `problems[]` |
