# 冒烟记录（合成材料，非正式案例）

## 正向（/tmp）

- 材料：`plan.md`（离心 12000 rpm、PCR 96 孔板、患者外周血+知情同意）、
  `equipment.csv`（高速离心机上限 10000 rpm、PCR 仪可用）、`materials.csv`（96 孔板库存 0）。
- 命令：`python scripts/run_case.py --case case.json --materials . --work work --out out`
- 结果：`status=ok`、`verdict=not_feasible`；4 个 blocker：
  12000 rpm 超上限（plan.md:L3 ↔ equipment.csv:L2）、知情同意无批件、伦理审批缺失、患者样本无来源证据；
  `findings.csv` 与 `feasibility_report.md` 均生成；`kernel.py check` PASS。

## 负向

- 空材料（仅 case.json）：`status=blocked`、`verdict=insufficient_evidence`、
  `limits=材料目录为空或不可读`，不产出"可行"结论。
- 不可读文件：进入 `limits`，相关条目保持 `missing`，不当作已具备。
