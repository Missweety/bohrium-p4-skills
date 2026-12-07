# 产物契约（G03 局部修改与连续版本保护）

路径相对 `--out`。

## 1. `result.json`（必交）

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 取自输入；缺失时用 case 文件名并在 `case_id_source` 标注 |
| `status` | 是 | `success` / `partial` / `blocked` |
| `reason` | blocked 必填 | `{code, detail}` |
| `outputs` | 是 | `[{path, role, note, bytes, sha256}]`；blocked 时为空 |
| `checks` | 是 | 固定 6 项：`target_changed`、`protected_intact`、`outside_untouched`、`version_inheritance`、`canvas_consistent`、`deliverables` |
| `checks_summary` / `issues` / `notes` / `self_check` / `runtime` | 是 | 同 G01 约定；`runtime.model_requests` 恒为 0 |

blocked 采用**预检先行**：所有轮次的底图、区域、修改类型先在内存里校验通过才开始写盘，
因此 blocked 时磁盘上不会有半成品（`outputs=[]` 是事实，不是声明）。

## 2. `versions/<output_id>.png`

- 每轮结果图，尺寸与底图一致（`canvas_consistent`）；
- 目标区域按 `change` 修改；保护区逐像素等于底图；其余像素与底图完全一致；
- `output_id` 默认 `r<round>`；可在用例里用 `output_id` 指定。

## 3. `before_after/<output_id>.png`

左「BEFORE (base: <版本 id>)」右「AFTER round N (<变更类型>)」，宽度 = 2×图宽 + 10，
顶部 30px 标题条。用于人工复核"改了什么、没改什么"。

## 4. `diff/<output_id>.png`

灰底 + 被改动像素标红，便于快速看出改动边界是否越界。

## 5. `edit_log.json`

```json
{
  "schema": "local-edit-log/1",
  "start_version": "v1",
  "rounds": [{
    "round": "1",
    "base_version": "v1",
    "base_sha256": "...",
    "output_version": "r1",
    "result_sha256": "...",
    "target": {"region": [x, y, w, h], "role": "nucleus"},
    "change": {"type": "fill_color", "value": "#C0392B", ...},
    "protected": [{"name": "legend", "box": [x, y, w, h]}],
    "changed_pixels_in_target": 5321,
    "mean_changed_color": [180.2, 55.1, 41.7],
    "diff_pixels_total": 5321,
    "files": {"result": "versions/r1.png", "before_after": "...", "diff": "..."}
  }],
  "protect_policy": "每轮改完把保护区整块从底图贴回，再由 checks 逐像素复核"
}
```

## 6. `version_chain.json`

`{"schema":"version-chain/1","nodes":[{version, path, sha256, parent, kind}],"head":"r2"}`。
`kind` ∈ `source`（原始版本）/ `edited`（本轮产物）。链上 `parent` 必须闭合，
`eval/metrics.py` 会用实际文件 sha 复核。

## 7. 修改类型与判定

| type | 作用 | 判定要点 |
|---|---|---|
| `fill_color` | 把目标对象改成新色（按亮度比保留明暗与描边层次） | 改动像素 ≥1% 区域，均值色与要求色 RGB 距离 ≤70 |
| `replace_color` | 只改与 `from` 相近的像素（同 fill_color 的着色模型） | 同上 |
| `hatch` | 目标对象加斜纹材质（`period` / `line_width` 可调） | 目标区有改动 |
| `shape` | 用 `ellipse` / `rect` 替换区域内容 | 目标区有改动 |
| `asset_replace` | 把外部素材缩放到区域后贴入 | 目标区有改动 |

`fill_color` / `hatch` 的"目标对象"界定：给了 `from` 就用 `from` 色，否则取**区域中心 9×9
的众数颜色**，只改与其色距 ≤ `tolerance`（默认 80）的像素。这样不会把区域内的背景一起改掉。

## 8. 版本规则

- 第 N 轮的 `base` 必须等于第 N-1 轮的输出 id，否则 `stale_base_version`（会丢改动）；
- 确实要从旧版本另开分支时，用例里写 `"mode": "independent"`；
- `base` 不在已知版本集合里 → `unknown_base_version`。
