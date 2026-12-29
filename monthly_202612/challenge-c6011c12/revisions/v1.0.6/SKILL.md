---
name: series-style-unifier
description: 把一组科研图稿（SVG）统一到同一套样式规则上——对象画法、图标、配色、字体、线宽，并把新增/替换图稿直接纳入已确认的规则。只改外观属性（fill/stroke/stroke-width/rx/font-*），不改几何坐标与文字内容，因此"原有科学内容不变"可机检。产出统一后的 SVG、PNG 预览、可复用的 style_profile.json 与 asset_map.json、result.json。
version: 1.0.6
---

# 系列图的素材与风格统一

同一篇论文/同一套汇报里的多张图，常常各画各的：配色不同、字体不同、线宽不同。
本 Skill 把"这一套图的视觉规则"固化成一份 token 化的 profile，再用它**批量重写**每张图的
外观属性；新增或替换图稿时，把同一份 profile 再喂一次即可，规则不会漂。

## 触发场景

- 手上有多张同类图（示意图/机制图/流程图），要求配色、字体、线宽、对象画法统一；
- 系列里要新增一张图，必须与已确认的图"看起来是同一套"；
- 已有一份确认过的样式配置，要求后续图稿严格沿用。

不适用：位图（PNG/JPG）图稿的外观统一——位图上改配色必然破坏原有像素内容，
本 Skill 会直接 `blocked`（`figure_not_vector`），而不是“凑一张看起来差不多”的图。

## 输入

`/input/case.json`（或任一目录下的 `case.json` / `task.json`），关键字段（别名宽容）：

| 字段 | 含义 | 别名 |
|---|---|---|
| `case_id` | 用例号，原样写进 result.json | `id` / `task_id` |
| `figures[]` | 图稿列表：`{id, file, role}` | `images` / `series` |
| `objects[]` | 必须出现的对象 role 列表 | `required_objects` / `object_roles` |
| `style.palette` | 对象 role → 颜色 | `style.colors` |
| `style.fonts` | `{family, sizes:{title,label,annotation}}` | `style.typography` |
| `style.stroke_width` / `corner_radius` / `background` | 线宽 / 圆角 / 底色 | `line_width` / `radius` |
| `assets[]` + `asset_bindings{}` | 可用素材库与 对象→素材 绑定 | `materials` / `bindings` |
| `keep_text[]` | 必须逐字保留的文字 | `protected_text` |

图稿元素用 `data-role="nucleus"` 之类标注对象身份（也接受 `role` / `class` / `id` 前缀匹配）。

## 输出

写到 `/app/output`（或 `--out` 指定目录）：

| 文件 | 内容 |
|---|---|
| `figures/<id>.svg` | 统一风格后的可编辑 SVG（几何与文字原样） |
| `previews/<id>.png` | 同尺寸 PNG 预览（包内栅格化器渲染，不依赖 cairosvg/inkscape） |
| `style_profile.json` | 可复用样式配置：token、调色板、字号、线宽、绑定、`profile_id` |
| `asset_map.json` | 对象 role → 素材 id → 实际 primitive → 出现在哪些图 |
| `change_report.json` | 逐元素属性改动清单（before/after），用于人工复核 |
| `run.log` / `journal.jsonl` | 真实执行轨迹（事件流，可机读） |
| `result.json` | `case_id` / `status` / `outputs` / `checks` / `issues` / `reason` |

字段格式见 `references/output-contract.md`。

## 一条命令

```bash
python3 scripts/main.py --case /input/case.json --out /app/output
```

三种写法等价：`--case/--out`、位置参数 `<case> <out>`、目录形态（自动找 `case.json`）。
新增图稿沿用旧规则：

```bash
python3 scripts/main.py --case /input/case2.json --out /app/output \
        --profile /app/output/style_profile.json
```

退出码：`0` 全过 / `1` 部分成功（有机检项未过，产物仍可用）/ `2` 无法处理（blocked）/ `3` 参数错误。
**非 0 时先读 `result.json`，原样引用 `reason.code` 与 `reason.detail`，不要自己改写原因。**

## 执行步骤（AI 按序做）

1. 读 `case.json`，确认 `figures`、`objects`、`style.palette` 齐备；缺任何一项都别猜。
2. 跑上面那条命令（一次跑完，不要手工改 SVG）。
3. 读 `result.json`：
   - `success` → 汇报图稿数、统一后的 token、`asset_map` 覆盖面。
   - `partial` → 逐条列 `issues` 里 `check_failed:*`，说明是哪张图、哪类偏差。
   - `blocked` → 原样引用 `reason.code`/`detail`，写明未生成哪些产物。
