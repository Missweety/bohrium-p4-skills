# 产物契约（G02 关系图箭头校正与版面重排）

路径均相对 `--out`；`result.json.outputs[].path` 也是相对路径。

## 1. `result.json`（必交）

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 取自输入，缺失时用 case 文件名并在 `case_id_source` 标注 |
| `status` | 是 | `success` / `partial` / `blocked` |
| `reason` | blocked 时必填 | `{code, detail}` |
| `outputs` | 是 | `[{path, role, note, bytes, sha256}]`；blocked 为 `[]` |
| `checks` | 是 | `[{id, name, dimension, pass, evidence}]`，固定 9 项 |
| `checks_summary` | 是 | `{total, passed, failed[]}` |
| `issues` | 是 | `[{code, detail, severity}]` |
| `notes` | 是 | 真实附注（字体、跳过的元素等） |
| `runtime` | 是 | `{python, platform, pillow, elapsed_sec, model_requests, mode}` |
| `self_check` | 是 | `{ok, problems[]}` |

检查项 id 固定为：`relation_endpoints`、`arrow_direction`、`nodes_complete`、
`no_node_overlap`、`label_readable`、`layout_orientation`、`canvas_fit`、
`preview_ok`、`audit_complete`。

## 2. `relation_graph.svg`

分层结构，便于下游再编辑：

| 分组 | 内容 |
|---|---|
| `#layer-edges` | `<polyline data-edge-id data-from data-to>` + `<polygon data-arrow-for data-arrow-end="target|source">` |
| `#layer-nodes` | `<rect data-node-id data-layer>`（`rx=10`，统一描边/填充） |
| `#layer-labels` | `<text data-label-of data-line>`，一个节点可有多行 |
| `#layer-edge-labels` | `<text data-edge-label-of>` |

约定：
- 连线为**正交折线**（4 个点），回边（环）从右侧/下方绕行，`data-*` 只作连接键，
  **判定不依赖它**——`eval/metrics.py` 按几何归属重算；
- 箭头尖端正好落在目标节点矩形边界上，箭身由 11px 基座三角构成；
- 不含 `<image>` 位图。

## 3. `relation_graph.png`

与 SVG 画布同尺寸，`ImageStat` 标准差 > 1.0（非空白）。由包内栅格化器渲染。

## 4. `relation_audit.json`

```json
{
  "schema": "relation-audit/1",
  "canvas": [w, h],
  "orientation": "vertical",
  "layers": [["ligand"], ["receptor"], ["adaptor"]],
  "nodes": [{"id": "ligand", "label": "...", "box": [x, y, w, h], "layer": 0}],
  "relations": [{
    "relation_id": "r1", "from": "ligand", "to": "receptor", "label": "binds",
    "arrow": "target", "tail_point": [x, y], "tip_point": [x, y],
    "tail_inside": true, "tip_inside_target": true,
    "routed_as_back_edge": false,
    "label_placement": {"text": "binds", "x": 0, "y": 0, "size": 11, "bbox": [..], "crowded": false}
  }],
  "relation_count": 7,
  "node_count": 7
}
```

`tail_inside` / `tip_inside_target` 由生成端几何计算得出；`eval/metrics.py` 会用自己的
几何归属再算一遍，两者不一致会报告 `结论与重算不一致`。

## 5. `revision_log.json`（修改说明）

```json
{
  "schema": "relation-revision/1",
  "target_orientation": "vertical",
  "canvas": [w, h],
  "node_count": 7,
  "relation_count": 7,
  "layers": [[...]],
  "declared_corrections": [{"relation_id": "r7", "issue": "wrong_endpoint", "detail": "..."}],
  "applied": [{"relation_id": "r7", "from": "inhibitor", "to": "kinase",
               "arrow": "target", "action": "rerouted_as_back_edge", "label_kept": "inhibits"}],
  "unchanged": ["节点数量", "节点标签文字", "关系条数与方向"],
  "notes": ["..."]
}
```

`declared_corrections` 原样转录 case 里的修正要求；`applied` 是脚本实际做的动作。
两者都要保留，评审能对上"要求修的"与"实际修的"。

## 6. 判定口径

| 检查项 | 判定方式 |
|---|---|
| `relation_endpoints` | 每条 polyline 起点归属节点、箭头尖端归属节点，构成 (tail, head) 多重集，与关系清单严格相等（含条数） |
| `arrow_direction` | `target` 必须有尖端且在 `to` 节点内；`both` 需两端都有；`none` 不允许有箭头 |
| `nodes_complete` | 节点矩形集合 == 节点清单；标签文本（去空白）逐字相等 |
| `no_node_overlap` | 任意两个节点矩形间距 ≥ 4px |
| `label_readable` | 边标签字号 ≥9、bbox 不压节点、互不重叠、声明的边标签都在 |
| `layout_orientation` | 同一 `data-layer` 的节点中心垂直/水平对齐（≤2px）；层与层中心单调递增（`reverse` 时递减） |
| `canvas_fit` | 节点、连线端点、文字都在画布内（±0.5px） |
| `preview_ok` | PNG 尺寸 == 画布且非空白 |
| `audit_complete` | 审计覆盖全部关系，且自检标志为真 |

## 7. 明确不做的事

- 不从位图原图里"识别"节点位置：关系以清单为准，重排是重新布局而不是修补原图；
- 不新增/推测关系；关系清单为空直接 `blocked`；
- 不为塞进小画布而删节点、压字号到不可读、截断标签文字：分别 `canvas_too_small`、
  `label_overflow`。
