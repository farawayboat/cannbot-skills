# aclnnMatmulBf16

## 产品支持情况

| 产品 | 是否支持 |
| :----------------------------------------- | :------:|
| <term>Ascend 950PR/Ascend 950DT</term> | √ |
| <term>Atlas A3 训练系列产品/Atlas A3 推理系列产品</term> | × |
| <term>Atlas A2 训练系列产品/Atlas A2 推理系列产品</term> | × |
| <term>Atlas 200I/500 A2 推理产品</term> | × |
| <term>Atlas 推理系列产品</term> | × |
| <term>Atlas 训练系列产品</term> | × |

> **说明**: 本算子基于 Blaze tensor_api 路径实现，tensor_api routing 表仅在 DAV_3510（Ascend950）架构上有完整特化。其他架构的 routing 表可能落到空实现，因此当前仅支持 Ascend950PR/Ascend950DT。

## 功能说明

- 接口功能：完成 bfloat16 矩阵乘法计算，支持通过 transA/transB 属性控制输入矩阵的转置。
- 计算公式：

  当 transA=false, transB=false 时：

  $$C_{mn} = \sum_{k} A_{mk} \cdot B_{kn}$$

  当 transA=true, transB=false 时：

  $$C_{mn} = \sum_{k} A_{km} \cdot B_{kn}$$

  当 transA=false, transB=true 时：

  $$C_{mn} = \sum_{k} A_{mk} \cdot B_{nk}$$

  当 transA=true, transB=true 时：

  $$C_{mn} = \sum_{k} A_{km} \cdot B_{nk}$$

- 累加精度：L0C 内部累加使用 float32，最终通过 Fixpipe cast 输出为 bfloat16。

## 函数原型

每个算子分为两段式接口，必须先调用"aclnnMatmulBf16GetWorkspaceSize"接口获取计算所需 workspace 大小以及包含了算子计算流程的执行器，再调用"aclnnMatmulBf16"接口执行计算。

```cpp
aclnnStatus aclnnMatmulBf16GetWorkspaceSize(
  const aclTensor  *A,
  const aclTensor  *B,
  const aclScalar  *transA,
  const aclScalar  *transB,
  aclTensor        *C,
  uint64_t         *workspaceSize,
  aclOpExecutor    **executor)
```

```cpp
aclnnStatus aclnnMatmulBf16(
  void           *workspace,
  uint64_t        workspaceSize,
  aclOpExecutor  *executor,
  aclrtStream     stream)
```

## aclnnMatmulBf16GetWorkspaceSize

- **参数说明**

  <table style="table-layout: fixed; width: 1500px"><colgroup>
  <col style="width: 180px">
  <col style="width: 120px">
  <col style="width: 300px">
  <col style="width: 350px">
  <col style="width: 250px">
  <col style="width: 100px">
  <col style="width: 100px">
  <col style="width: 100px">
  </colgroup>
  <thead>
    <tr>
      <th>参数名</th>
      <th>输入/输出</th>
      <th>描述</th>
      <th>使用说明</th>
      <th>数据类型</th>
      <th>数据格式</th>
      <th>维度(shape)</th>
      <th>非连续Tensor</th>
    </tr></thead>
  <tbody>
    <tr>
      <td>A（aclTensor*）</td>
      <td>输入</td>
      <td>表示左矩阵，对应公式中A。当transA=false时shape为[M,K]，当transA=true时shape为[K,M]。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16。</li><li>必须为2维Tensor。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2</td>
      <td>√</td>
    </tr>
    <tr>
      <td>B（aclTensor*）</td>
      <td>输入</td>
      <td>表示右矩阵，对应公式中B。当transB=false时shape为[K,N]，当transB=true时shape为[N,K]。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16，与A的数据类型保持一致。</li><li>必须为2维Tensor。</li><li>K维度必须与A的K维度相等。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2</td>
      <td>√</td>
    </tr>
    <tr>
      <td>transA（aclScalar*）</td>
      <td>输入</td>
      <td>表示是否对矩阵A进行转置，对应公式中的transA标志。</td>
      <td><ul><li>数据类型为BOOL。</li><li>默认值为false。</li></ul></td>
      <td>BOOL</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>transB（aclScalar*）</td>
      <td>输入</td>
      <td>表示是否对矩阵B进行转置，对应公式中的transB标志。</td>
      <td><ul><li>数据类型为BOOL。</li><li>默认值为false。</li></ul></td>
      <td>BOOL</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>C（aclTensor*）</td>
      <td>输出</td>
      <td>表示输出矩阵，对应公式中C。shape为[M,N]，其中M、N由A、B的shape和transA/transB推导得出。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16。</li><li>必须为2维Tensor。</li><li>shape必须为[M,N]，其中M为A的有效行数，N为B的有效列数。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2</td>
      <td>√</td>
    </tr>
    <tr>
      <td>workspaceSize（uint64_t*）</td>
      <td>输出</td>
      <td>返回需要在Device侧申请的workspace大小。</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>executor（aclOpExecutor**）</td>
      <td>输出</td>
      <td>返回op执行器，包含了算子计算流程。</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
  </tbody></table>

