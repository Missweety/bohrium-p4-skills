# WORKLOG — v2.0.0（2026-12-04）

本轮目标是让这个包「一条命令能跑出可复核的交付，并且失败时说清缺什么」。
所有验证都在包内 `examples/_out/` 的**合成**夹具上完成（合成论文 5 节 + 3 个目标字段 +
deck 类契约），不是官方样例。

## 改了什么

1. 契约入口补齐（`SKILL.md`）：frontmatter 升到 `version: 2.0.0`，正文重排为
   触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检七段；
   每条产物写明"哪个字段给谁看"。
2. `references/output-contract.md` 重写为产物表（产物 | 是否必需 | 字段 | 生成条件），
   并删掉实现里并不存在的 `issues` / `contract_fields` / `deliverables` 键，
   末尾列出 8 条「未经官方样例确认」的推定项。
3. 新增 `references/blocked-reasons.md`：14 个拒绝态，每个写清触发条件与
   detail 必须包含的内容。本入口恒退出 0，所以拒绝证据是 `status` 与 `uncertainty.notes`，
   这一点在文档开头就写明，避免被误读为"没报错就是成功"。
4. 新增 `eval/rubric.json`（12 条，每条含 `id`/`how`/`pass_if`）与
   `eval/metrics.py`（只读 `result.json` 与交付目录，不 import 被测脚本，全过退出 0）。
5. 新增 `examples/selftest.py`：正例真实跑 `run_case.py`（内部再跑 doc_extract、
   field_extract、lane_slides、audit_result），断言 32 项；负例 2 个
   （缺 `case.json`、无可读文档），断言 `status=failed` 与 notes 里的拒绝码。
   三件套 `run.log` / `journal.jsonl` / `result_snapshot.sha` 由 selftest 生成。
6. 新增 `templates/checklist.json`（14 项）与 `scripts/pack.py`（zip + sha256 + 资源上限核对）。
7. 新增 `README.md`（复用 / 新写 / 未验证三分）与本文件。

## 为什么改

- 旧 `SKILL.md` 只有「用途与调用方式」，没有明确的失败态与能力边界，读的人无法判断
  `partial` 到底意味着什么；旧 `output-contract.md` 写的 `issues` 等键在实现里根本不存在，
  属于"文档承诺了代码没做的事"。
- 旧包没有任何可执行的验收：`audit_result.py` 是被测链路的一部分，不能用它自己证明自己。
  `eval/metrics.py` 只读产物、独立复算，才算第二双眼睛。
- 旧包没有负例。合成夹具实测发现缺 `case.json` 与空材料目录两条降级路径都能正确
  落到 `status=failed` 并写明原因，这次把它们固化成断言。

## 实测记录（合成夹具）

- 正例：`status=success`，5 页，`slide_count=5`，`slide_evidence` 5 条，
  `deck.pptx` 41.8KB、`deck.pdf` 生成成功，`audit.pass=true`，
  字段 f2=`0.0003`、f3=`32` 均为 `reported` 且 value 逐字在 quote 内，`needs_review` 全部 false。
- 负例 1（缺 `case.json`）：`status=failed`，notes 含「case.json 缺失或不是合法 JSON」，
  `sources=[]`，契约字段以占位出现。
- 负例 2（只有 case.json + csv）：`status=failed`，notes 含 `no readable document in …`，
  并附 `materials` 原文，便于判断是材料没挂上还是格式不支持。
- `eval/metrics.py`：12/12 通过。`scripts/pack.py`：见 `dist/*.manifest.json`。

## 没做的事

- 没有提交、没有打分，不声称任何官方评测结论。
- 没有用真实论文 PDF / 组织方模板 / 起始稿跑过；这些列在 README 的「未验证」里。
- 没有改动 `lane_slides.py` 的成稿策略与视觉规范（本轮不涉及视觉质量，只涉及契约与失败态）。
