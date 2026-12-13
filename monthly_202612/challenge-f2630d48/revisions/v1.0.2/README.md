# G04 文字修正与中英双语排版 — 参赛包

玻尔 2026-12 月赛「科研绘图」赛道，题 ID `challenge-f2630d48`。

```bash
python3 scripts/main.py --case examples/positive --out /tmp/g04-out
python3 scripts/main.py --case examples/positive --out /tmp/g04-en --mode en
python3 eval/metrics.py --case examples/positive --out /tmp/g04-out
python3 examples/selftest.py
```

## 设计取舍

题面四个评分点里，最难机检的是"文字逐字准确"和"语言版本严格符合"。
所以判定不看脚本执行日志，而是**重新读输出 SVG 的每个 `<text>`**，按 `data-label-id` 归组、
逐行拼回完整串，再与准确文本（去空白）逐字比对；符号（`µ ° ² ±`）单独再查一遍有没有丢/变形。

排版上采用"宽度约束 + 降字号 + 居中重排"：从原字号按 0.5px 递减到 `min_font_size`，
任何一层都放不下就 `label_overflow`——**宁可拒绝，也不截断文字或删科学限定语**。

语言版本只由 `language_mode` / `--mode` 决定，与对话语言无关；这是题面明写的边界。

## 实现三分

### 实现要点

- **按宽度贪心断行 + 最小字号搜索**：按可用宽度计算换行，CJK 逐字断行，拉丁文字按词断行。
- **以原文做定位键**：按原标签精确定位后替换，无法定位时报告原因。
- **属性指纹比对**：比对元素的几何属性，检查编辑是否改变图形。

### 主要模块

- `scripts/labels.py`：定位（`data-label-id` → `id` → 原文精确匹配，多重匹配即 `label_ambiguous`）、
  语言取文、换行、字号搜索、居中重排、审计记录。
- `scripts/checks.py`：以"渲染行"为准的对账，包含：
  - `no_stale_text`：错误原文是否还残留在任何文本里；
  - `symbol_integrity`：`µ/°/²/±` 是否丢失、是否变成 `?` / U+FFFD；
  - `language_mode`：以"准确文本本身的语言"为基准——`5 µm` 这类无中文的标签不会在 zh 版本里被误判
    （这一条是实测踩坑后改的：最初要求 zh 版本"必须含中文"，把 `5 µm` 判成不合格，退出码变成 1）；
  - `geometry_unchanged`：几何指纹 + 非目标文字集合双重比对。
- 中英同形标签（`5 µm`）只排一行，不做无意义的两行重复。

### 未验证（明确没做/没跑过）

1. **真实用例的图稿结构**：夹具是手写 SVG。若输入 SVG 的标签在 `<tspan>` 里、或用 `transform`
   定位，`find_target` 按 `<text>` 整体文字匹配，可能匹配到整段而不是单个标签（会返回
   `label_not_found` 或改错整段）。**没有真实期刊图稿可测**。
2. **`box` 与真实图形的关系**：`layout_readable` 只检查"文字不越出声明框/画布、标签互不重叠"，
   **没有检查文字是否压到图形对象身上**（图里没有对象层语义）。
3. **字体度量漂移**：换行位置依赖本机字体（Arial / Hiragino Sans GB）。平台换成 Noto 后，
   边界标签的换行点可能差一行，`within_declared_box` 可能从 true 变 false。
4. **`--mode` 覆盖**：支持但只测过本夹具的 en/zh 两档；bilingual 的"中文在前"判定对
   多行英文标签（`ATP synthesis` 折成两行）只按首行判定。
5. **未收录字段别名**：如平台用 `label_table` / `corrections_map` 之类键名，会返回
   `labels_missing`（正确但不可用）。

## 目录

```
SKILL.md                     技能入口
references/output-contract.md 产物字段、排版规则、语言判定
scripts/main.py              入口（定位+排版预检 → 落盘）
scripts/labels.py            解析/定位/换行/字号/审计
scripts/checks.py            8 项机检
scripts/svgcore.py           SVG 子集解析与栅格化
scripts/resultkit.py         result.json / 日志
eval/rubric.json             评分维度映射
eval/metrics.py              从渲染文本重算 + 对账
examples/positive/           正例：错字 + 单位 + 长标签，双语输出
examples/negative_missing_en/      负例：缺英文文本
examples/negative_overflow/        负例：框太窄排不下
examples/negative_label_not_found/ 负例：原文定位不到
examples/selftest.py         真实调用入口的端到端自测
GITHUB_URL.txt               公开作品链接
```

## 本地候选版的复测范围

按原始 SVG 节点定位，先核对标签编号和给定原文，再一次性确定需要替换的节点。其他面板出现相同文字时保留该处文字与坐标。原文冲突、重复编号、重复指向同一目标或译文只含空白时，请修正对照表后重试。

运行 python3 examples/target_test.py 可复测 10 个合成输入，包括文字互换和不同面板的同名标签。暂未覆盖复杂变换、外部样式表或所有字体环境下的实际排版。

GITHUB_URL.txt 指向此前公开的源码，当前修订仅在本地复测。
