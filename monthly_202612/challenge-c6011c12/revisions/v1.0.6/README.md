# G01 系列图的素材与风格统一 — 参赛包

玻尔 2026-12 月赛「科研绘图」赛道，题 ID `challenge-c6011c12`。
本包是一个**确定性**的 SVG 外观重写工具 + 一套可复跑的机检，不调用任何生图模型。

## 一条命令

```bash
python3 scripts/main.py --case examples/positive --out /tmp/g01-out
python3 eval/metrics.py --case examples/positive --out /tmp/g01-out
python3 examples/selftest.py
```

## 为什么是"确定性转换"而不是"调模型重画"

题面要求"系列图风格统一 + 原有科学内容完整保留 + 素材对应关系可复用"。
让生图模型重画一张示意图，最容易破坏的恰好是**标签文字、对象数量和几何关系**——
而这些是本赛道的硬评分点。本包选择只重写外观属性（fill/stroke/stroke-width/rx/font-*），
几何与文字一字不动，于是"内容保真"变成结构性保证，并且可以逐图机检（`content_preserved`）。
模型请求数恒为 0（见 `result.json.runtime.model_requests`），同输入必然同输出。

## 实现三分

### 实现要点

- **Design token / 样式配置化**：把颜色、字号、线宽抽成 `style_profile.json` 的 token。
- **只改表现层**：SVG 的 `fill/stroke/font-*` 与几何属性分离，应用样式时只修改表现属性。
- **机检式验收**：把评分维度写成脚本、跑出 pass/fail + 证据。

### 主要模块

- `scripts/svgcore.py`：**不依赖 cairosvg/rsvg/inkscape** 的 SVG 子集解析 + 栅格化。
  3× 超采样后 LANCZOS 降采样；中英混排按字符类别分段取字体（中文字体常缺 `µ ° ²`，
  不分段会出现豆腐块——这是实测发现后改的）。
- `scripts/style.py`：role 推断（`data-role` → `role` → `class` → `id` 去数字后缀），
  profile 规范化与 `profile_id`（内容 sha256）计算，`asset_map` 从产物反推 primitive。
- `scripts/checks.py`：10 个机检项，其中 `content_preserved` 用"文本多重集 + 几何属性指纹 +
  元素计数"三重比对，`profile_reusable` 用 profile_id 复算，都是可在不信任 result.json
  的前提下重跑的。
- `scripts/spec.py`：用例字段别名解析（`figures/images/series`、`style/theme/design_system` 等），
  缺关键字段立即 `blocked`，不猜默认值。

### 未验证（明确没做/没跑过）

1. **真实隐藏用例的字段命名**：只用本包自造的正负例跑过。平台的 `case.json` 若用
   完全不同的键名（例如 `panel_list`、`colorway`），`spec.py` 的别名表可能没覆盖，
   会返回 `figures_missing` 或 `palette_missing` 而不是硬猜——正确但不可用，需补别名。
2. **非本包生成的 SVG**：`<mask>`、`<clipPath>`、滤镜、渐变、`<use>` 会被跳过，
   `notes` 里记 `unsupported-element:xxx`。这类图稿的 PNG 预览可能与真实渲染不一致
   （SVG 本身仍是对的）。**未用真实期刊图稿验证过**。
3. **字体度量差异**：文字宽度按本机字体（Arial / Hiragino Sans GB）测量；
   若平台容器只有 DejaVu 或 Noto，换行位置与 `text_within_canvas` 的边界判断会有 ±几 px 漂移。
4. **`style.palette` 里 `_stroke` 后缀角色**：这是本包自定义约定，平台的用例不会这么写，
   届时描边颜色只能靠"中性灰容差"通过，属于弱通过而非强验证。
5. **写盘上限**：`selftest.py` 会统计包内文本文件数与总体积（当前 15 个文本文件 / 约 100KB），
   但没有在 Harbor 容器里实测挂载行为。

## 目录

```
SKILL.md                      技能入口（YAML frontmatter: name/description/version）
references/output-contract.md 产物字段与格式
scripts/main.py               入口：--case/--out/--profile
scripts/spec.py               用例解析与别名
scripts/style.py              profile 解析、SVG 重写、asset_map
scripts/checks.py             10 项机检
scripts/svgcore.py            SVG 子集解析 / 序列化 / 栅格化
scripts/resultkit.py          result.json / run.log / journal.jsonl
eval/rubric.json              评分维度 → 检查项映射
eval/metrics.py               从产物重算 + 与 result.json 对账
examples/positive/            正例：2 张图 + case.json
examples/negative_palette_incomplete/   负例：必需对象缺配色
examples/negative_unknown_asset/        负例：绑定到不存在的素材
examples/negative_bitmap_figure/        负例：位图图稿
examples/selftest.py          真实调用入口的端到端自测
GITHUB_URL.txt                公开作品链接
```

## 本轮可复核迭代（1.0.4）

SVG 内容保真未比较元素数量，transform 未纳入外观/几何一致性属性。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-c6011c12 python3 examples/content_count_test.py
python3 examples/content_count_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（1.0.5）

- 新增 `scripts/audit.py`（独立产物复核）与 `scripts/gain_tool.py`（measure/compare/inject）。
- 新增 `examples/audit_gain_test.py`（10 项本地检查，非官方评分）。

```bash
python3 examples/audit_gain_test.py
python3 examples/selftest.py
```
