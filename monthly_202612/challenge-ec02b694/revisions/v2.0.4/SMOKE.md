# 历史冒烟记录（v2.0.0，合成材料）

原记录中的 B 为 45 ℃，从 20 ℃ 起每次增加 2 ℃ 无法取到此值。当前版本拒绝 B，正式复测请执行 examples/boundary_test.py。

## P1 正向：三候选 + 张量域 + 单价/时长/预算（work/smoke/pos）

- 材料：`domains.csv`（温度 20–60 ℃ 步进 2；转速 2000–10000 rpm 步进 500）、
  `plans.md`（方案A 80℃/12000rpm，方案B 45℃/6000rpm，方案C 30℃/2000rpm）、
  `price.md`（120 元/次、1.5 h/轮、预算 3000 元、收率 72%）。
- 命令：`python scripts/run_case.py --case case.json --materials . --work work --out out`
- 结果：`PASS`（kernel check）；`status=ok`，`choice=candidate_plan B`。
  - 方案A 两参数越界 → `violations` 记录 80→60 ℃、12000→10000 rpm（步进对齐）。
  - `cost_model.arithmetic`：`runs(1) × unit_price(120) = 120`、`1 × 1.5 h = 1.5 h`。
  - `validation` 四项 PASS；`parameter_plan.csv` 与 `optimization_report.md` 均生成。
  - 契约别名 `recommended_parameters/cost_estimate/search_strategy/risks` 全部回填。

## P2 边界：全部候选越界 + 无价格（work/smoke/noprice）

- 材料：仅方案A（80℃/12000rpm），无单价/时长/预算。
- 结果：`choice=derived_start_point`（按可行域中点生成 40℃/6000rpm），
  方案A 越界仍写入 `violations` 与 `risks`；`cost_model` 全为 `null` 且
  `unknowns=[unit_price,duration_hours,budget]`，`uncertainty` 说明未填假定价格。
- 校验：未出现"看起来最优"的伪数值。

## N1 负向：空材料（work/smoke/neg）

- 仅 `case.json`：`status=blocked`、`limits=材料目录为空或不可读`，
  `parameter_plan=[]`，不产出建议参数；kernel check 对 blocked 只要求 `limits` 非空。

## N2 负向：工作目录混入材料

- 当 `--work` 位于材料目录内时，运行时生成的文件被排除在"可用材料"之外，
  不因 `contract.json`/`corpus.txt` 而误判为有材料。
