---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 8.6 Cache热力图
pages: 253-254
---

## 8.6 Cache热力图


●
带宽斜线：指图中与屋顶线相交的斜线，其与纵轴的交点取决于理论最大带宽。
当理论最大带宽乘以算术强度小于NPU理论最大计算性能时，能达到的最大算力
随算术强度的增加而线性增长。
说明
屋顶线和带宽斜线组合成算子能达到的理论最大算力，可以概括为min（NPU理论最大计
算性能，理论最大带宽*实际算术强度）。
●
实际运行坐标点的参数构成请参见表8-8。
表8-8 实际运行坐标点简介
坐标参数
简介
带宽（Bandwidth）
该单元/通路的理论最大带宽。
算术强度（Arithmetic Intensity）
算子实际运行时的算术强度，即横轴
坐标值。
性能（Performance）
算子实际运行时的计算性能，即纵轴
坐标值。
性能百分比（Performance Ratio）
算子实际运行时的计算性能与当前数
据量下的理论最大计算性能比值，即
图中a/b的百分比。

Roofline分析视图分析算子的性能百分比，并提供以下客观分析结果：
●
算子性能百分比大于80%时，按照所在区域进行提示，有以下两种情况。
–
Compute Bound：计算瓶颈。
–
Memory Bound：内存瓶颈。
●
算子性能百分比小于80%，Bound类型为Latency Bound，有以下三种情况：
–
若最大的pipeline ratio小于80%，提示latency bound:pipeline caused。
–
若最大的pipeline ratio大于80%，需识别最大pipeline ratio的类型。
▪
若最大pipeline ratio的类型是compute pipeline (cube ratio、vector
ratio、scalar ratio)，提示latency bound:compute caused。
▪
若最大pipeline ratio的类型是memory pipeline(MTE1 ratio、MTE2
ratio、MTE3 ratio)，提示latency bound:memory caused。
8.6 Cache 热力图
针对用户程序Kernel函数内的L2 Cache访问情况，msProf工具可以记录并通过
MindStudio Insight工具进行可视化呈现Cache热力图，该热力图可显示对应指令信
息，以便用户优化L2Cache命中率，从而优化算子程序。
8 算子调优（msProf）

说明
●
若要使用MindStudio Insight进行查看时，需要单独安装MindStudio Insight软件包，具体下
载链接请参见《MindStudio Insight工具用户指南》的“安装与卸载”章节。
●
将visualize_data.bin文件导入MindStudio Insight的具体操作请参考导入性能数据
《MindStudio Insight工具用户指南》的“算子调优 > 导入性能数据”章节。
●
MindStudio Insight具体操作和详细字段解释请参考《MindStudio Insight工具用户指南》
的“算子调优 > 缓存（Cache）”章节。
●
添加-g编译选项会在生成的二进制文件中附带调试信息，建议限制带有调试信息的用户程序
的访问权限，确保只有授权人员可以访问该二进制文件。
●
若不使用llvm-symbolizer组件提供的相关功能，输入msProf的程序编译时不包含-g即可，
msProf工具则不会调用llvm-symbolizer组件的相关功能。
●
Cache热力图功能不适用于Atlas 推理系列产品。
●
MC2算子和LCCL算子均不支持生成8.6 Cache热力图。
图8-5 Cache 热力图
●
Hit展示Cacheline的命中情况，Miss展示Cacheline未命中情况，以便用户分析
L2Cache的使用情况，
●
在缓存（Cache）界面，选择命中和未命中事件图，单击放大，在放大的事件图中
右键单击所选内存单元格，选择“显示指令”，可跳转至源码（Source）界面，
并高亮显示相关指令行。
图8-6 Cacheline 对应的算子代码热点图
说明
若要使用Cache热力图跳转至算子代码热点图功能，需参考msprof op配置，提前进行配
置。
8 算子调优（msProf）