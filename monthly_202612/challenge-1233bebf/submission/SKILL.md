---
name: relation-layout-fixer
description: 按关系清单校正科研关系图/流程图/机制图的连线与箭头方向，并把版面在横版与竖版之间重排（分层 + 正交布线 + 回边绕行），几何自检"起点落在哪个节点、尖端落在哪个节点"。输出可编辑 SVG、PNG 预览、逐条关系的核对记录与 result.json；关系清单缺失或引用了不存在的节点时返回 blocked，不猜关系。
version: 1.0.0
---

# 关系图的箭头校正与版面重排

把"改错箭头 + 重排版面"做成可复算的流程：**关系清单是唯一事实来源**。
脚本按清单重新分层、重新布线、重放箭头，再用几何方式验证每条连线的起止节点，
而不是在旧图上打补丁——补丁最容易留下的就是"箭头指错对象"。

## 触发场景

- 已有机制图/流程图/框架图，箭头连错对象、方向画反、少画或多画了连线；
- 要把横版改成竖版（或反过来），节点和文字挤在一起、连线互相压；
- 需要一份"改了哪条关系、方向是什么"的可核对说明。

不适用：从位图原图里识别节点坐标再修补（本 Skill 是**重新布局**，不是修图）；
不适用：输入没给关系清单却要"看图猜关系"。

## 输入

`/input/case.json`（或目录下的 `case.json`）。关键字段（别名宽容）：

| 字段 | 含义 | 别名 |
|---|---|---|
| `case_id` | 用例号 | `id` / `task_id` |
| `nodes[]` | `{id, label}` 节点清单 | `node_list` / `objects` |
| `relations[]` | `{id, from, to, label?, arrow}`；`arrow` ∈ `target`/`both`/`none` | `edges` / `links` |
| `layout.orientation` | `vertical` / `horizontal`（`tb`/`lr`/`横版`/`竖版` 也认） | `direction` / `flow` |
| `layout.canvas` | `[w, h]`，不给则按层数自动算 | `size` |
| `layout.node_size` / `gap_node` / `gap_layer` / `label_size` | 节点尺寸与间距 | — |
| `corrections[]` | case 声明的"原图哪里错了" | `fixes` |
| `preserve` | 必须保留的项（节点数、关系数、标签） | `must_keep` |

## 输出

| 文件 | 内容 |
|---|---|
| `relation_graph.svg` | 重排后的可编辑 SVG（分层分组，便于二次编辑） |
| `relation_graph.png` | 同尺寸 PNG 预览 |
| `relation_audit.json` | 逐条关系：起止节点、尖端坐标、是否落在目标节点内、是否回边绕行 |
| `revision_log.json` | 修改说明：目标版面、层级、每条关系的动作、明确"没改什么" |
| `run.log` / `journal.jsonl` | 真实执行轨迹 |
| `result.json` | `case_id` / `status` / `outputs` / `checks` / `issues` / `reason` |

字段格式见 `references/output-contract.md`。

## 一条命令

```bash
python3 scripts/main.py --case /input/case.json --out /app/output
```

可选：`--orientation horizontal|vertical` 覆盖目标版面，`--canvas 900 1200` 覆盖画布。
退出码：`0` 全过 / `1` 部分成功 / `2` blocked / `3` 参数错误。**非 0 先读 result.json。**

## 执行步骤（AI 按序做）

1. 读 case：确认 `nodes` 与 `relations` 都在；缺任一直接按 blocked 处理，不要自己补。
2. 跑命令。
3. 读 `result.json` + `relation_audit.json`：
   - `success` → 汇报节点数、关系数、层数、回边条数、画布尺寸；
   - `partial` → 逐条列 `check_failed:*`（典型：`label_readable` 边标签拥挤、
     `layout_orientation` 层对齐异常）；
   - `blocked` → 原样引用 `reason.code`/`detail`。
4. 把 `revision_log.json` 里 `declared_corrections` 与 `applied` 并排汇报，
   让评审看到"要求修的"与"实际修的"对得上。

## 判定契约

| 维度 | 合格线 | 证据 |
|---|---|---|
| 连线与方向正确 | (起点节点, 箭头尖端节点) 多重集 == 关系清单；`target/both/none` 形态一致 | `relation_endpoints` / `arrow_direction` |
| 清楚可读 | 节点间距 ≥4px；边标签 ≥9px、不压节点、互不重叠 | `no_node_overlap` / `label_readable` |
| 内容完整 | 节点数与标签文字逐字不变 | `nodes_complete` |
| 版面符合要求 | 同层对齐、层间单调；全部元素在画布内 | `layout_orientation` / `canvas_fit` |
| 可直接使用 | PNG 同尺寸非空白；审计覆盖全部关系 | `preview_ok` / `audit_complete` |

判定用的节点归属是**几何**关系（点是否落在节点矩形内），不是脚本自己写的
`data-from/data-to`——自述属性只当连接键。

## 失败态

| reason.code | 触发条件 | 该怎么办 |
|---|---|---|
| `case_file_missing` / `case_json_invalid` | 找不到/读不懂 case.json | 检查 `/input` |
| `nodes_missing` | 没有节点清单 | 要求输入补 nodes |
| `duplicate_node_id` | 节点 id 重复 | 修正输入 |
| `relations_missing` / `empty_relations` | 没有关系清单或为空 | 关系必须由输入给定，拒绝凭空补 |
| `unknown_node_ref` | 关系引用了不存在的节点 | 修正节点表或关系表 |
| `duplicate_relation` | 同一对节点重复声明 | 合并或区分关系 id |
| `canvas_too_small` | 给定画布放不下 | 放大画布，**不要删节点** |
| `label_overflow` | 标签压到 9px 仍 >3 行 | 放宽节点宽度或精简文案（由输入决定） |

## 能力边界

- 不推断科学关系：关系、方向、箭头含义全部来自输入；本 Skill 只负责"画对、排好"。
- 不识别位图：输入若只有位图，本 Skill 不猜节点坐标（`source` 字段仅作文档用途）。
- 回边（环）自动绕行到右侧/下方，不做曲线样条；同一对节点只允许一条关系。
- 自环（`from == to`）支持绘制，但**未纳入自测夹具**（见 README 未验证项）。
- 不做双向文字排版、不做富文本（上下标请直接写成 Unicode 字符）。

## 文件职责

`scripts/main.py` 入口；`scripts/graph.py` 用例解析 / 分层 / 布线 / 出图 / 审计；
`scripts/checks.py` 9 项几何机检；`scripts/svgcore.py` SVG 子集与栅格化；
`scripts/resultkit.py` 结果与日志；`references/output-contract.md` 产物契约；
`eval/` rubric 与复算；`examples/` 正负例与 `selftest.py`。
