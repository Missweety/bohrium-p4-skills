# README

实验方案可行性评估 skill 的交付包。一条命令 `scripts/run_case.py` 完成
契约归一化 → 材料索引 → 逐条对表 → 结论与放行条件 → `result.json` + 两个工件。

## 复用

- 契约归一化与落盘：`scripts/kernel.py` 的 init / index / emit / check，含契约字段与必交工件的逐项核对。
- 逐条对表：`scripts/feasibility_audit.py` 的类目词表（设备/材料/样本/伦理/安全/时间/预算/参数/人员）、
  否定词判定（缺货/停机/未到/过期/未批）、量值上限比较、四档结论与 `conditions` 汇总。
- 类目与判定口径：`references/feasibility-rules.md`。
- 示例接口：`references/example.md`（合成示例，非正式答案）。

## 新写

- `scripts/kernel.py` 的 `cmd_index` 改为记录**相对材料根目录**的路径：`evidence.json` 的 `path`
  与 `result.json` 的 `sources` 不再是本机绝对路径（合成夹具实测：修复前 `sources` 有 4 条
  本机绝对路径，修复后为 `['case.json','equipment.csv','materials.csv','plan.md']`）。
- `scripts/kernel.py` 的 `case_path` / `draft` 不再写 `abspath`，并新增 `_display_path`：
  不在当前目录下时退化为文件名，运行产物里不出现本机路径。
- `scripts/feasibility_audit.py` 的伦理条目补方案定位：此前 `plan_file=""`、`plan_line=0`，
  违反"每条结论必须回指方案行"的承诺；现在取方案里第一处涉及人/动物样本的行。
- `examples/selftest.py`：1 正例（合成方案含 12000 rpm 超上限、患者样本、零库存耗材 + 资源清单）
  + 2 负例（缺 `case.json`、材料目录为空），27 项断言。
- `eval/rubric.json`（15 条）与 `eval/metrics.py`（只读 result.json 与交付目录，不 import 被测脚本）。
- `references/blocked-reasons.md`（15 个拒绝码）、`templates/checklist.json`（14 项）、
  `scripts/pack.py`、本 README、`WORKLOG.md`。
- `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具上跑过：

1. 平台真实 `case.json` 的 `output_contract` 形态（只实测字段名数组）。
2. 真实方案（docx/pdf）的章节与行号定位是否与平台期望的 locator 一致。
3. 真实设备清单里的单位写法（`rpm`、`℃`、`h`）与量值上限的匹配率；跨单位场景本包不换算。
4. 术语表未覆盖的专有型号：只做了拉丁词 + 数字模式匹配，未在真实型号库上评估漏检率。
5. `.xlsx` / `.pdf` 材料路径（依赖 `openpyxl` / `pdftotext`），本轮自测只用了 md/csv。
6. `verdict` 四档在平台侧是否有其它合法值（如 `partially_feasible`）。
7. `findings` 与 `blockers` 的重叠是否会被判重复扣分。
8. 大材料（>50 文件、>1MB）下的索引与对表耗时。

未运行过的检查一律不写"已验证"；未在官方评测中提交过，也不声称任何评测结论。

## 本轮可复核迭代（2.0.3）

普通数值和下限可能被误作设备上限，正常“无停机记录”被误判为失败。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2e2c5820 python3 examples/cap_direction_test.py
python3 examples/cap_direction_test.py
python3 examples/selftest.py
```



## v2.0.4 使用说明

预算与工期先统一到元和秒再比较，保留原始需求、资源行和两侧行号。按单价或速率给出的数值不能直接当作总额。未识别的单位、跨项目共享预算及并行排期须另行核对。
