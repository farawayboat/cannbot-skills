---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 8.5 Roofline瓶颈分析图
pages: 250-252
---

## 8.5 Roofline瓶颈分析图


●
提供核间负载分析图（Core Occupancy），以数据窗格的方式呈现各物理单核的
耗时、总数据吞吐量及Cache命中率，帮助开发人员提升物理核的使用效率。
说明
●
仅Atlas A3 训练系列产品/Atlas A3 推理系列产品和Atlas A2 训练系列产品/Atlas A2
推理系列产品支持该功能。
●
具体展示的核数与实际使用的硬件有关。
●
Roofline瓶颈分析图（Roofline）：具体介绍请参见8.5 Roofline瓶颈分析图。
●
提供计算负载分析（Compute Workload Analysis），以柱状图和数据表格的方
式呈现计算负载数据，帮助开发人员分析Cube/Vector计算资源是否得到了充分利
用。
●
提供内存负载分析（Memory Workload Analysis），支持展示MTE各通路的活跃
带宽值（未开启动态插桩不显示Cube上的MTE1和MTE2通路的活跃带宽）。通过
内存热力图和数据窗格，直观呈现各通路的请求数、搬运带宽与利用率。帮助开
发人员分析可能存在瓶颈的通路。
说明
●
数据窗格呈现的内容会随算子类型而变化。
●
活跃带宽值的功能不适用于Atlas 推理系列产品。
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品暂不支持峰值（最大带宽占比）展示。
8.5 Roofline 瓶颈分析图
通过msprof op生成的visualize_data.bin文件可通过MindStudio Insight进行可视化呈
现，Roofline瓶颈分析图可构建出处理器的性能模型，然后利用该性能模型快速评估出
算子的理论性能极限，协助开发者快速识别瓶颈类型。
说明
●
若要使用MindStudio Insight进行查看时，需要单独安装MindStudio Insight软件包，具体下
载链接请参见《MindStudio Insight工具用户指南》的“安装与卸载”章节。
●
将visualize_data.bin文件导入MindStudio Insight的具体操作请参考导入性能数据
《MindStudio Insight工具用户指南》的“算子调优 > 导入性能数据”章节。
●
MindStudio Insight具体操作请参考《MindStudio Insight工具用户指南》的“算子调优 >
详情（Details）”章节。
硬件支持情况
通过msprof op生成的visualize_data.bin文件可导入MindStudio Insight进行可视化呈
现，并针对不同的硬件以及算子类型会生成不同的Roofline分析视图。
●
Atlas 推理系列产品的Roofline瓶颈分析图中仅有内存单元视图。
8 算子调优（msProf）

图8-2 Atlas 推理系列产品 Roofline 瓶颈分析图
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品和Atlas A2 训练系列产品/Atlas
A2 推理系列产品根据算子类型不同而产生不同的视图，具体请参见表8-7。
图8-3 Atlas A3 训练系列产品/Atlas A3 推理系列产品和Atlas A2 训练系列产品/
Atlas A2 推理系列产品 Roofline 瓶颈分析图
8 算子调优（msProf）

表8-7 Atlas A3 训练系列产品/Atlas A3 推理系列产品和Atlas A2 训练系列产品/
Atlas A2 推理系列产品支持Roofline 视图情况列表
Roofline视图类
型
Vector算子
Cube算子
Mix算子
GM/L2视图
√
√
√
Vector内存单元视
图
√
-
√
Vector内存通路视
图
√
-
√
Vector Pipeline视
图
√
-
√
Cube内存单元视
图
-
√
√
Cube内存通路视
图
-
√
√
Cube Pipeline视
图
-
√
√

功能介绍
每个单元/通路的Roofline性能分析结果由横轴、纵轴、屋顶线、带宽斜线和实际运行
坐标点组成，具体请参见图8-4。
图8-4 Roofline 示意图
●
横轴：代表算术强度（Arithmetic Intensity），即某一单元或通路中总的浮点运
算次数与总的访存数据量之比，单位为Ops/Byte。
●
纵轴：表示计算性能（Performance），即每秒可执行的浮点操作数，单位为
TOps/s。
●
屋顶线：指图中顶部的水平线，代表NPU的理论最大计算性能。无论算术强度如
何提高，应用的实际性能都不可能超过硬件上限。
8 算子调优（msProf）