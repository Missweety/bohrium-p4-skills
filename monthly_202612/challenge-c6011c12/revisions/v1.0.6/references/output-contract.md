# 产物契约（G01 系列图风格统一）

所有路径相对 `--out` 目录；`result.json` 里的 `outputs[].path` 同样是相对路径。

## 1. `result.json`（必交，平台读这个）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 取自输入的 `case_id`/`id`；缺失时用 case 文件名，并在 `case_id_source` 标注来源 |
| `case_id_source` | string | 是 | `case.json` / `case_filename` / `placeholder` |
| `skill` | object | 是 | `{name, version}` |
| `status` | string | 是 | `success` / `partial` / `blocked` |
| `reason` | object\|null | blocked 时必填 | `{code, detail}`，`code` 见 SKILL.md 失败态表 |
| `outputs` | array | 是 | 每项 `{path, role, note, bytes, sha256}`；blocked 时为 `[]` |
| `checks` | array | 是 | 每项 `{id, name, dimension, pass, evidence}` |
| `checks_summary` | object | 是 | `{total, passed, failed[]}`，`failed` 为未过项的 id 列表 |
| `issues` | array | 是 | 每项 `{code, detail, severity}`，severity ∈ `error`/`warning` |
| `issues_summary` | object | 是 | `{total, by_severity}` |
| `notes` | array | 是 | 运行中的真实附注（跳过的元素、字体情况等） |
| `self_check` | object | 是 | `{ok, problems[]}`：写盘后复查产物是否存在、非空 |
| `runtime` | object | 是 | `{python, platform, pillow, elapsed_sec, model_requests, mode}` |

`checks[].id` 固定为下列 10 项（顺序稳定，便于对比）：

`objects_present`、`asset_binding_applied`、`palette_consistency`、`font_consistency`、
`stroke_consistency`、`content_preserved`、`canvas_and_preview`、`profile_reusable`、
`text_within_canvas`、`keep_text_preserved`。

## 2. `figures/<id>.svg`

- 画布 `width/height/viewBox` 与输入图稿完全一致（检查项 `canvas_and_preview`）；
- 元素结构与输入一致：**只允许** `fill` / `stroke` / `stroke-width` / `rx` / `ry` /
  `font-family` / `font-size` 被改写；文本内容、坐标、元素数量不得变化
  （检查项 `content_preserved`）；
- 保留 `data-role` 等语义属性，便于下次复用；
- 不含 `<image>` 位图嵌入。

## 3. `previews/<id>.png`

- 尺寸与 SVG 画布一致，`ImageStat` 标准差 > 1.0（非纯色空白）；
- 由包内 `svgcore.rasterize` 渲染（3× 超采样 + LANCZOS），不依赖外部渲染器。

## 4. `style_profile.json`（复用凭据）

```json
{
  "schema": "series-style-profile/1",
  "tokens": {"color.nucleus": "#2F6DB5", "font.family": "Arial",
             "font.size.title": 18, "font.size.label": 13,
             "stroke.width": 2, "canvas.background": "#FFFFFF"},
  "palette": {"nucleus": "#2F6DB5"},
  "font_family": "Arial",
  "font_sizes": {"title": 18.0, "label": 13.0, "annotation": 11.0},
  "stroke_width": 2.0,
  "background": "#FFFFFF",
  "corner_radius": 10.0,
  "asset_bindings": {"nucleus": "icon-nucleus"},
  "required_objects": ["nucleus"],
  "renderer": {"font_latin": "...", "font_cjk": "...", "rasterizer": "svgcore-subset/1"},
  "profile_id": "sha256:........"
}
```

- `profile_id` = 除 `profile_id` 外全部字段的规范化 JSON（`sort_keys`、无空格）的 sha256；
  检查项 `profile_reusable` 会复算比对，**字段一改 id 就变**，可当版本指纹。
- 再次运行 `--profile <此文件>` 会整体覆盖 case 里的 style 段，
  因此"新增图稿沿用旧规则"不需要改 case。

## 5. `asset_map.json`

```json
{
  "schema": "series-asset-map/1",
  "profile_id": "sha256:...",
  "entries": [{
    "role": "nucleus",
    "asset_id": "icon-nucleus",
    "asset_kind": "circle-glyph",
    "asset_declared": true,
    "fill": "#2F6DB5",
    "primitive": {"element": "circle", "attrs": {"fill": "#2F6DB5", "r": "38"}},
    "used_in": ["fig1", "fig2"],
    "reuse_hint": "新图沿用该 role 时，使用同一 primitive 与 color.nucleus token"
  }],
  "unbound_roles": [],
  "unknown_assets": [],
  "figures": [{"id": "fig1", "path": "...", "role": "existing"}]
}
```

`primitive` 是从产物 SVG 里**实际取到**的第一个该 role 元素，不是模板占位值。

## 6. `change_report.json`

`{"schema":"series-change-report/1","profile_id":...,"figures":[{figure, source, attribute_changes, changes:[{figure, element, element_id, role, attr, before, after}]}]}`

用于人工复核"改了哪些视觉属性、没改哪些内容"。

## 7. 颜色容差

`palette_consistency` 默认把**中性灰**（max-min ≤ 8 的 RGB）视为允许的中性色
（连接线、轴、阴影常用），其余颜色必须落在调色板内。
`--strict-color` 关闭该容差；证据里会分开列出 `extra_colors` 与 `neutral_gray_tolerated`。
