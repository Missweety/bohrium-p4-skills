---
name: label-bilingual-fixer
description: 按给定的准确文字/中英对照表修正科研图稿（SVG）里的标签：拼写、单位与科学符号（µ ° ² ±），并按可用宽度重排换行与字号，输出中文/英文/中英双语版本。只改目标文字与位置，图形几何与指示关系不动。定位不到、缺目标语言文本或排不下时返回 blocked，不猜翻译、不截断文字。
version: 1.0.2
---

# 文字修正与中英双语排版

三类问题一起解决：**错字/符号**（`Nucleas`、`5 um`、`ATP synthesys`）、
**长标签挤爆**（换行 + 降字号）、**语言版本**（zh / en / bilingual）。
判定用"渲染出来的每一行字"对账，而不是看脚本跑没跑完。

## 触发场景

- 图里的标签有拼写错误、单位写法不规范（`um`/`umol`）、科学符号丢失（`µ` 变 `u`）；
- 短标签换成更长的准确表述后挤在一起、压到图形；
- 需要出中英双语版或纯英文版，且**必须严格按要求的语言版本**（不能因为提示词是中文就改成中文）。

不适用：非文字类改动（图形对象换色/换材质属 G03）；自行翻译（翻译由输入给定）。

## 输入

`/input/case.json`：

| 字段 | 含义 |
|---|---|
| `figure` | 待修改的 SVG（别名 `svg` / `file`） |
| `language_mode` | `zh` / `en` / `bilingual`（也认 `中文`/`英文`/`双语`/`zh_en`） |
| `labels[]` | `{id, find, text:{zh,en}, box:[x,y,w,h]?, size?}` |
| `labels[].find` | 原文（用于定位，也可用 `id` 直接匹配元素） |
| `labels[].box` | 允许占用的矩形；不给则按原标签位置与画布宽推断 |
| `rules` | `{font_family, min_font_size, max_lines, line_height, max_width, padding}` |

## 输出

| 文件 | 内容 |
|---|---|
| `figure.svg` | 修正后的可编辑 SVG（新标签在 `#layer-labels`） |
| `preview.png` | PNG 预览（中英混排按字符类别分段取字体） |
| `label_audit.json` | 逐标签核对：原文 / 渲染行 / 字号 / 包围盒 / 是否在框内 |
| `run.log` / `journal.jsonl` | 真实执行轨迹 |
| `result.json` | `case_id` / `status` / `outputs` / `checks` / `issues` / `reason` |

见 `references/output-contract.md`。

## 一条命令

```bash
python3 scripts/main.py --case /input/case.json --out /app/output
python3 scripts/main.py --case /input/case.json --out /app/output --mode en   # 覆盖语言版本
```

退出码：`0` 全过 / `1` 部分成功 / `2` blocked / `3` 参数错误。

## 执行步骤（AI 按序做）

1. 读 case，确认 `figure`、`language_mode`、每个标签的 `find` 与 `text.zh/en`；
2. 跑命令；
3. 读 `result.json` + `label_audit.json`：
   - `success` → 汇报每个标签"原文 → 渲染行（字号）"、语言版本、是否降过字号；
   - `partial` → 逐条列 `check_failed:*`（典型：`layout_readable` 越框、`language_mode` 版本不符）；
   - `blocked` → 原样引用 `reason.code`/`detail`（缺文本 / 排不下 / 定位不到）。
4. 汇报时注明"图形几何与非目标文字未改动"（有 `geometry_unchanged` 的证据）。

## 判定契约

| 维度 | 合格线 | 证据 |
|---|---|---|
| 文字准确 | 每标签渲染行拼起来（去空白）与准确文本逐字相等；错误原文不再出现；符号不丢不变形 | `text_accuracy` / `no_stale_text` / `symbol_integrity` |
| 语言版本 | en 无中日韩字符；zh 有中文；bilingual 中英都在且中文在前 | `language_mode` |
| 排版可读 | 字号 ≥ 最小值、包围盒在声明框与画布内、标签互不重叠 | `layout_readable` |
| 图形不变 | 几何属性指纹与非目标文字集合与输入一致 | `geometry_unchanged` |
| 交付 | PNG 同尺寸非空白；核对结果与实际渲染一致 | `preview_ok` / `audit_complete` |

## 失败态

| reason.code | 触发条件 | 说明 |
|---|---|---|
| `case_file_missing` / `case_json_invalid` | 找不到/读不懂 case.json | |
| `figure_missing` / `figure_not_vector` / `figure_unparsable` | 图稿缺失、非 SVG、解析失败 | 位图不做文字替换 |
| `labels_missing` / `language_mode_invalid` | 没有标签表 / 语言版本无法识别 | |
| `label_text_missing` | 目标语言文本缺失 | 不自行翻译 |
| `label_not_found` / `label_ambiguous` | 原文定位不到 / 出现多次 | 不猜相似文本 |
| `label_overflow` | 最小字号仍排不下 | 不截断、不删限定语 |

## 能力边界

- **不做翻译**：`text.zh`/`text.en` 由输入给定；只缺一个也会拒绝。
- **不做语义分割**：定位靠 `find` 原文或元素 `id`；原文写错一个字符就找不到（这是有意的）。
- **换行策略**：贪心按词/CJK 字符断行，最多 `max_lines` 行；不做孤行优化、不做连字符断词。
- **字号**：只在 `[min_font_size, 原字号]` 区间内调整，不做放大（避免破坏视觉层级）。
- 不支持双向文字、竖排、富文本（上下标请写成 Unicode：`µ`、`²`、`°`）。
- 中文字体依赖运行环境；缺失时 PNG 预览可能是方框，`issues` 会记 `cjk_font_missing`，
  SVG 产物不受影响。

## 文件职责

`scripts/main.py` 入口（先定位+排版预检，再落盘）；`scripts/labels.py` 用例解析、定位、
换行/字号/定位、审计；`scripts/checks.py` 8 项机检；`scripts/svgcore.py` SVG 子集与栅格化；
`scripts/resultkit.py` 结果与日志；`eval/` rubric 与复算；`examples/` 正负例与 `selftest.py`。

## 本地候选版的复测范围

按原始 SVG 节点定位，先核对标签编号和给定原文，再一次性确定需要替换的节点。其他面板出现相同文字时保留该处文字与坐标。原文冲突、重复编号、重复指向同一目标或译文只含空白时，请修正对照表后重试。

运行 python3 examples/target_test.py 可复测 10 个合成输入，包括文字互换和不同面板的同名标签。暂未覆盖复杂变换、外部样式表或所有字体环境下的实际排版。

GITHUB_URL.txt 指向本版本源码。

合成示例的 SVG 源文本保存在 examples/positive/figure.svg.txt。运行 examples/selftest.py 时在临时目录恢复 figure.svg，手动运行示例前需复制为同名 SVG。
