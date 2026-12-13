# README

学术 PPT 生成与编辑 skill 的交付包。入口是 `scripts/run_case.py`，一条命令产出
`result.json` + 页级证据 + 可编辑演示稿 + 渲染件，并自带独立复核进程。

## 复用

- 版式与文档抽取层：`scripts/doc_extract.py`、`scripts/pdf_text_fallback.py` 直接沿用，
  按 PDF → TeX → DOCX → 纯文本顺序取文本层，编码按 utf-8-sig → utf-8 → gb18030 → big5 → latin-1 依次尝试。
- 契约装配：`scripts/contract_map.py` 的 `contract_fields` / `slot_of` / `build_result` /
  `empty_result` / `finalize_result` 沿用，保证任何路径都不缺键。
- 字段抽取：`scripts/field_extract.py` 的概念词典 + `resources/field_lexicon.json` 沿用，
  只改裁决收口（见下）。
- 演示稿编排：`scripts/lane_slides.py`（约 1700 行）沿用页级成稿、证据映射与导出逻辑。
- 复核：`scripts/audit_result.py` 作为独立子进程沿用，报告写进 `work/audit.json`。

## 新写

- `scripts/run_case.py` 的 deck 分支：识别契约里的 slide/deck/render/deliverables 槽位或模板/起始稿，
  真实调用 `lane_slides.py` 并合并页级结果；导出降级项进 `uncertainty.unresolved`，
  `status` 随之为 `partial`（此前是字段齐备就报 `success`）。
- `scripts/contract_map.py` 的 `slot_of` 改为整词匹配 + 多词别名取最佳，
  修掉 `slide_evidence`/`slide_count`/`page_evidence_map` 被子串 `"id"` 命中成 `case_id` 的问题。
- `scripts/run_case.py` 的字段裁决：`normalize_field_rows` 校验 `value` 逐字在同一行 `quote` 中，
  `decide_rows` 把 `needs_review` 清零并从锚点引文逐字截取取值，截不到就降级
  `not_reported`/`extraction_failed`（不填 0、不推测）。
- 编码探测（utf-8-sig/utf-8/gb18030/big5/latin-1）与结果里的编码标注。
- 本轮新增的交付件：`eval/rubric.json`、`eval/metrics.py`、`examples/selftest.py`、
  `references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`、本 README、`WORKLOG.md`。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具上跑过：

1. 平台真实 `case.json` 的 `output_contract` 结构（只实测 `{"required":[...]}` 一种写法）。
2. 契约是否真的会要求 `deliverables` / `issues` / `contract_fields` 三个键；本包不写它们。
3. 真实论文 PDF 的版面（双栏、跨页表、多图并排）在 `doc_extract` 上的还原质量。
4. 组织方真实模板 pptx 的版式命名与占位符形状能否被 python-pptx 继承。
5. `soffice` 在评测机上的可用性与字体，PDF/预览是否与本地一致。
6. 平台对 `sources[].locator` 格式、`uncertainty` 类型（对象 vs 数组）的具体要求。
7. `status` 是否还有 `ok`/`blocked` 等其它合法取值。
8. 真实案例的字段表规模（本包只测了 3 个字段），以及大文档下的抽取耗时。
9. 扫描件/加密 PDF 的降级路径只做了代码级判断，未用真实扫描件跑过。

未运行过的检查一律不写成"已验证"；未在官方评测中提交过，也不声称任何评测结论。
