# WORKLOG — v2.0.0（2026-12-04）

本轮目标：把"方案 × 资源逐条对表"补成可独立复算的交付——七段契约入口、可枚举的失败态、
不复用被测脚本的验收。全部验证在 `examples/_out/` 的**合成**夹具上完成
（合成方案：12000 rpm / 患者样本 / 零库存采血管；合成资源清单：上限 10000 rpm；2 个负例），
不是官方样例。

## 改了什么

1. `SKILL.md` 从 v1.1.1 升到 v2.0.0：正文重排为
   触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检七段；
   保留「判定规则」与「文件说明」作为附录；把原先"限制"与"异常处理"并进能力边界与失败态。
2. **修真实缺陷（绝对路径泄漏）**：`kernel.py:cmd_index` 把材料文件的绝对路径写进
   `evidence.json`，`feasibility_audit.py` 再把它写进 `result.json:sources`，合成夹具实测有
   4 条本机绝对路径；`kernel.py` 的 `case_path` 也写 `abspath`。
   现在 index 记录相对材料根目录的路径，新增 `_display_path` 让 `case_path` 只写相对路径或文件名。
   复跑后 `result.json` / `contract.json` / `evidence.json` / `run_log.txt` 中绝对路径计数全为 0。
3. **修真实缺陷（结论无法回指）**：伦理条目此前 `plan_file=""`、`plan_line=0`，与"每条结论
   必须回指方案行号"的承诺冲突。现在从方案里取第一处涉及人/动物样本的行填入定位；
   selftest 的「每条 finding 回指方案文件与行号」断言从失败转为通过。
4. 新增 `examples/selftest.py`：正例真实跑 `run_case.py`（内部四步），27 项断言；
   负例 1 缺 `case.json`（`blocked` + `summary="case.json 缺失或不可读"` + `findings=[]`），
   负例 2 材料目录只有 `case.json`/`task.md`（`blocked` + `summary="材料目录为空或不可读"`）。
   三件套 `run.log` / `journal.jsonl` / `result_snapshot.sha` 由 selftest 生成。
5. 新增 `eval/rubric.json`（15 条）与 `eval/metrics.py`：独立复算 `verdict` 与 `blockers` 是否自洽、
   findings 是否都有定位与动作、sources 是否相对路径等；15/15 通过。
6. 新增 `references/blocked-reasons.md`（15 个拒绝码）、`templates/checklist.json`（14 项）、
   `scripts/pack.py`、`GITHUB_URL.txt`、本 README、本文件。
7. `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 为什么改

- 旧包的 `sources` 直接暴露本机绝对路径，既不符合"不写本机绝对路径"的红线，
  也让交付在别的机器上无法复核（路径对不上）。
- 旧包的伦理条目是最重要的 blocker 之一（"未获批不得开工"），却没有方案行号，
  评审无法按行抽查；这与 SKILL 里"每条结论必须回指方案行与资源行"的承诺直接矛盾。
- 旧包只有 `run_case.py` 自身，没有任何独立复算与负例；本次把"四档结论是否自洽"
  "每条结论是否有定位"这类可机检项抽成 `eval/metrics.py`。

## 实测记录（合成夹具）

- 正例：`status=ok`、`verdict=not_feasible`、`summary` 为"结论：不可行。共核查 7 条，阻塞 5 条、待补 1 条。"；
  `findings=7`（equipment/materials/sample/ethics/parameter 等类目）、`blockers=5`、
  `conditions=['补齐/确认：血清（materials）']`、`risks=6`、`evidence_map=7`（全部带行号）、
  `sources=['case.json','equipment.csv','materials.csv','plan.md']`、
  `findings.csv` 8 行（表头 + 7 条）、`feasibility_report.md` 存在、末步打印 `PASS`。
- 负例 1（缺 `case.json`）：`status=blocked`、`verdict=insufficient_evidence`、`findings=[]`。
- 负例 2（材料目录为空）：`status=blocked`、`summary="材料目录为空或不可读"`。
- `eval/metrics.py`：15/15。`scripts/pack.py`：见 `dist/*.manifest.json`。

## 没做的事

- 没有提交、没有打分，不声称任何官方评测结论。
- 没有用真实方案 docx/pdf 与真实设备清单跑过；这些列在 README 的「未验证」里。
- 没有改类目词表与量值比较策略（本轮只改路径、定位与验收）。

## 本轮可复核迭代（2.0.3）

普通数值和下限可能被误作设备上限，正常“无停机记录”被误判为失败。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2e2c5820 python3 examples/cap_direction_test.py
python3 examples/cap_direction_test.py
python3 examples/selftest.py
```

