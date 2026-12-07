# README

实验参数优化建议 skill 的交付包。一条命令 `scripts/run_case.py` 完成
契约归一化 → 材料索引 → 可行域抽取 → 候选核算与裁剪 → 成本复算 → `result.json` + 两个工件。

## 复用

- 契约归一化与落盘：`scripts/kernel.py` 的 init / index / emit / check（含契约字段与工件核对）。
- 参数域与候选核算：`scripts/param_opt.py` 的 `a–b 单位`、`≤/上限`、`≥/下限`、`步进` 解析，
  "方案 A/B/C、Plan 1/2/3"块识别，越界裁剪与推荐，成本/时长复算与五项校验。
- 规则文档：`references/param-rules.md`（参数域写法、否定词表、成本口径）。
- 示例接口：`references/example.md`（合成示例，非正式答案）。

## 新写

- `scripts/kernel.py` 的 `cmd_index` 改为记录**相对材料根目录**的路径：`evidence.json` 的 `path`
  与 `result.json` 的 `sources` 不再是本机绝对路径（合成夹具实测：修复前 `sources` 有 4 条
  本机绝对路径，修复后为 `['case.json','domains.csv','plans.md','price.md']`）。
- `scripts/kernel.py` 的 `case_path` / `draft` 不再写 `abspath`，新增 `_display_path`：
  不在当前目录下时退化为文件名。
- `examples/selftest.py`：1 正例（合成参数域 + 三版候选，A 越界 + 价格说明）+ 2 负例
  （缺 `case.json`、材料目录为空），29 项断言。
- `eval/rubric.json`（15 条）与 `eval/metrics.py`（只读 result.json 与交付目录，不 import 被测脚本）。
- `references/blocked-reasons.md`（15 个拒绝码）、`templates/checklist.json`（14 项）、
  `scripts/pack.py`、`GITHUB_URL.txt`、本 README、`WORKLOG.md`。
- `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具上跑过：

1. 平台真实 `case.json` 的 `output_contract` 形态（只实测字段名数组）。
2. 真实参数域文件的写法（`20–60 ℃`、`2000-10000 rpm`、`step 500`）与步进解析命中率。
3. 真实候选方案文本的块识别（中文"方案"、英文 `Plan`、`variant`），未在真实文档上评估。
4. 价格合同的计价方式：阶梯价、押金、税费、按批次计价均未覆盖（本包只做"次数×单价 + 时长×机时费"）。
5. `.xlsx` / `.pdf` / `.yaml` 材料路径（依赖 `openpyxl` / `pdftotext` / `pyyaml`），本轮自测只用 csv/md。
6. 响应指标口径：材料给响应模型或历史数据时的预测路径未实现（本包只给搜索与测量方案）。
7. `recommendation.plan_id` 在平台侧是否接受 `start_point`（无候选时）。
8. 大材料（>50 文件）下的抽取与成本复算耗时。

未运行过的检查一律不写"已验证"；未在官方评测中提交过，也不声称任何评测结论。