4. 需要给案例方复查时，跑 `python3 eval/metrics.py --case <case> --out <out>`，
   它会从产物重算检查项并与 result.json 对账。

## 判定契约

| 维度 | 合格线 | 证据位置 |
|---|---|---|
| 指定对象与素材 | 每个 required role 至少出现在一张图；绑定指向已声明素材且被用上 | `objects_present` / `asset_binding_applied` |
| 风格统一 | 无调色板外颜色（中性灰可容忍）、同一 font-family 与字号档位、同一线宽、文字不越界 | `palette_consistency` / `font_consistency` / `stroke_consistency` / `text_within_canvas` |
| 内容保真 | 文本集合、几何属性指纹、元素计数与输入逐项相等；`keep_text` 逐字存在 | `content_preserved` / `keep_text_preserved` |
| 交付 | 每张图都有 SVG + 同尺寸非空白 PNG；profile token 覆盖且 `profile_id` 可复算 | `canvas_and_preview` / `profile_reusable` |

## 失败态（拒绝而不是猜）

| reason.code | 触发条件 | 调用方应做什么 |
|---|---|---|
| `case_file_missing` / `case_json_invalid` | 找不到或读不懂 case.json | 确认 `/input` 挂载 |
| `palette_missing` | 样式里没有调色板 | 要求输入补 palette |
| `palette_incomplete` | `objects` 里有角色无配色 | 补齐该角色的颜色 |
| `binding_unknown_asset` | 绑定到未声明的素材 | 修正素材库或绑定 |
| `figure_missing` | 图稿文件不存在 | 检查相对路径基准是 case.json 所在目录 |
| `figure_not_vector` | 图稿是位图 | 换 SVG 源，或改用位图局部改色（G03 类工具） |
| `no_figure_written` | 所有图稿都写失败 | 看 `issues` 里的解析错误 |

## 能力边界

- **只改外观属性**：fill / stroke / stroke-width / rx / ry / font-family / font-size。
  不改坐标、不改文字、不增删元素——所以"内容保真"是结构上的保证，不是事后比对。
- **不做生图**：不调用任何图像模型（`result.json.runtime.model_requests` 恒为 0），
  因此同一输入必然得到同一输出，可复算、可审计。
- 不支持位图重绘、不支持 3D/渐变网格、不支持双向文字排版。
- 内置栅格化器只覆盖本包生成的 SVG 子集；遇到 `<mask>`、滤镜等元素会跳过并在
  `notes` 里记 `unsupported-element`，不会假装渲染成功。
- 字体依赖运行环境的字体文件；没有中文字体时 PNG 预览可能出现方框，此时
  `issues` 会记 `cjk_font_missing`（warning），SVG 产物不受影响。

## 交付后复核与增益对照（v1.0.5）

```bash
python3 scripts/audit.py --case /input/case.json --out /app/output --json audit.json
python3 scripts/gain_tool.py measure <result.json> --case /input/case.json --out metrics.json
python3 scripts/gain_tool.py compare base_metrics.json cand_metrics.json --out gain.json
python3 scripts/gain_tool.py inject <result.json> --gain gain.json --out result.json
```

- `audit.py`：独立核对 result.json 的 `outputs`（文件存在、bytes 与 sha256 相符）、`self_check.ok`、
  `checks_summary` 与 checks 列表一致、`status=success` 时无失败检查、case_id 一致；发现篡改退出码 1。
- `gain_tool.py`：同 case_id 且同 input_fingerprint 才比较；`checks_passed/outputs_total` 越高越好，
  `checks_failed/issues_total/issues_error` 越低越好；支持 `--claim` 自述校验。

## 文件职责

`scripts/` 入口 `main.py`、`spec.py`（用例解析）、`style.py`（profile 与重写）、
`checks.py`（机检）、`svgcore.py`（SVG 子集读写与栅格化）、`resultkit.py`（结果与日志）、
`audit.py`（独立产物复核）、`gain_tool.py`（机械指标对照）；
`references/output-contract.md` 产物契约；`eval/` rubric 与复算脚本；
`examples/` 正负例夹具与 `selftest.py`。

## 复核说明

交付时复查产物是否仍在输出目录中，阻止重复登记、链接替换及文件被目录替换后误报成功。

逐层检查图组变换、画布范围、椭圆半径和文字位置。复核交付目录内的文件路径、长度和摘要，重复登记与缺少核验依据的结果标为异常。
