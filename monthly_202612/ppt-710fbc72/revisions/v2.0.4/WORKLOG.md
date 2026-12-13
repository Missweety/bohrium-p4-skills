# WORKLOG — v2.0.0（2026-12-04）

本轮目标：把"套模板"这条链路补成可独立复算的交付——契约入口七段、失败态可枚举、
验收不复用被测脚本。全部验证在 `examples/_out/` 的**合成**夹具上完成
（python-pptx 建的 16:9 模板 + 示例页、合成论文、7 页规格、2 个负例），不是官方样例。

## 改了什么

1. `SKILL.md` 从 v1.3.0 升到 v2.0.0：补 `version`，正文重排为
   触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检七段；
   保留合规规则表与文件说明作为附录；删掉"修订版处理边界"这类过程性段落，
   把其中"不宣称模板已应用"的约束并进能力边界。
2. **修真实缺陷**：`contract_field_names` / `contract_requirements` 都不认
   `{"required":[...]}` 这种最常见写法，会把 `required` 当成字段名。
   合成夹具复现：emit 输出 `limits="missing/invalid contract: required"`，
   `status` 从 `ok` 被拉到 `partial`，而 compliance 与 self_check 都是 PASS。
   修复后 `status=ok`、`limits` 为空、契约 10 项全部到位。
3. `cmd_init` 的 `case_path` 由 `abspath` 改为原样保留，运行产物不再带本机绝对路径。
4. 新增 `examples/selftest.py`：正例真实跑六步流水线（init/index/probe/fit/emit/finalize + check/selfcheck），
   29 项断言；负例 1 空规格（`slides=[]`）、负例 2 模板正文字号 14pt，
   两者都断言 `fit` 退出码非 0、`compliance.ok=false`、detail 指明具体原因。
   三件套 `run.log` / `journal.jsonl` / `result_snapshot.sha` 由 selftest 生成。
5. 新增 `eval/rubric.json`（12 条）与 `eval/metrics.py`（只读 result.json 与交付目录，
   不 import 被测脚本）：12/12 通过，退出码 0。
6. 新增 `references/blocked-reasons.md`（22 个拒绝态，含 `empty_spec`、
   `font_floor_violation`、`contrast_low`、`image_missing`、`render_unverified`、
   `base_deck_layout_mismatch` 等）与 `references/output-contract.md` 末尾的 10 条未确认项。
7. 新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、本文件。

## 为什么改

- 旧包的 `SKILL.md` 声称"三种契约形态都必须能写出 result.json，不得因字段规格对象而崩溃"，
  但实际只支持两种；`{"required":[...]}` 会被静默当成一个叫 `required` 的字段，
  结果是"每个字段都有值，但 status 是 partial，理由还是内部错误文本"，读的人无从判断。
- 旧包没有负例，也没有独立于 `template_fit.py` 的验收：`selfcheck` 与 `compliance`
  出自被测链路自身，不能自证。`eval/metrics.py` 只读产物、独立复算，才算第二双眼睛。
- 旧包的失败态散落在正文与"异常与降级"表里，没有拒绝码清单；现在每条都有 `code` 与
  detail 必须包含的内容，便于对账。

## 实测记录（合成夹具）

- 正例：`status=ok`、`slide_count=7`、`deck_outline` 7 条、`slot_map` 7 条（每页有 layout）、
  `evidence_map` 7 条覆盖 6 个非标题页、`compliance.ok=true errors=0`（font_floor + contrast 均有记录）、
  `render_log.exports=[deck.pptx, deck.pdf]` 且文件存在、`render_log.pages=7`、
  `render_log.template=template.pptx`（只留文件名）、`self_check.ok=true`、`deck.pptx` 48KB。
- 负例 1（空规格）：`fit rc=1`，`compliance.ok=false errors=1`，detail「规格没有任何页；空稿不能判合规」。
- 负例 2（模板 title/body 14pt）：`fit rc=1`，`errors=2`，detail「版式 Title and Content 的 body 字号 14 < 18 pt」，
  级别为 `error`；同时有一条 footer 未声明字号的 `warning`。
- `eval/metrics.py`：12/12。`scripts/pack.py`：见 `dist/*.manifest.json`。

## 没做的事

- 没有提交、没有打分，不声称任何官方评测结论。
- 没有用真实组织方模板、真实起始稿、真实图片跑过；这些列在 README 的「未验证」里。
- 没有改版式选择策略与视觉规范（本轮只改契约解析、失败态与验收）。
