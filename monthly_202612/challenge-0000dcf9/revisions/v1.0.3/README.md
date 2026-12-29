# G03 局部修改与连续版本保护 — 参赛包

玻尔 2026-12 月赛「科研绘图」赛道，题 ID `challenge-0000dcf9`。

```bash
python3 scripts/main.py --case examples/positive --out /tmp/g03-out
python3 eval/metrics.py --case examples/positive --out /tmp/g03-out
python3 examples/selftest.py
```

## 设计取舍

题面两个硬要求：**只改指定部分**、**每轮接在指定底图上**。两者都靠"事后检查"是保不住的
（保护区可能已经被涂掉、底图可能已经选错），所以做成执行链路里的硬约束：

1. **预检先行**：所有轮次的底图 id、版本链、区域边界、变更类型、素材文件先在内存里全过一遍，
   任何一项不合格 → `blocked`，磁盘上不留半成品（`outputs=[]` 是事实）。
2. **区域即边界**：所有像素运算只在 target 矩形内进行，越界不裁剪直接拒绝。
3. **保护区整块回贴**：改完把 protect 区域从底图 `paste` 回来，再由检查逐像素比对。
4. **版本链**：第 N 轮 `base` 必须等于第 N-1 轮输出 id，否则 `stale_base_version`。

模型请求恒为 0，同输入必然同输出；`version_chain.json` 里每版都有 sha256，可逐级复核。

## 实现三分

### 实现要点

- **区域限定 + 掩膜回贴**：只编辑选区，并将结果按掩膜合成回原图。
- **亮度比着色**：保留原图明暗层次再换色相。
- **内容哈希做版本指纹**：用 SHA-256 记录编辑前后的内容指纹。

### 主要模块

- `scripts/pixels.py`：四种确定性修改（`fill_color`/`replace_color`/`hatch`/`shape`/`asset_replace`）
  + 保护区回贴 + 对照图 + 差异图。两处实测踩坑后改的：
  - 最初用"与背景的亮度差"当对象覆盖率，会把区域内的膜背景一起染红（实测改动像素 = 100% 区域、
    均值色被冲淡到距离 120）；改成"以区域中心众数色为对象色 + 色距阈值"后，改动像素 ≈ 圆面积，
    均值色距离 ≈ 20。
  - `hatch` 同样从"覆盖率"改到"色距"，否则斜纹会铺满整个方形区域而不是只覆盖目标对象。
- `scripts/checks.py`：**自己重建版本链**再逐轮比像素，不读 `edit_log.json` 的自述；
  另外检查"此前各轮目标区域的均值漂移"，防止后一轮把前一轮的改动覆盖掉。
- `scripts/main.py` 的预检阶段：把"能不能做"和"做"分开，保证 blocked 时没有半成品。

### 未验证（明确没做/没跑过）

1. **真实用例是位图 PNG**：夹具底图是 SVG（便于文本化提交），脚本对 PNG 直接读、对 SVG 先栅格化。
   PNG 路径只在代码里走过一遍（selftest 的对照图输出是 PNG），**没有用真实照片级图稿验证**。
2. **目标对象与背景同色系**：`fill_color` 依赖"区域中心色 + 色距阈值"，若对象是浅灰、背景也是浅灰，
   会整片改掉。此时需要用例给 `from_color`；这个失败模式没有夹具覆盖。
3. **`asset_replace`**：代码路径存在（缩放贴入），但**没有夹具**，也没验证过带透明通道的素材。
4. **`shape` 覆盖**：会把区域内清成背景再画形状，区域内其他对象会被覆盖（已在 SKILL.md 声明），
   未做"覆盖前自动保护"。
5. **平台字段命名**：别名覆盖 `rounds/edits/steps`、`target/object/region`、`protect/keep/preserve` 等；
   未收录的键名会返回 `rounds_missing` 而不是硬猜。

## 目录

```
SKILL.md                     技能入口
references/output-contract.md 产物字段、修改类型与版本规则
scripts/main.py              入口（预检 + 逐轮执行）
scripts/spec.py              用例解析、区域校验
scripts/pixels.py            像素运算与对照图
scripts/checks.py            6 项机检（重建版本链）
scripts/svgcore.py           SVG 子集与栅格化
scripts/resultkit.py         result.json / 日志
eval/rubric.json             评分维度映射
eval/metrics.py              从 PNG 重算 + 与 result.json 对账
examples/positive/           正例：base_v1.svg + 两轮连续修改
examples/negative_stale_base/            负例：第 2 轮仍挂 v1
examples/negative_region_out_of_bounds/  负例：区域越界
examples/negative_unsupported_change/    负例：渐变材质（未实现）
examples/selftest.py         真实调用入口的端到端自测
GITHUB_URL.txt               公开作品链接
```
