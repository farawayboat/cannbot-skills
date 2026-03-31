---
name: mc2-stage2-aclnn
description: MC2 新算子 Stage2：实现 op_api/aclnn 直调接口
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-stage2
  stage: 2
---

# Stage 2: ACLNN 接口实现

> **参考**:
> - 内部规范：`references/REFERENCE.md`（命名规范、目录结构）
> - 本地文档：`asc-devkit/docs/api/context/assert.md`（单算子 API 调用场景）
> - 本地文档：`asc-devkit/docs/api/context/ICPU_RUN_KF.md`（算子核函数调用样例）
> - 本地文档：`asc-devkit/docs/api/context/README.md`（API 文档索引）
> - 项目文档：`docs/zh/develop/aicore_develop_guide.md`（aclnn 适配）

## 阶段目标
实现 `op_api` 层的 ACLNN 直调接口，包括头文件声明、实现、文档和示例代码。

## 框架参考

- 优先参考 `references/skeleton/new_op/` 中的 `op_api/`、`docs/`、`examples/` 骨架
- 再按照本文件要求补齐接口声明、实现和示例
- 默认保持 skeleton 的构建框架不变，不主动修改 `CMakeLists.txt`

## 阶段关注点

- 先核对两段式接口定义，再开始写实现
- 先明确输入输出、workspace、错误码和边界条件
- 文档和示例必须与接口保持一致
- 头文件路径必须与同级 `mc2/` 正式算子风格一致，避免误引用 `experimental/` 下同名头文件

## 阶段开始确认

- 是否按 skeleton 的默认 `op_api/docs/examples` 框架执行？
- 是否有额外的接口参数、错误码或示例要求？
- 是否有需要优先处理的边界条件？

## 建议调用能力

- `ascendc-docs-search`：查找两段式接口、官方示例和已有 ACLNN 实现
- `ascendc-api-best-practices`：核对参数约束、判空、错误码、workspace 规则

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `aclnn_func_name` | 是 | `aclnnMyNewOperator` |
| `input_params` | 是 | `aclTensor* input, const float scale` |
| `output_params` | 是 | `aclTensor* output` |
| `error_handling` | 是 | `return ACLNN_ERR_PARAM` |

## 允许修改范围
- `mc2/<op_name>/op_api/` - ACLNN 接口实现
- `mc2/<op_name>/tests/examples/` - 示例代码
- `mc2/<op_name>/docs/` - API 文档
- `mc2/<op_name>/README.md` - 使用说明

## 禁止事项
- ❌ 禁止修改 op_host/op_tiling/kernel
- ❌ 禁止修改其他算子目录

## 必须产出
1. `op_api/aclnn_<op_name>.h` - 接口声明
2. `op_api/aclnn_<op_name>.cpp` - 接口实现
3. `docs/aclnn<OpClass>.md` - API 文档
4. `tests/examples/test_aclnn_<op_name>.cpp` - 示例代码

## 执行步骤
1. 实现 `aclnn_<op_name>.h`（两段式接口：GetWorkspaceSize + 执行函数）
2. 实现 `aclnn_<op_name>.cpp`（参数校验 + 调用逻辑）
3. 更新 `docs/aclnn<OpClass>.md`
4. 更新 `tests/examples/test_aclnn_<op_name>.cpp`

## 接口实现风格规范
- 推荐包含头文件：
  - 算子主声明（aclnn_xxx.h）
  - CANN 基础（acl/acl.h）、常用安全/类型/日志依赖（securec.h、op_mc2.h、op_mc2_def.h、aclnn_kernels/common/op_error_check.h、opdev/common_types.h、opdev/op_log.h）
  - 如分布式/量化需求增加 hccl_util.h、matmul_util.h 等
- 标准内容结构：
```
/**
 * 版权与 License 头部
 */
/*!
 * \file aclnn_xxx.cpp
 * \brief 算子接口实现简述
 */
#include "aclnn_xxx.h"
#include "acl/acl.h"
#include "op_mc2.h"
#include "op_mc2_def.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/common_types.h"
#include "opdev/op_log.h"
// #include "securec.h" // 量化/字符串安全需求
// #include "hccl_util.h" // 通信需求
using namespace op;
#ifdef __cplusplus
extern "C" {
#endif
// 可选: 匿名namespace - 静态dtype列表等
extern aclnnStatus aclnnInnerXxxGetWorkspaceSize(...);
extern aclnnStatus aclnnInnerXxx(...);
aclnnStatus aclnnXxxGetWorkspaceSize(...) {
    OP_CHECK_NULL(..., return ACLNN_ERR_PARAM_NULLPTR);
    // ...参数判空
    return aclnnInnerXxxGetWorkspaceSize(...);
}
aclnnStatus aclnnXxx(...) {
    OP_CHECK_NULL(..., return ACLNN_ERR_PARAM_NULLPTR);
    // ...参数判空
    return aclnnInnerXxx(...);
}
#ifdef __cplusplus
}
#endif
```
- 规范要点：
  - 所有导出接口均做参数判空（建议用 OP_CHECK_NULL 宏）、必要时日志
  - 只负责参数整合与分层调度，实际功能由 inner 层完成
  - 接口全部包裹于 extern "C"，C++/C 完美兼容
  - 头文件分层排列，选用覆盖主流需求；个性化代码结构（如辅助类型/静态支持表），统一放在 using namespace 后匿名空间
  - 文件风格及注释，完全对齐现有主流算子最佳实践便于后续较验和自动化生成
  - 对 MC2 公共头文件，优先使用显式正式路径，如 `common/utils/op_mc2.h`、`common/utils/op_mc2_def.h`，避免使用可能命中 `experimental/` 的歧义短路径

## 完成清单格式
```markdown
## Stage 2 完成

### 修改文件
- mc2/<op_name>/op_api/aclnn_<op_name>.h ✅
- mc2/<op_name>/op_api/aclnn_<op_name>.cpp ✅
- mc2/<op_name>/docs/aclnn<OpClass>.md ✅
- mc2/<op_name>/tests/examples/test_aclnn_<op_name>.cpp ✅

### 待实现（后续 Stage）
- ⏸️ op_host/op_tiling: Stage 3
- ⏸️ op_kernel: Stage 4
```

## 阶段检查清单

- [ ] 是否确认两段式接口
- [ ] 是否明确输入输出参数
- [ ] 是否处理 workspace 与错误码
- [ ] 是否更新 API 文档
- [ ] 是否更新示例代码
