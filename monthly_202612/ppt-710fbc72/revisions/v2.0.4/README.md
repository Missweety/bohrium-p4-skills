# README

学术 PPT 模板与格式适配 skill 的交付包。入口分两段：`scripts/kernel.py` 管契约与落盘，
`scripts/template_fit.py` 管模板画像（probe）、槽位映射与合规检查（fit）、收尾（finalize/selfcheck）。

## 复用

- OOXML 解析：`scripts/template_fit.py` 的 probe 直接解 zip + `ppt/slideLayouts/**/*.xml`
  与 `ppt/theme/**`，不依赖 python-pptx，`.json` 模板走同一套规范化。
- 规格与渲染：`scripts/spec_io.py` 的别名容错（`slides`/`pages`/`deck_outline`…）、
  `normalize_spec`、Marp/Markdown 与讲稿渲染、按模板版式构建 pptx、`pptx_min.py` 标准库兜底。
- 契约装配：`scripts/kernel.py` 的 `contract_field_names` / `contract_requirements` /
  emit 的路径校验（拒绝绝对路径、`..`、symlink 逃逸）与 `check` 子命令。
- 引文核验：`scripts/quote_check.py`；评分维度到检查项的映射：`references/quality-rubric.md`。

## 新写

- `scripts/kernel.py:contract_field_names` / `contract_requirements` 补上
  `{"required":[...]}` 契约形态。此前该形态会被当成"字段名就叫 required"，
  emit 输出 `limits="missing/invalid contract: required"` 并把 `status` 从 `ok` 拉到 `partial`
  （合成夹具实测复现后修复）。
- `scripts/kernel.py:cmd_init` 的 `case_path` 不再写 `abspath`，改为原样保留传入路径，
  避免运行产物里泄漏本机绝对路径。
- 本轮新增：`examples/selftest.py`（1 正例 + 2 负例，29 项断言）、`eval/rubric.json`、
  `eval/metrics.py`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、本 README、`WORKLOG.md`。
- `references/output-contract.md` 末尾补「以下字段未经官方样例确认」10 条。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具（python-pptx 建的 16:9 模板、
合成论文、7 页规格）上跑过：

1. 平台真实 `case.json` 的 `output_contract` 形态；只实测过 `{"required":[...]}` 与数组两种。
2. 组织方真实模板 pptx 的版式命名、占位符 idx 与主题 clrMap 能否被 probe 正确解析。
3. 真实模板里 `caption` / `footer` 是否有独立占位符；无时本包用文本框补齐，未在真机核对观感。
4. `soffice` 在评测机上的可用性与字体，`deck.pdf` 是否与本地渲染一致。
5. 起始稿（`--base-deck`）与目标模板同源时的复用效果，仅做了代码路径检查。
6. 跨母版迁移：本包明确不支持，只返回未生成并注明原因。
7. 图表插入：`visual.path` 指向真实图片时的等比缩放与占位；只测过无图场景。
8. 大文档/大模板（>50 版式、>100 页）下的耗时，未做压力测试。
9. 扫描件 PDF 的版面抽取质量（本包只处理文本层，扫描件应走人工或其它包）。

未运行过的检查一律不写"已验证"；未在官方评测中提交过，也不声称任何评测结论。
