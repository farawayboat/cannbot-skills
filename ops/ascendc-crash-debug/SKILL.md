---
name: ascendc-crash-debug
description: Ascend C 算子卡死/崩溃调试技能。用于处理程序无法运行完的场景：(1) 程序卡死/挂起/超时，Kernel 无响应，(2) 程序崩溃（Segmentation Fault、Abort），(3) Buffer 冲突/死锁导致的核心挂起，(4) 需要解析 plog 日志定位卡死/崩溃位置。触发关键词：卡死、挂起、超时、崩溃、hang、crash、deadlock、Segmentation Fault、Abort、Kernel hang、内存越界、plog。
---

# Ascend C 算子卡死/崩溃调试

系统化调试 Ascend C 算子无法运行完的问题，包括程序卡死/挂起、Kernel超时、程序崩溃。

## 快速诊断

```
程序无法运行完
    │
    ├─ 程序崩溃？
    │   ├─ 启用 coredump → ulimit -c unlimited
    │   ├─ 生成 core 文件 → 运行程序
    │   └─ GDB 分析 → gdb <exe> <core> → bt / bt full / info locals
    │
    └─ 程序卡死？
        ├─ 查看 plog 日志 → 定位卡死位置
        ├─ 检查 Buffer 配对 → AllocTensor/FreeTensor
        ├─ 检查同步 → EnQue/DeQue 配对
        └─ Kernel 调试 → AscendC::PRINTF / DumpTensor / msDebug
```

## 症状-原因速查表

| 症状 | 可能原因 | 诊断方向 |
|------|----------|----------|
| **程序卡死/超时** | Buffer 未释放 / 死锁 | 检查 AllocTensor/FreeTensor 配对、EnQue/DeQue 配对 |
| **核心超时/挂起** | Buffer 冲突/死锁 | 检查 Alloc / Free 配对 |
| **Segmentation Fault** | 空指针解引用 / 内存越界 | GDB 分析 coredump → bt 查看调用栈 |
| **Abort** | 断言失败 / 异常终止 | GDB 分析 coredump → 检查断言条件 |
| **栈溢出** | 递归过深 / 大数组 | 检查 Kernel 内数组大小 |
| **aic error** | 内存访问越界 / 非对齐访问 | 检查 DataCopy 长度、32B 对齐 |
| **AIV 卡死** | 跨核同步缺失 | 检查 CrossCoreWaitFlag 对应 SetFlag |
| **drain 卡死** | 未发送 AIV→AIC flag | 检查 flag 发送链路 |

## 调试工具速查

| 工具 | 用途 | 使用 |
|-----|------|------|
| `plog日志` | 查看运行时日志 | `ls $HOME/ascend/log/debug/plog/` |
| `parse_plog.py` | 日志解析 | `python3 scripts/parse_plog.py [plog_file]` |
| `ASCEND_SLOG_PRINT_TO_STDOUT=1` | 日志打屏 | 实时查看日志 |
| `ulimit -c unlimited` | 启用 coredump | 程序崩溃时生成 core 文件 |
| `gdb <exe> <core>` | 分析 coredump | 定位崩溃位置和调用栈 |
| `AscendC::PRINTF` | Kernel内打印 | 在卡死点位前打日志缩小范围 |
| `DumpTensor` | 打印tensor内容 | 验证数据搬运是否完成 |
| `msDebug` | 单步调试 | 复杂卡死/越界问题 |

## 调试流程

### 场景1：程序崩溃（Segmentation Fault / Abort）

```
1. ulimit -c unlimited                     # 启用 coredump
2. 运行程序，等待生成 core 文件
3. gdb <executable> <core_file>            # GDB 分析
4. bt full                                  # 查看完整调用栈
5. frame N                                  # 切换到崩溃帧
6. info locals / p variable                 # 检查变量值
7. 定位根因（空指针/越界/栈溢出）
```

### 场景2：程序卡死/超时

```
1. 开启 plog 日志（ASCEND_SLOG_PRINT_TO_STDOUT=1 或查看 plog 文件）
2. 使用 parse_plog.py 解析日志
3. 分析超时/卡死位置
4. AscendC::PRINTF 缩小范围
5. 检查 Buffer / 同步 / 死锁
```

### 场景3：Buffer 冲突/死锁

```
1. 搜索代码中所有 AllocTensor / FreeTensor
2. 确认每个 AllocTensor 都有对应 FreeTensor（尤其循环内）
3. 搜索所有 EnQue / DeQue，确认配对
4. 搜索跨核同步 API（CrossCoreWaitFlag / SetFlag），确认信号成对
```

## 详细资源

- **[crash_workflow.md](references/crash_workflow.md)**：卡死/崩溃详细调试流程（Kernel挂起、Coredump、Buffer问题）
- **[parse_plog.py](scripts/parse_plog.py)**：plog 日志解析脚本（自动识别错误/超时/崩溃）
- **[ascendc-env-check skill](skill:ascendc-env-check)**：环境变量配置指南

> 如果遇到 aclnn 错误码（161xxx/361xxx/561xxx），请使用 [ascendc-runtime-debug skill](../ascendc-runtime-debug/SKILL.md) 进行错误码排查。
