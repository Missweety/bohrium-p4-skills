# 拒绝码与措辞

`status=blocked` 时必须带 `reason.code`。下表是全部可出现的码、触发条件，以及拒绝时**没有**写出的产物。

| code | 触发条件 | 产物 | 汇报时要说明 |
|---|---|---|---|
| `input_missing` | 输入路径不存在，或未提供任何输入 | 无 | 缺哪个路径 |
| `input_ambiguous` | 目录内多个 meta/图片候选，或只给一个文件路径 | 无 | 列出全部候选名 |
| `meta_missing` | 目录内找不到 meta.json，或路径不存在 | 无 | 找过哪些名字 |
| `meta_unparsable` | 非合法 JSON，或顶层不是对象 | 无 | 解析错误原文 |
| `meta_axis_missing` | 找不到 x 或 y 轴信息 | 无 | 缺哪个轴 |
| `meta_axis_range_missing` | 轴没有 min/max 或 range | 无 | 缺哪个轴的范围；**不要**改用图像刻度自行推定 |
| `meta_axis_range_invalid` | min=max、min>max 已交换后仍异常，或对数轴下限 ≤0 | 无 | 非法值原文 |
| `meta_series_missing` | 没有 series/legend 数组 | 无 | 无可分离依据 |
| `meta_series_invalid` | 系列不是对象、缺名称、名称重复 | 无 | 第几个系列 |
| `meta_series_color_missing` | 系列缺颜色字段 | 无 | 哪个系列 |
| `meta_series_color_invalid` | 颜色无法解析 | 无 | 原始值 |
| `image_missing` | 图片路径不存在 | 无 | 路径 |
| `image_unreadable` | 解码失败 | 无 | 异常类型 |
| `image_too_small` | 任一边 < 40 像素 | 无 | 实际尺寸 |
| `plot_frame_incomplete` | 长深色直线不足，且 meta 无 plot_area | 无 | 检测到几条横线/竖线、用了哪些阈值 |
| `plot_frame_too_small` | 检测到的框小于 50x40 像素 | 无 | 实际框尺寸 |
| `series_color_collision` | 两系列颜色 RGB 距离 < 12 | 无 | 是哪两个系列、距离 |
| `no_series_pixels` | 框内没有匹配任何声明颜色的像素 | 无 | 容差、可能的图例/曲线颜色不一致 |
| `no_series_extracted` | 有像素但所有系列都没形成点 | 无 | 可能只有图例色块 |

## 措辞要求

- 引用 `detail` 原文，不概括成“图片有问题”。
- 明确写出“未生成 data.csv / figure.svg”，不要让读者以为产物存在。
- 给出可执行的下一步，例如“请提供含 min/max 的 meta.json”或“请确认两条曲线的颜色不是同色”。
- 不得在 blocked 后用相邻案例的结果顶替，也不得手工补一个近似 CSV。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `status=success` |
| 1 | `status=partial`（产物已生成，但有降级项） |
| 2 | `status=blocked`（result.json 已写出，产物未生成） |
| 3 | 参数数量不对或输出目录不可创建 |
