# 使用说明

## 本轮可复核迭代（1.2.5）

数字按出现次数核对，重复数值丢失会被标记。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/number_multiplicity_test.py
python3 examples/selftest.py
```


## v1.2.6 使用与复核

先检查 segment_issues 中的空原文、缺失或重复段号。再查 bounds_changed 与 uncertainty_changes，逐段核对比较符号及均值和误差的配对。即使数字总数不变，10 ± 2 被改成 2 ± 10 也会进入复核。markers_added 显示原文没有的图表编号。自然语言改写的比较关系及复杂公式仍需人工复查。
