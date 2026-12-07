# G02 关系图的箭头校正与版面重排 — 参赛包

玻尔 2026-12 月赛「科研绘图」赛道，题 ID `challenge-1233bebf`。

```bash
python3 scripts/main.py --case examples/positive --out /tmp/g02-out
python3 scripts/main.py --case examples/positive --out /tmp/g02-lr --orientation horizontal
python3 eval/metrics.py --case examples/positive --out /tmp/g02-out
python3 examples/selftest.py
```

## 设计取舍

题面要求"箭头连对、方向正确、节点标签完整、版面符合横竖版要求，且不靠删内容腾空间"。
在旧图上做局部修补无法保证这些（旧图的坐标本身就是错的），所以这里**按关系清单重新布局**：

1. 分层：以关系清单建 DAG，DFS 找环（回边不参与分层，改用绕行路径），最长路径分层；
2. 层内排序：前驱重心法（2 轮）降低交叉；
3. 布线：竖版"下-中-下"三段正交折线，横版"右-中-右"；回边从右侧/下方绕行，夹紧在画布内；
4. 箭头：11px 基座三角，尖端正好落在目标节点边界；
5. 自检：把每条折线的起点、每个箭头尖端按"落在哪个节点矩形内"归属，再与关系清单比对——
   连错、画反、缺一条、多一条都会被抓出来。

模型请求数恒为 0（`runtime.model_requests`），同输入必然同输出。

## 实现三分

### 实现要点

- **分层图布局**：按层分组，确定层内顺序后做正交布线。
- **正交布线 + 三角箭头**：为关系边生成正交路径和三角箭头。
- **以清单为准重建而不是修图**：按清单生成布局，再渲染图稿。

### 主要模块

- `scripts/graph.py`：先把 case 归一化（`relations/edges/links`、`横版/lr/horizontal` 等别名），
  再分层/排序/布线/出图/出审计。含两处实测踩坑后的修正：
  - 边标签按**路径弧长中点**放置（按"最长线段中点"放会把标签顶进节点里）；
  - 横版时层间距按最长边标签宽度自动加宽（否则标签压节点）。
- `scripts/checks.py`：几何归属式验收。`relation_endpoints` 用 (tail, head) 多重集比对，
  不读 `data-from/data-to` 自述；`arrow_direction` 用箭头尖端坐标判归属。
- `canvas_too_small` / `label_overflow` 两个拒绝码：宁可不做，也不靠删节点、截断文字硬塞。

### 未验证（明确没做/没跑过）

1. **自环（`from == to`）**：代码支持（右侧/下方小环），但正例夹具里没有自环，
   `no_node_overlap` 与回边绕行的组合行为**没被自测覆盖**。
2. **位图输入场景**：题面说本题是"图片输入场景"，但本包不识别位图坐标（`source` 仅作文档）。
   若隐藏用例真的只给 PNG + 关系清单，本包仍能出图（按清单重新布局），但**无法对齐原图
   的视觉构图**（例如原图特定的图标、配色、分组），这一项没有对照验证过。
3. **多节点层（≥3 个同层节点）**：重心法只跑 2 轮，交叉数没有量化指标；
   正例是单节点链 + 1 条回边，分层排序的质量未被压测。
4. **边标签拥挤**：`label_readable` 会把拥挤判为 fail（`partial`），没有自动"再挤一挤"的策略。
5. **平台字段命名**：别名表覆盖 `nodes/relations/edges/links/layout/orientation` 等常见写法，
   但隐藏用例若用 `panel_list`、`arrows` 之类未收录的键名，会返回 `nodes_missing`
   （正确但不可用），需补别名。

## 目录

```
SKILL.md                     技能入口
references/output-contract.md 产物字段与格式
scripts/main.py              入口
scripts/graph.py             解析/分层/布线/出图/审计
scripts/checks.py            9 项几何机检
scripts/svgcore.py           SVG 子集解析与栅格化
scripts/resultkit.py         result.json / 日志
eval/rubric.json             评分维度映射
eval/metrics.py              从 SVG 几何重算 + 对账
examples/positive/           正例：7 节点 7 关系 1 回边（含 original.svg 说明改前状态）
examples/negative_unknown_node/    负例：引用不存在节点
examples/negative_empty_relations/ 负例：关系清单为空
examples/negative_canvas_too_small/负例：画布放不下
examples/selftest.py         真实调用入口的端到端自测
GITHUB_URL.txt               公开作品链接
```
