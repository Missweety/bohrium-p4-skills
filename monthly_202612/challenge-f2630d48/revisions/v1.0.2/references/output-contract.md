# 产物契约（G04 文字修正与中英双语排版）

路径相对 `--out`。

## 1. `result.json`（必交）

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 取自输入；缺失时用 case 文件名并在 `case_id_source` 标注 |
| `status` | 是 | `success` / `partial` / `blocked` |
| `reason` | blocked 必填 | `{code, detail}` |
| `outputs` | 是 | `[{path, role, note, bytes, sha256}]`；blocked 为空 |
| `checks` | 是 | 固定 8 项：`text_accuracy`、`no_stale_text`、`language_mode`、`symbol_integrity`、`geometry_unchanged`、`layout_readable`、`preview_ok`、`audit_complete` |
| `checks_summary` / `issues` / `notes` / `self_check` / `runtime` | 是 | 同其它题；`runtime.model_requests` 恒为 0 |

## 2. `figure.svg`

- 原图所有 `<rect>/<circle>/<path>/<line>/<polygon>` 的几何属性**一个不改**
  （`geometry_unchanged` 用属性指纹比对）；
- 目标标签：旧的 `<text>` 被删除，新行写入 `<g id="layer-labels">`，每行一个 `<text>`，
  带 `data-label-id` 与 `data-line`（0 起），`text-anchor="middle"`；
- 非目标文字原样保留；
- 语言版本由 `language_mode` 决定：`en` / `zh` 各 1 行；`bilingual` 中文行在上、英文行在下；
  中英同形（如 `5 µm`）只排一行。

## 3. `preview.png`

与 SVG 画布同尺寸、非空白；由包内栅格化器渲染（中英混排按字符类别分段取字体，
避免 `µ ° ²` 变成方框）。

## 4. `label_audit.json`（标签核对结果）

```json
{
  "schema": "label-audit/1",
  "language_mode": "bilingual",
  "canvas": [640, 430],
  "labels": [{
    "id": "L1",
    "original": ["Nucleas"],
    "rendered_lines": ["细胞核", "Nucleus"],
    "expected": "细胞核Nucleus",
    "font_size": 13.0,
    "shrunk": false,
    "bbox": [186.5, 223.75, 233.5, 256.25],
    "declared_box": [110, 214, 200, 52],
    "within_declared_box": true,
    "symbols_expected": []
  }]
}
```

`expected` 是去掉空白后的期望串；`rendered_lines` 拼起来（去空白）必须与它相等。
`shrunk=true` 表示为了放进框里自动降过字号（仍不低于 `min_font_size`）。

## 5. 排版规则

1. 可用宽度 = 声明 `box.w - 2*padding`（无 box 时用 `rules.max_width`，再退到画布宽 - 40）；
2. 从原字号开始按 0.5px 递减，直到所有行都能放进可用宽度且总行数 ≤ `max_lines`；
3. 降不到 `min_font_size` 还放不下 → `label_overflow`（**不截断文字、不删限定语**）；
4. 垂直方向以 `box` 中心（无 box 时以原基线视觉中心）为块中心居中排布。

## 6. 语言版本判定

| mode | 判定 |
|---|---|
| `en` | 目标标签不得出现中日韩字符（若准确文本本身含中文则不判此项） |
| `zh` | 准确文本含中文时，渲染结果必须含中文 |
| `bilingual` | 同时存在中文行与拉丁行，且中文行在前；中英同形的标签只排一行、不判本题 |

## 7. 明确不做的事

- 不自行翻译：`text.zh` / `text.en` 缺任何一个都 `label_text_missing`；
- 不为了塞进小框而截断文字、丢单位或删科学限定语（`label_overflow`）；
- 不因为任务提示词是中文就把要求英文的图稿改成中文——语言版本只由 `language_mode`
  或命令行 `--mode` 决定，与对话语言无关；
- 不改图形几何、不增删图例与指示关系。
