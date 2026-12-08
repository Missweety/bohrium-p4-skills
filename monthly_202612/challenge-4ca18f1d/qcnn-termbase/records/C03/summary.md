# C03 术语库

收录 7 条，待补证 1 条。

- QML-01 量子卷积神经网络 / quantum convolutional neural network。这里限定为量子卷积和池化的架构；仅把量子层接到经典 CNN 中不自动属于这种结构。
- QML-02 量子神经网络 / quantum neural network。在该英文论文里采用可训练参数化量子线路口径；不同文章可能给出更宽定义。
- QML-03 参数化量子线路 / parameterized quantum circuit。线路结构、输入相关参数与训练参数要分别记录；参数化线路本身不保证已经训练。
- QML-04 振幅编码 / amplitude encoding。振幅与测量概率不同。维度压缩和制备线路成本应分别讨论。
- QML-05 角度编码 / angle encoding。引用结果时要记录旋转轴、特征缩放和重复层数；混合角度编码还含其他编码机制。
- QML-06 量子池化层 / pooling layer。在 QCNN 语境中译为量子池化层。电路实现随论文而异，不能直接等同经典最大池化。
- QML-N-e351f517b8 量子特征映射 / quantum feature map。范围限于数据表示。利用这些态定义核函数属于后续计算，特征映射本身不证明量子优势。

- 待补证：优势外推 (missing_evidence)
