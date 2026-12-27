# README

`challenge-bace1c46`（文献研究质量评价）的 Skill 包。只交方法、脚本与合成夹具；
逐域评级、总体等级与 `result.json` 必须由运行时对真实论文与真实评级表执行生成。

入口：`scripts/quality_appraise.py`；一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写判定逻辑：

- `scripts/quality_appraise.py`：设计识别与适用域、逐域等级校验、原文引文核验、
  最差域汇总、显式 override 审计、分歧记录、契约映射与产物写盘。
- `references/method.md`：设计-域矩阵、等级定义、总体规则与禁止项。
- `references/checklist.md`：逐项自检与措辞要求。
- `references/output-contract.md`：字段映射与"unclear 不等于 low"约定。

## 新写

- `examples/fixture/`：**合成**两条研究（RCT 5 域全 low；队列 6 域含 1 个 unclear）、
  配套 `paper.md`（供引文逐字核验）与一条带理由的 override。
- `examples/selftest.py`：真实调用入口，1 正例 + 2 负例共 27 项断言；
  覆盖 override 生效、最差域汇总、引文核验、CSV 与 JSON 一致。
- `eval/rubric.json` + `eval/metrics.py`：14 项独立复算（设计-域匹配、计数闭合、
  总体规则重算、契约字段）。
- `references/blocked-reasons.md`：退出码/limit 信号 → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **诊断准确性 / 系统综述两类设计的域表未在夹具中覆盖**：只测了 rct 与 observational。
2. **`result.json` 字段未与官方对齐**：`appraisal`/`overall` 的结构为本包自定义。
3. **未在平台 3 个固定案例上运行**：只跑合成夹具。
4. **引文核验是字符串包含**：换行、连字符、全半角差异可能误判；真实 PDF 抽取未测。
5. **多评审者分歧只记录不裁决**：`reviewer` 列有保留，但没有分歧合并策略可验证。
6. **PDF/扫描件定位未实现**：定位符只支持 `page:N` / `table:N` 等文本标记。
7. **override 的合理性无法机检**：只检查"有理由"，不判断理由是否成立。

## 本轮可复核迭代（2.0.6）

一个 unclear 域可被其余 low 域覆盖为总体 low。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-bace1c46 python3 examples/overall_unclear_test.py
python3 examples/overall_unclear_test.py
python3 examples/selftest.py
```

