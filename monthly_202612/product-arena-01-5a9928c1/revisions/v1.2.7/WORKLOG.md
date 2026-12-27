# 工作记录

## 本轮可复核迭代（1.2.5）

译文数字按集合而非出现次数比较，重复数值丢失可通过。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/product-arena-01-5a9928c1 python3 examples/number_multiplicity_test.py
python3 examples/number_multiplicity_test.py
python3 examples/selftest.py
```

