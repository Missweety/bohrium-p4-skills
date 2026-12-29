# Worklog

## Round 3 — 机制补齐（v2.0.0）

评审可依次核对输出结构、执行记录、自动检查、基准对照及数据来源。

### 改了什么

1. **输入层**：新增 `scripts/input_discovery.py`，支持三种调用形态；
2. **执行层**：启动即写 `result.json` 骨架；新增 `journal.jsonl`、`budget.json`、
3. **校验层**：新增 `scripts/svg_verify.py`，9 项机检写入 `verify_report.json` 并计入 `checks`。
4. **图稿层**：SVG 改为 `layer-axes/data/labels/legend` 四层，数据对象带唯一 id 与 `data-series`。
5. **基准层**：`bench/` 用内联期望替代 5 个 gold 文件，真实执行 5 用例并与朴素基线对比。
6. **夹具层**：新增注入缺陷 F1（无坐标框）、F2（meta 缺 y 范围），自测从 5 例扩到 7 例。
7. **交付层**：新增 `scripts/pack.py`（zip + sha256 + 上限核对）、`examples/run_example.sh`、

### 为什么

- 题面为人工评审、无自动分：可复核性比"多写文档"更能影响判断。
- 真实输入布局未知：目录形态与候选拒绝能避免"找不到文件就崩"。
- 位图→数值本身有误差：用基线与哈希把"我们做了什么"和"做到了什么程度"分开。

### 未解决

见 README 的"未验证"七条；核心仍是缺一张真实赛题图。

## Round 2 — 按 4 条维度重建（v1.0.0）

从 `challenge-83d4f050` 的 SVG 生成结构起步，补像素标定、颜色分离、CSV 契约与 17 个拒绝码；
5 个合成夹具，自测 5/5。

## Round 1 — 契约分析

读 `challenge-c429b75d` 题面，确认入口与三产物，标出 `result.json` 字段未定义；
放弃 xrd-60bd1981（R4 依赖渲染器），改用本题。
