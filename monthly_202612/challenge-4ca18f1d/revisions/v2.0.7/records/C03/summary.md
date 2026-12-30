# C03 术语库

收录 7 条，待补证 1 条。

- QML-01 量子卷积神经网络 / quantum convolutional neural network。这里限定为量子卷积和池化的架构；仅把量子层接到经典 CNN 中不自动属于这种结构。
- QML-02 量子神经网络 / quantum neural network。在该英文论文里采用可训练参数化量子线路口径；不同文章可能给出更宽定义。
- QML-03 参数化量子线路 / parameterized quantum circuit。线路结构、输入相关参数与训练参数要分别记录；参数化线路本身不保证已经训练。
- QML-04 振幅编码 / amplitude encoding。振幅与测量概率不同。维度压缩和制备线路成本应分别讨论。
- QML-05 角度编码 / angle encoding。引用结果时要记录旋转轴、特征缩放和重复层数；混合角度编码还含其他编码机制。
- QML-06 量子池化层 / pooling layer。在 QCNN 语境中译为量子池化层。电路实现随论文而异，不能直接等同经典最大池化。
- QML-N-e351f517b8 量子特征映射 / quantum feature map。范围限于数据表示。利用这些态定义核函数属于后续计算，特征映射本身不证明量子优势。

- 别名待核对：QML-01 QCNN
- 别名待核对：QML-02 QNN
- 别名待核对：QML-03 PQC
- 别名待核对：QML-04 AE

- 待补证：优势外推 (missing_evidence)

## 证据与维护记录

### QML-01 量子卷积神经网络
由分层量子卷积和池化构成的量子模型，分类变体末端从测量获得预测所需信息。
- en-qcnn · E01 · 标题：Quantum convolutional neural network
- zh-qcnn · Z02 · 中文摘要：量子卷积神经网络

### QML-02 量子神经网络
借助参数化量子操作表示可训练映射的一类机器学习模型。
- en-qnn · E01 · §II A，定义 QNN 段：quantum neural network
- zh-qnn · Z04 · 中文摘要：变分量子算法和量子神经网络

### QML-03 参数化量子线路
由带可调参数的量子操作构成的线路，其输出随参数变化。
- en-pqc · E01 · §II A，ansatz 段：parameterized quantum circuit
- zh-pqc · Z02 · 中文关键词：参数化量子线路
- zh-pqc-alias · Z04 · 参数化量子电路段：引入了参数化量子电路

### QML-04 振幅编码
把经归一化的经典向量分量写入量子态在给定基下的概率振幅。
- en-amplitude · E01 · §II C.1，小节标题：Amplitude encoding
- zh-amplitude · Z04 · 数据编码段：高压缩率的振幅编码

### QML-05 角度编码
根据经典特征设置量子门旋转角，从而制备输入相关的量子态。
- en-angle · E01 · 表 III 标题，PDF 第 9 页：angle encoding, dense encoding, and hybrid
- zh-angle · Z02 · 中文摘要：采用角度编码

### QML-06 量子池化层
量子卷积阶段后减少下一层有效量子通道数的电路阶段。
- en-pooling · E01 · §III A，Fig. 3 附近：the pooling layer
- zh-pooling · Z03 · 图3图题：量子池化层的量子线路

### QML-N-e351f517b8 量子特征映射
将经典输入映射到希尔伯特空间中的量子态表示。
- en-feature · E02 · 摘要，第1句：a quantum feature map
- zh-feature · Z04 · 量子数据编码挑战段：高效的量子特征映射

- 自动记录 / normalize_name / applied 

- M1 / clarify / applied 

- M2 / merge / applied 

- M3 / dedup_sources / applied 

- M4 / clarify / applied 

- M5 / add / applied 

- M6 / check_access / pending source_unavailable_no_inference
