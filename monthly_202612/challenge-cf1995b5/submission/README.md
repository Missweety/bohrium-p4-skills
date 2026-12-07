# README

实验方案生成与优化 skill 的交付包。入口分三段：`scripts/kernel.py` 管契约与落盘，
`scripts/design_checklist.py` 管六类要素/依据回溯/算术校验，`scripts/failure_chain.py` 管止损优先级。

## 复用

- 契约装配与落盘：`scripts/kernel.py` 的 init / index / emit / check，含"必交工件是否真的在交付目录"
  的逐项核对（不是只看 `case_id`/`status`）。
- 要素与算术校验：`scripts/design_checklist.py` 的六类要素、`basis` 分级、取值回溯
  （原文命中 → 数值 token 容错）、预算/工时/设备算术、版本差异、目录式措辞识别。
- 场景复核：`scripts/scenario_audit.py` 的有限域/逐版价格/设备独占预约算术。
- 成稿自审：`scripts/section_audit.py` 的章节完整性与数字绑定检查。
- 规则文档：`references/design-controls.md`（对照矩阵、依据分级、风险写法与反例）。

## 新写

- `examples/selftest.py`：1 正例（合成设备表 + 价格表 + 背景 + 5 步方案 + 三版候选，
  真实跑 init/index/design_checklist/failure_chain/emit/check）+ 2 负例（缺 `case.json`、
  只有一版候选且风险不足），31 项断言。
- `eval/rubric.json`（12 条）与 `eval/metrics.py`（只读 result.json / checklist.json 与交付目录，
  不 import 被测脚本）。
- `references/blocked-reasons.md`：26 个拒绝码，每个写明触发条件与 detail 必须包含的内容。
- `templates/checklist.json`（14 项交付前清单）。
- `scripts/pack.py`：zip + sha256 + 文件数/单文件/总量核对。
- `scripts/kernel.py` 的 `case_path` / `draft` 不再写 `abspath`，运行产物里不出现本机绝对路径。
- `references/output-contract.md` 末尾补「以下字段未经官方样例确认」10 条。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具上跑过：

1. 平台真实 `case.json` 的 `output_contract` 形态（本包对象/数组两种都兼容，只实测对象）。
2. 真实工作单里 `execution-contract*` / `interface-example*` 的字段名与单位约定。
3. 真实设备手册与价格表的取值回溯命中率（合成材料里参数都是可命中的写法）。
4. 真实既有方案多版的修订轨迹要求（本包只做了"按计划生成三版"的路径）。
5. `scenario_audit.py` 与 `section_audit.py` 在真实场景 JSON / 长正文上的表现（本轮未纳入自测）。
6. 功效计算（statsmodels）路径：本轮样本量用 `assumed`，`basis=power` 分支未实跑。
7. 涉及人/动物样本时的伦理确认路径，只做了规则级检查（材料含伦理词 → 必须有伦理确认项）。
8. 评价方是否接受 `plan` 的嵌套结构；本包同时给 `plan.md` 作为主读件。
9. 大材料（>1MB 文本）下 corpus 拼接与校验耗时。

未运行过的检查一律不写"已验证"；未在官方评测中提交过，也不声称任何评测结论。
