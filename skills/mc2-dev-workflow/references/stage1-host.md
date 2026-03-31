---
name: mc2-stage1-host
description: MC2 新算子 Stage1：基于 skeleton 创建目录、完成命名替换，并实现 op_host 的 def/infershape
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-stage1
  stage: 1
---

# Stage 1: Host 层基础搭建

> **参考**:
> - 内部规范：`references/REFERENCE.md`（命名规范、目录结构、Skeleton 使用）
> - 本地文档：`asc-devkit/docs/api/context/README.md`（API 文档索引）
> - 本地文档：`asc-devkit/docs/api/context/构造及析构函数.md`、`asc-devkit/docs/api/context/PlatformAscendC简介.md`（平台信息与 Host 侧 Tiling 相关能力）
> - 项目文档：`docs/zh/develop/aicore_develop_guide.md`（工程创建、算子定义）

## 阶段目标
基于 `references/skeleton/new_op` 模板创建新算子目录，完成文件重命名和占位符替换，实现 `op_host` 层的 `def`。`infershape` 仅在 `need_graph=true` 时保留并实现。

## 框架参考

- 优先按 `references/skeleton/new_op/` 的目录结构和文件骨架生成代码框架
- 再按照本文件的阶段要求补齐命名、删除项和 Host 层实现
- 默认保持 skeleton 的目录框架和 `CMakeLists.txt` 不变，除非用户明确要求调整

## 阶段关注点

- 先确认模板是否匹配算子场景
- 先确认目录结构和命名映射，再做文件生成
- 若涉及图模式或架构分支，先明确是否保留对应目录

## 阶段开始确认

- 是否按 skeleton 的默认目录框架执行？
- 是否允许保留图模式或架构分支相关目录？
- 是否有其他特殊约束需要优先处理？

## 建议调用能力

- `ascendc-docs-search`：查找目录规范、算子定义示例、模板骨架用法
- `ascendc-task-focus`：记录待确认事项、阶段遗留问题、目录清理清单

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `template_op` | 是 | `all_gather_matmul` |
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `input_desc` | 是 | `input: [batch, hidden] float32` |
| `output_desc` | 是 | `output: [batch, hidden] float32` |
| `attrs_desc` | 否 | `group: str, scale: float` |
| `need_graph` | 否 | `false`（默认） |
| `need_arch_split` | 否 | `false`（默认） |

## 允许修改范围
- `mc2/<op_name>/` - 新建算子目录及所有子目录
- `mc2/CMakeLists.txt` - 需用户确认

## 禁止事项
- ❌ 禁止实现 tiling/kernel/op_api 逻辑
- ❌ 禁止臆造宏定义或接口
- ❌ 禁止修改其他算子目录

## 必须产出
1. 目录结构（复制 skeleton 并重命名，按需删除）
2. `op_host/<op_name>_def.cpp` - 算子定义完成
3. `README.md` - 基本信息填充
4. `docs/aclnn<OpClass>.md` - API 文档骨架

## 可选文件（根据输入决定保留）

### 图模式相关（`need_graph=true` 时保留）
```
op_host/<op_name>_infershape.cpp
op_graph/
├── <op_name>_proto.h
├── <op_name>_gen_task.cpp
└── fallback_<op_name>.cpp
```

### 架构特定相关（`need_arch_split=true` 时保留）
```
op_kernel/
├── arch32/
│   └── <op_name>_arch32.cpp
└── arch35/
    └── <op_name>_arch35.cpp
```

### 其他可选文件
```
op_api/<op_name>_util.h            # 工具函数（按需）
op_api/<op_name>_util.cpp
```

## 执行步骤

### 1. 复制 skeleton
```bash
    cp -r references/skeleton/new_op mc2/<op_name>
```

### 2. 重命名文件
按 REFERENCE.md 映射表重命名所有文件。

### 3. 替换占位符
- `new_op` → `<op_name>`
- `NewOp` → `<OpClass>`
- `NEW_OP` → `<OP_NAME>`

### 4. 实现核心文件
- 实现 `<op_name>_def.cpp`
- 若 `need_graph=true`，实现 `<op_name>_infershape.cpp`
- 更新 README.md 和文档

### 5. 清理不需要的文件

**检查清单**：

| 条件 | 需要删除的文件/目录 |
|------|---------------------|
| `need_graph=false` | `op_host/<op_name>_infershape.cpp`、`op_graph/` 整个目录 |
| `need_arch_split=false` | `op_kernel/arch32/`、`op_kernel/arch35/` |
| 不需要工具函数 | `op_api/<op_name>_util.h`、`op_api/<op_name>_util.cpp` |

**输出清理确认**：

```markdown
## 待清理文件

根据您的输入：
- need_graph: false
- need_arch_split: false

以下文件/目录将被删除：
- [ ] mc2/<op_name>/op_host/<op_name>_infershape.cpp
- [ ] mc2/<op_name>/op_graph/（整个目录）
- [ ] mc2/<op_name>/op_kernel/arch32/
- [ ] mc2/<op_name>/op_kernel/arch35/
- [ ] mc2/<op_name>/op_api/<op_name>_util.h
- [ ] mc2/<op_name>/op_api/<op_name>_util.cpp

是否确认删除？（yes/no）
```

**执行删除**（用户确认后）：
```bash
rm -f mc2/<op_name>/op_host/<op_name>_infershape.cpp
rm -rf mc2/<op_name>/op_graph
rm -rf mc2/<op_name>/op_kernel/arch32
rm -rf mc2/<op_name>/op_kernel/arch35
rm -f mc2/<op_name>/op_api/<op_name>_util.h
rm -f mc2/<op_name>/op_api/<op_name>_util.cpp
```

## 完成清单格式

```markdown
## Stage 1 完成

### 算子信息
- op_name: <op_name>
- OpClass: <OpClass>
- need_graph: <true/false>
- need_arch_split: <true/false>

### 新建文件
- mc2/<op_name>/（完整目录）
- mc2/<op_name>/op_host/<op_name>_def.cpp ✅

### 保留的可选文件
- op_host/<op_name>_infershape.cpp: <保留/已删除>
- op_graph/: <保留/已删除>
- op_kernel/arch32/: <保留/已删除>
- op_kernel/arch35/: <保留/已删除>

### 待实现（后续 Stage）
- ⏸️ op_api: Stage 2
- ⏸️ op_host/<op_name>_tiling.cpp: Stage 3
- ⏸️ op_kernel: Stage 4
- ⏸️ 编译验证: Stage 5
```

## 阶段检查清单

- [ ] 是否确认模板适配性
- [ ] 是否确认使用 `references/skeleton/new_op/` 作为唯一默认模板基线
- [ ] 是否确认目录和命名映射
- [ ] 是否明确 need_graph / need_arch_split
- [ ] 是否产出 def.cpp
- [ ] 是否产出 infershape 框架或明确删除
- [ ] 是否记录需保留的可选文件