- **返回值**

  aclnnStatus：返回状态码，具体参见[aclnn返回码](../../../docs/context/aclnn返回码.md)。

  第一段接口完成入参校验，出现以下场景时报错：

  <table style="table-layout: fixed; width: 1000px"><colgroup>
  <col style="width: 300px">
  <col style="width: 150px">
  <col style="width: 550px">
  </colgroup>
  <thead>
    <tr>
      <th>返回值</th>
      <th>错误码</th>
      <th>描述</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>ACLNN_ERR_PARAM_NULLPTR</td>
      <td>161001</td>
      <td>A、B、C、transA、transB存在空指针。</td>
    </tr>
    <tr>
      <td rowspan="4">ACLNN_ERR_PARAM_INVALID</td>
      <td rowspan="4">161002</td>
      <td>A或B的数据类型不在支持的范围之内（仅支持BFLOAT16）。</td>
    </tr>
    <tr>
      <td>A和B的数据类型不匹配（必须同为BFLOAT16）。</td>
    </tr>
    <tr>
      <td>A或B的shape维度不在支持的范围之内（仅支持2维）。</td>
    </tr>
    <tr>
      <td>A和B的K维度不匹配（A和B在K方向的维度必须相等）。</td>
    </tr>
  </tbody></table>

## aclnnMatmulBf16

- **参数说明**

  <table style="table-layout: fixed; width: 1000px"><colgroup>
  <col style="width: 180px">
  <col style="width: 120px">
  <col style="width: 700px">
  </colgroup>
  <thead>
    <tr><th>参数名</th><th>输入/输出</th><th>描述</th></tr>
  </thead>
  <tbody>
    <tr><td>workspace</td><td>输入</td><td>在Device侧申请的workspace内存地址。</td></tr>
    <tr><td>workspaceSize</td><td>输入</td><td>在Device侧申请的workspace大小，由第一段接口aclnnMatmulBf16GetWorkspaceSize获取。</td></tr>
    <tr><td>executor</td><td>输入</td><td>op执行器，包含了算子计算流程。</td></tr>
    <tr><td>stream</td><td>输入</td><td>指定执行任务的Stream。</td></tr>
  </tbody></table>

- **返回值**

  aclnnStatus：返回状态码，具体参见[aclnn返回码](../../../docs/context/aclnn返回码.md)。

## 约束说明

- 确定性说明：aclnnMatmulBf16默认确定性实现。Cube MAC 阵列累加顺序固定，相同输入必定产生相同输出。
- 本算子仅支持 Ascend950PR/Ascend950DT（DAV_3510架构）。其他架构因 tensor_api routing 表未提供有效特化，暂不支持。
- A 和 B 均为 2 维 tensor，不支持广播和 batch 维度。
- A 和 B 的 dtype 必须同为 BFLOAT16，不支持混合精度输入。
- M、N、K 建议 16 对齐以获得最佳性能；非对齐场景由 Tiling 引擎自动补齐尾块。
- 内部累加精度为 float32，输出通过 Fixpipe cast 到 bfloat16。
- <term>Ascend 950PR/Ascend 950DT</term>：不支持 4:2 稀疏格式。

## 调用示例

> 示例代码占位，待开发阶段代码完成后补充。

```Cpp
// 示例代码占位，待开发阶段补充
```