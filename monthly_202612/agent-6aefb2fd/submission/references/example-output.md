# 真实公共数据演示与合成边界测试

公开来源 https://archive.ics.uci.edu/static/public/53/iris.zip ，使用bezdekIris.data的150行。
这是本地公共数据接口演示，正式案例仍须按现场文件和任务重新执行。

四个测量特征→标准化5近邻分类，seed17、分层20%留出。重复保留原规则，训练集内median/mean/SD拟合。

{
  "method": "standardized knn baseline",
  "train_n": 120,
  "test_n": 30,
  "accuracy": 1.0,
  "labels": [
    "Iris-setosa",
    "Iris-versicolor",
    "Iris-virginica"
  ],
  "confusion_matrix": [
    [
      10,
      0,
      0
    ],
    [
      0,
      10,
      0
    ],
    [
      0,
      0,
      10
    ]
  ]
}

独立从逐条预测重算accuracy，与statistics一致；从训练源行独立重算均值，与model.json一致。两次独立执行统计结果一致。

实际PNG与逐条作图数据保存在本地日志链接的实跑目录，正式产物由运行时生成。

合成回归y=2x+1留出R²为1；两独立组差值为-2、SE按样本方差独立复算一致。缺分组行从比较中剔除并报告。SQLite SELECT成功，DELETE被拒且源库哈希不变。

未测官方基础Agent质量/耗时对照，不把本地演示accuracy称为赛事分数。
