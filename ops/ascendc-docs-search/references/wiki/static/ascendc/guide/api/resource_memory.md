---
title: AscendC 资源管理API（内存与缓冲区）
ID: wiki_static_ascendc_guide_api_resource_memory
tags: [ascendc, api, resource, memory, tpipe, tbuf, spm, workspace]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/TPipe.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetTPipePtr.md", "raw/static/ascendc/asc-devkit/docs/api/context/TBufPool.md", "raw/static/ascendc/asc-devkit/docs/api/context/TBuf.md", "raw/static/ascendc/asc-devkit/docs/api/context/InitSpmBuffer.md", "raw/static/ascendc/asc-devkit/docs/api/context/WriteSpmBuffer.md", "raw/static/ascendc/asc-devkit/docs/api/context/ReadSpmBuffer.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetUserWorkspace.md", "raw/static/ascendc/asc-devkit/docs/api/context/SetSysWorkSpace.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetSysWorkSpacePtr.md", "raw/static/ascendc/asc-devkit/docs/api/context/AllocTensor.md", "raw/static/ascendc/asc-devkit/docs/api/context/FreeTensor.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 资源管理API（内存与缓冲区）

资源管理API管理 AI Core 各级存储资源：全局内存框架（TPipe）、Buffer池（TBufPool/TBuf）、溢出暂存（SpmBuffer）、Workspace管理、以及 Tensor 分配释放（AllocTensor/FreeTensor）。所有接口均为 `__aicore__` 内联函数。

## API 总览

| 接口 | 功能 | 类型 |
|------|------|------|
| TPipe | 全局内存框架容器类（含13个子API） | 容器类 |
| GetTPipePtr | 获取全局唯一TPipe指针 | 函数 |
| TBufPool | UB/L1 Buffer池管理容器类（含5个子API） | 容器类 |
| TBuf | 单Buffer操作类（含Get/GetWithOffset） | 容器类 |
| AllocTensor | 从队列分配 LocalTensor | 函数 |
| FreeTensor | 释放 LocalTensor 回队列 | 函数 |
| InitSpmBuffer | 初始化溢出暂存区（workspace或L1） | 函数 |
| WriteSpmBuffer | 将数据暂存到SpmBuffer | 函数 |
| ReadSpmBuffer | 从SpmBuffer读回数据 | 函数 |
| GetUserWorkspace | 获取用户Workspace指针 | 函数 |
| SetSysWorkSpace | 设置系统Workspace指针 | 函数 |
| GetSysWorkSpacePtr | 获取系统Workspace指针 | 函数 |

## TPipe 容器类

TPipe 是全局内存管理框架，包含以下子API：

| 子API | 功能 |
|-------|------|
| TPipe() | 构造函数 |
| Init() | 初始化TPipe |
| Destroy() | 销毁TPipe |
| InitBuffer() | 为队列分配Buffer空间 |
| Reset() | 重置TPipe状态 |
| AllocEventID | 分配事件ID |
| ReleaseEventID | 释放事件ID |
| FetchEventID | 获取事件ID |
| GetBaseAddr | 获取Buffer基地址 |

```cpp
auto* pipe = GetTPipePtr();  // 获取全局唯一TPipe指针
pipe->InitBuffer<VECIN>(queue1, bufferNum, bufferSize);
```

## AllocTensor / FreeTensor

```cpp
// 非原地分配（返回新Tensor）
template <typename T> LocalTensor<T> AllocTensor();

// 原地分配（传入已有Tensor引用）
template <typename T> void AllocTensor(LocalTensor<T>& tensor);

// 释放
template <typename T> void FreeTensor(LocalTensor<T>& tensor);
```

- **非原地**：depth≠0，返回值内容可能包含随机值
- **原地**：depth=0，直接填充已有Tensor
- 同一 TPosition 连续 AllocTensor 数量：**A2/A3/Kirin ≤ 8**
- 必须与 FreeTensor 配对使用

## SpmBuffer 溢出暂存

当 UB/L1 空间不足时，可将数据暂存到 workspace 或 L1 Buffer：

```cpp
// 初始化（暂存到workspace）
template <typename T> void InitSpmBuffer(const GlobalTensor<T>& workspace, int32_t bufferSize);

// 初始化（暂存到L1）— 仅 950PR/DT、Kirin
void InitSpmBuffer(int32_t bufferSize);

// 写入（连续模式）
template <typename T> void WriteSpmBuffer(LocalTensor<T>& writeBuffer, int32_t writeSize, int32_t writeOffset = 0);

// 写入（非连续模式，DataCopyParams）
template <typename T> void WriteSpmBuffer(LocalTensor<T>& writeBuffer, const DataCopyParams& copyParams, int32_t writeOffset = 0);

// 读回（对称结构）
template <typename T> void ReadSpmBuffer(LocalTensor<T>& readBuffer, int32_t readSize, int32_t readOffset = 0);
```

- **InitSpmBuffer(L1模式)** 不支持 A2/A3，仅 950PR/DT/Kirin
- 暂存到 L1 时 writeSize/writeOffset 需 32字节对齐
- 拷贝不可超出初始化的 bufferSize

## Workspace 管理

```cpp
// 设置系统workspace（融合算子/Kernel直调场景）
void SetSysWorkSpace(GM_ADDR workspace);

// 获取系统workspace指针（Matmul等高阶API需要传入）
__gm__ uint8_t* __gm__ GetSysWorkSpacePtr();

// 获取用户workspace指针
GM_ADDR GetUserWorkspace(GM_ADDR workspace);
```

- host侧需先 `GetLibApiWorkSpaceSize` 获取系统workspace大小
- 融合算子/Kernel直调(HAVE_WORKSPACE)时框架自动 SetSysWorkSpace

## 约束说明

- 同一 TPosition 连续 AllocTensor ≤ 8（A2/A3/Kirin）
- SpmBuffer L1模式不支持 A2/A3
- AllocTensor/FreeTensor 必须配对
- workspace 大小需 host侧预先计算

## 与其他API的关系

- 队列管理 TQue/TQueBind 见 [[wiki/static/ascendc/guide/api/resource_queue.md]]
- 数据搬运见 [[wiki/static/ascendc/guide/api/data_copy.md]]
- LocalTensor 数据结构见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/TPipe.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetTPipePtr.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TBufPool.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TBuf.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AllocTensor.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/FreeTensor.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/InitSpmBuffer.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/WriteSpmBuffer.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ReadSpmBuffer.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetUserWorkspace.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetSysWorkSpace.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetSysWorkSpacePtr.md]]