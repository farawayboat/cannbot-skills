# Step 1 参数定义 — Prompt 指南

> 主 agent 自行执行，不涉及子 agent 调用。

## 任务目标

从算子仓的多个信息源提取完整参数信息，结构化为 `s1_参数定义.yaml`，作为 Step 2~6 的基础输入。

## 信息源优先级

**严格按以下优先级读取，冲突时以高优先级为准：**

1. **def.cpp**（`op_host/*_def.cpp`）— 最高优先级，运行时注册信息
   - 参数命名使用注册名称；提取所有 INPUT/OUTPUT/ATTR，包括 aclnn 未暴露的参数
   - `required` 字段严格按 def.cpp 的 `ParamType(REQUIRED/OPTIONAL)` 判定；aclnn md 描述的 nullptr 支持（"当传入nullptr时该参数无效"）属于运行时可选行为，不改变 `required` 取值
2. **aclnn md** — 仅补充约束信息（形状/类型/存在性依赖），不定义参数
   - aclnn 未暴露的参数必须从 def.cpp 获取
3. **IR proto.h**（`op_graph/*.proto.h`）— 最低优先级，印证一致性
4. **用户提供的额外文件**（Step 0 收集）— 仅在源 1~3 均缺失时使用

## def.cpp 提取规则

### 平台配置降级

目标平台有专属 `AddConfig("platform", config_xxx)` 时用该配置，否则用无参数 `AddConfig("platform")` 上方的通用配置。

### dtype 提取（列向量对齐）

多列配置按**列**对齐提取，同列各参数 dtype 构成一组合法组合，去重后写入：

```
def.cpp 三列配置：
  x1:   [FLOAT16,  FLOAT,   BFLOAT16]  ┐
  x2:   [FLOAT16,  FLOAT,   BFLOAT16]  │ 列1: (f16,f16,f16) 合法组合
  y:    [FLOAT16,  FLOAT,   BFLOAT16]  │ 列2: (f32,f32,f32) 合法组合
  rstd: [FLOAT,    FLOAT,   FLOAT   ]  ┘ 列3: (bf16,bf16,bf16) 合法组合
```

固定 dtype 的参数（如 rstd 固定 float32）只有单一 dtype。

### default_value 提取

仅对 `required=false` 的 Attribute，提取 `.AttrType(OPTIONAL)` 之后的类型方法参数：

| def.cpp 写法 | 提取值 | 说明 |
|-------------|--------|------|
| `.AttrType(OPTIONAL).Float(1e-6)` | `1e-6` | 有参数→提取 |
| `.AttrType(OPTIONAL).Float()` | 不提取 | 无参数→跳过 |
| `.AttrType(OPTIONAL).Int(2)` | `2` | Int 类型 |
| `.AttrType(OPTIONAL).Bool(true)` | `true` | Bool 类型 |

无 `AttrType(OPTIONAL)` 标记时不提取。提取后写入 s1 的 `default_value` 字段（与 `required`、`attr_type` 同级）。

## 执行流程

```
Step 1.1  按信息源优先级读取所有参数信息（含 aclnn md 约束，供 Step 2 使用）
Step 1.2  按 parameter-definition.md 规范结构化为 YAML（含 def.cpp 所有参数，包括 aclnn 未暴露的）
Step 1.3  运行 validate_param_def.py → s1_参数定义.yaml
```

## 参考资料

| 文件 | 用途 |
|------|------|
| `parameter-definition.md` | s1 YAML 结构规范（Tensor/Scalar/Attribute 字段定义、value_range 三层确定法、attr_type 映射） |
| `scripts/validate_param_def.py` | s1 校验脚本 |

## 自检清单

完成 Step 1 后，逐项确认以下检查项，全部通过后才可进入 Step 2。发现问题就修，修完再确认。

| # | 检查项 | 验证方式 |
|---|--------|---------|
| 1 | 参数完整性：s1 包含 def.cpp 所有 INPUT/OUTPUT/ATTR（包括 aclnn 未暴露的参数） | 对比 def.cpp 参数名与 s1 `parameters[].name` |
| 2 | dtype 正确性：与目标平台 aicoreConfig 匹配（含降级回退） | 对比 s1 dtype 与 def.cpp 配置列 |
| 3 | 列向量对齐：同列各参数 dtype 构成合法组合 | 检查各参数 dtype 数组长度一致 |
| 4 | Attribute 子类型：枚举 `is_enum:true`+value；范围 `is_enum:false`+value_range | 检查 `is_enum` 字段与结构一致性 |
| 5 | `required` 正确性：每个参数的 `required` 与 def.cpp 的 `ParamType(REQUIRED/OPTIONAL)` 一致；aclnn md 的 nullptr 描述不影响 required 取值 | 对比 def.cpp ParamType 与 s1 `required` 字段 |
| 6 | `validate_param_def.py` 通过（退出码 0，无 ERROR） | 执行脚本 |
| 7 | 约束信息已收集：aclnn md 约束已记录供 Step 2 使用 | 主 agent 确认 |
| 8 | 产出物已写入输出目录 | 文件存在性检查 |
