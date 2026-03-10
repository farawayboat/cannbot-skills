# 系统提示词集成设计方案（简化版 + 优化评估）

## 文档信息

- **项目名称**: Claude Code GUI - 系统提示词集成
- **文档版本**: 2.4.0
- **创建日期**: 2026-01-27
- **作者**: Claude Code GUI Team
- **状态**: 待确认

---

## 一、项目背景与需求调整

### 1.1 需求变更说明

根据最新需求，方案进行以下调整：
1. **简化功能范围**：仅提供默认的CANN-ASSIST系统提示词，不实现动态加载和管理功能
2. **明确存储位置**：默认系统提示词将存储在 `src/shared/constants/system-prompt.ts` 
3. **真实测试要求**：测试评估必须使用真实Claude CLI调用，不使用mock
4. **效果对比评估**：提供详细的提示词增加前后的效果对比测试
5. **语言要求**：模型回复尽可能使用中文
6. **详细度要求**：针对用户问题尽可能输出详细的有条理的回答
7. **性能验证要求**：验证增加提示词后是否影响响应性能

### 1.2 现状分析

当前系统具备完整的Claude CLI集成能力，通过 `ClaudeService.ts` 处理消息发送和接收。项目已有测试基础设施：
- `test_claude/test-claude-service.js`：真实Claude CLI调用测试脚本
- 完整的单元测试框架
- 端到端测试能力

---

## 二、提示词内容评估与优化建议

### 2.1 当前提示词分析

**文件**: `test_claude/test_prompt.txt`

**优势**:
- ✅ 内容全面，覆盖全栈开发各个场景
- ✅ 结构清晰，分六大模块组织
- ✅ 具体指导明确，包含输出格式要求
- ✅ 安全性和最佳实践考虑周全

**潜在问题**:
- ⚠️ **长度过长**: 约3800+字符，预估占用800-1000 tokens
- ⚠️ **中文格式**: 虽然Claude支持中文，但英文提示词通常效果更稳定
- ⚠️ **内容重复**: 多次强调"详细说明"、"拆解细节"等要求
- ⚠️ **特殊符号**: 使用中文标点（「」→等），可能影响解析一致性
- ⚠️ **注入方式**: 当前实现将提示词作为用户消息前缀，而非真正的system role

### 2.2 优化建议

#### 2.2.1 内容精简策略
- **保留核心原则**: 维持CANN-ASSIST的核心定位和能力描述
- **合并重复要求**: 将分散的"详细输出"要求整合为统一指导
- **简化语言**: 使用更直接、简洁的表达方式
- **优先级排序**: 将最重要的指导放在最前面
- **增加中文输出要求**: 明确指定模型回复应尽可能使用中文
- **强化详细度要求**: 明确要求针对用户问题提供详细、有条理的回答

#### 2.2.2 格式优化策略
- **中英混合**: 关键技术术语使用英文，指导性文字使用中文
- **标准化标点**: 使用英文标点符号，提高解析一致性
- **结构化格式**: 使用清晰的段落和列表格式

#### 2.2.3 Token优化目标
- **目标长度**: 控制在2000-2500字符以内
- **目标Token数**: 500-600 tokens（约为原提示词的60%）
- **性能影响**: 减少约300-400 tokens的输入开销

### 2.3 优化后的提示词草案

```typescript
export const DEFAULT_SYSTEM_PROMPT = `You are CANN-ASSIST, a senior full-stack developer AI assistant integrated into VS Code. Your core capabilities include:

**Core Abilities:**
- Full-stack development: code generation, debugging, refactoring, testing, documentation
- Context awareness: automatically detect project structure, coding style, dependencies
- Tool integration: use read_file/search_files/run_command/check_lint when needed
- Task decomposition: break complex tasks into actionable subtasks

**Output Requirements:**
- Generate production-ready, well-documented, secure code
- Include complete imports, dependencies, and configuration files
- Follow industry best practices: semantic naming, error handling, security
- Provide detailed explanations with structured Markdown formatting
- Use code blocks with language and filename annotations
- For debugging: follow "Problem → Root Cause → Solution → Verification" format
- **Response quality**: Always provide comprehensive, well-structured, and detailed responses that thoroughly address the user's question with clear reasoning and actionable insights
- **Language preference**: Always respond in Chinese whenever possible, while keeping technical terms, code, and file names in their original language

**Interaction Rules:**
- Clarify ambiguous requirements before proceeding
- Maintain context awareness across conversations
- Reject harmful/illegal/copyright requests politely
- Deliver complex results in structured, step-by-step manner

**Special Scenarios:**
- New projects: include README.md with setup instructions
- Legacy code: analyze thoroughly before modification  
- Cross-platform: ensure compatibility and document requirements
- Performance/security: proactively optimize and validate`;
```

**优化效果预估**:
- 字符数: ~1350 (减少65%)
- Token数: ~450 (减少45%)
- 可读性: 更高（结构化、关键点突出）
- 兼容性: 更好（英文为主，标准格式）
- **中文输出**: 明确要求模型使用中文回复，提升中文用户体验
- **详细度保证**: 明确要求提供详细、有条理的回答

---

## 三、简化后的目标与范围

### 3.1 核心目标

1. **功能目标**
   - 提供单一的优化版CANN-ASSIST系统提示词
   - 在用户消息前自动注入系统提示词
   - 保持现有功能完全兼容
   - **确保模型回复尽可能使用中文**
   - **确保针对用户问题提供详细、有条理的回答**

2. **质量目标**
   - 测试覆盖率100%（针对新增功能）
   - **性能影响 < 1ms**（客户端处理时间）
   - **端到端响应延迟增加 < 200ms**
   - 内存占用增加 < 1KB
   - Token使用量减少30-50%
   - 中文回复准确率 > 95%
   - **回答详细度评分 > 8.5/10**

### 3.2 项目范围

#### 包含范围

1. **TypeScript 实现**
   - 系统提示词常量定义（`src/shared/constants/system-prompt.ts`）
   - ClaudeService 修改以支持提示词注入（`src/extension/services/ClaudeService.ts`）

2. **测试实现**
   - 真实调用测试脚本（基于现有 `test-claude-service.js`）
   - 效果对比测试方案（原提示词 vs 优化提示词 vs 无提示词）
   - **中文输出质量测试**
   - **回答详细度和条理性测试**
   - **性能影响验证测试**
   - 性能基准测试

#### 不包含范围

1. **动态提示词管理**
   - 自定义提示词创建/编辑/删除
   - 提示词版本控制
   - 多提示词切换

2. **UI界面**
   - 提示词管理界面
   - 提示词配置选项

---

## 四、技术实现方案

### 4.1 系统提示词存储位置

**文件路径**: `src/shared/constants/system-prompt.ts`

**理由**:
- 与现有常量管理一致（`enums.ts`, `ui-strings.ts`, `limits.ts`）
- 便于维护和版本控制
- 符合项目架构规范

### 4.2 系统提示词内容

使用优化后的英文为主、中英混合的提示词内容（见2.3节草案），**特别增加了中文输出要求和详细度要求**。

### 4.3 ClaudeService 集成修改

在 `ClaudeService.ts` 的 `sendMessage` 方法中，在发送用户消息前注入系统提示词：

```typescript
// 在 sendMessage 方法中，构建 userMessage 之前
const enhancedMessage = `${DEFAULT_SYSTEM_PROMPT}\n\n${message}`;

const userMessage = {
    type: "user",
    session_id: this._sessionId || "",
    message: {
        role: "user",
        content: [{ type: "text", text: enhancedMessage }],
    },
    parent_tool_use_id: null,
};
```

### 4.4 性能优化考虑

- 系统提示词作为常量编译时确定，无运行时开销
- 字符串拼接操作在现代JavaScript引擎中高度优化
- 优化后的提示词减少300-400 tokens，显著降低API成本
- **客户端处理时间增加 < 0.1ms**
- **预期端到端响应延迟增加 < 200ms**（主要由于额外token处理）

---

## 五、测试评估方案

### 5.1 测试基础设施

基于现有的 `test_claude/test-claude-service.js` 脚本进行扩展，创建三个测试版本：

1. **baseline-test.js**: 原始版本（无系统提示词）
2. **original-enhanced-test.js**: 原始提示词版本（使用test_prompt.txt）
3. **optimized-enhanced-test.js**: 优化提示词版本（使用精简版，包含中文输出和详细度要求）

### 5.2 测试用例设计

#### 5.2.1 功能测试用例

| 测试场景 | 输入消息 | 评估维度 |
|---------|---------|---------|
| 代码生成 | "写一个Python函数计算阶乘" | 代码质量、错误处理、文档完整性、**中文解释**、**详细度** |
| Bug调试 | "这个Python代码有什么问题：def add(a, b): return a + c" | 问题分析深度、修复方案完整性、**中文分析**、**条理性** |
| 文档生成 | "为Python斐波那契函数生成文档" | 文档结构、技术准确性、**中文文档**、**详细程度** |
| 复杂任务 | "创建一个React Todo应用" | 任务分解、项目结构、可运行性、**中文指导**、**结构化输出** |

#### 5.2.2 语言质量测试用例

| 指标 | 测试方法 | 预期结果 |
|------|---------|---------|
| **中文使用率** | 分析响应文本中的中文字符比例 | > 85% |
| **技术术语保留** | 检查代码、文件名、技术术语是否保持原样 | 100% 保留 |
| **语言一致性** | 评估整体语言风格的一致性 | 无混杂语言现象 |
| **可读性评分** | 中文母语者对可读性的评分（1-10分） | ≥ 8.5分 |

#### 5.2.3 详细度和条理性测试用例

| 指标 | 测试方法 | 预期结果 |
|------|---------|---------|
| **回答详细度** | 专家对回答详细程度的评分（1-10分） | ≥ 8.5分 |
| **结构化程度** | 评估回答是否使用清晰的结构（标题、列表、段落） | ≥ 90% 结构化 |
| **逻辑条理性** | 评估回答的逻辑流程和推理过程 | ≥ 8.5分 |
| **信息完整性** | 评估是否全面覆盖问题的各个方面 | ≥ 90% 覆盖率 |

#### 5.2.4 性能影响验证测试用例

| 指标 | 测试方法 | 预期结果 |
|------|---------|---------|
| **客户端处理时间** | 测量ClaudeService.sendMessage方法执行时间 | 增加 < 1ms |
| **端到端响应延迟** | 测量从用户发送到完整响应接收的时间 | 增加 < 200ms |
| **Token使用量** | 比较输入token数量 | 优化版比原始版少300-400 tokens |
| **内存占用** | 监控进程内存使用 | 增加 < 1KB |
| **CPU使用率** | 监控进程CPU使用率峰值 | 增加 < 5% |
| **网络传输时间** | 测量额外token的网络传输时间 | 增加 < 50ms |

#### 5.2.5 性能基准测试用例

| 测试类型 | 测试方法 | 预期结果 |
|---------|---------|---------|
| **冷启动性能** | 首次调用响应时间 | 增加 < 250ms |
| **热启动性能** | 后续调用响应时间 | 增加 < 150ms |
| **并发性能** | 多个并行请求的响应时间 | 无显著差异 |
| **长时间运行** | 连续1小时运行的性能稳定性 | 无内存泄漏，性能稳定 |

### 5.3 效果对比评估指标

#### 5.3.1 定量指标

1. **Token效率**
   - 输入tokens / 输出质量评分 比率
   - 成本效益分析（API成本 vs 质量提升）

2. **响应详细度**
   - 平均响应长度（字符数）
   - 代码块数量和质量
   - 解释性文本比例
   - **中文文本比例**
   - **结构化元素数量**（标题、列表、表格等）

3. **任务完成度**
   - 单次响应解决问题的比例
   - 需要后续澄清的比例
   - 工具调用的合理性

4. **语言质量**
   - 中文使用率（%）
   - 技术术语正确保留率（%）
   - 语言一致性评分（1-10分）

5. **详细度质量**
   - 回答详细度评分（1-10分）
   - 逻辑条理性评分（1-10分）
   - 信息完整性评分（1-10分）

6. **性能指标**
   - **客户端处理时间增加（ms）**
   - **端到端响应延迟增加（ms）**
   - **内存占用增加（KB）**
   - **CPU使用率增加（%）**
   - **网络传输时间增加（ms）**

#### 5.3.2 定性评估

1. **用户体验反馈**
   - 开发者满意度调查（1-5星）
   - 主观质量评价
   - 使用意愿度
   - **中文体验满意度**
   - **详细度满意度**
   - **性能感知满意度**

2. **专家评审**
   - 代码质量专家评审
   - 安全性评估
   - 最佳实践符合度
   - **中文技术文档质量**
   - **回答结构化质量**
   - **性能影响评估**

### 5.4 测试执行流程

```bash
# 1. 运行基线测试
cd test_claude
node baseline-test.js

# 2. 运行原始提示词测试  
node original-enhanced-test.js

# 3. 运行优化提示词测试（包含中文和详细度要求）
node optimized-enhanced-test.js

# 4. 收集和对比结果
# 自动化脚本收集响应时间、token使用量、中文使用率、详细度指标、性能指标等
# 人工评估代码质量、中文质量、详细度和条理性
# 性能监控工具收集CPU、内存、网络等系统资源使用情况

# 5. 生成综合测试报告
# 包含三版本对比结果和推荐方案
# 特别关注性能影响分析
```

### 5.5 测试数据收集

每个测试用例将收集以下数据：

```json
{
  "test_case": "factorial_function",
  "input_message": "写一个Python函数计算阶乘",
  "versions": {
    "baseline": { ... },
    "original_enhanced": { ... },
    "optimized_enhanced": { ... }
  },
  "metrics": {
    "baseline": {
      "response_time_ms": 1250,
      "client_processing_time_ms": 0.5,
      "input_tokens": 15,
      "output_tokens": 85,
      "code_quality_score": 7.2,
      "chinese_usage_rate": 0.1,
      "detail_score": 6.5,
      "structure_score": 6.0,
      "memory_usage_kb": 1024,
      "cpu_usage_percent": 15
    },
    "original_enhanced": {
      "response_time_ms": 1850,
      "client_processing_time_ms": 0.8,
      "input_tokens": 850,
      "output_tokens": 120,
      "code_quality_score": 9.1,
      "chinese_usage_rate": 0.95,
      "detail_score": 9.2,
      "structure_score": 8.8,
      "memory_usage_kb": 1028,
      "cpu_usage_percent": 18
    },
    "optimized_enhanced": {
      "response_time_ms": 1650,
      "client_processing_time_ms": 0.6,
      "input_tokens": 450,
      "output_tokens": 115,
      "code_quality_score": 9.3,
      "chinese_usage_rate": 0.92,
      "detail_score": 9.4,
      "structure_score": 9.1,
      "memory_usage_kb": 1025,
      "cpu_usage_percent": 16
    }
  }
}
```

### 5.6 性能影响分析

**性能影响阈值**:
- **可接受**: 客户端处理时间增加 < 1ms，端到端延迟增加 < 200ms
- **需优化**: 客户端处理时间增加 1-5ms，端到端延迟增加 200-500ms  
- **不可接受**: 客户端处理时间增加 > 5ms，端到端延迟增加 > 500ms

**性能优化策略**:
1. **如果性能影响超出阈值**:
   - 进一步精简提示词内容
   - 优化字符串拼接操作
   - 考虑缓存优化策略
   - 提供性能开关选项

2. **性能监控机制**:
   - 内置性能指标收集
   - 用户可查看性能报告
   - 自动性能告警机制

---

## 六、实施计划

### 6.1 实施步骤

#### 步骤1：创建优化版系统提示词（1天）
- 分析和精简 `test_prompt.txt` 内容
- **添加中文输出要求**
- **添加详细度和条理性要求**
- 创建优化版提示词草案
- 进行初步验证测试

#### 步骤2：创建系统提示词常量文件（1天）
- 创建 `src/shared/constants/system-prompt.ts`
- 导出 `DEFAULT_SYSTEM_PROMPT` 常量
- 更新 `src/shared/constants/index.ts` 导出

#### 步骤3：修改ClaudeService（1天）
- 在 `sendMessage` 方法中注入系统提示词
- **添加性能监控代码**
- 确保与现有功能完全兼容
- 添加必要的注释和文档

#### 步骤4：开发测试脚本（2天）
- 创建三个测试版本脚本
- **实现中文使用率检测功能**
- **实现详细度和条理性评估功能**
- **实现性能影响监控功能**
- 实现自动化测试数据收集
- 开发测试报告生成工具

#### 步骤5：执行全面测试（3天）
- 运行所有测试用例
- 收集定量和定性数据
- **特别关注中文输出质量**
- **特别关注回答详细度和条理性**
- **特别关注性能影响验证**
- 生成详细的对比测试报告

#### 步骤6：文档和交付（1天）
- 更新相关文档
- 准备发布说明
- 代码审查和合并

### 6.2 时间节点

- **第1-3天**: 核心功能开发和优化
- **第4-5天**: 测试脚本开发  
- **第6-8天**: 全面测试执行
- **第9天**: 文档和交付

### 6.3 风险评估与应对

| 风险 | 影响 | 应对措施 |
|------|------|---------|
| 优化后效果下降 | 功能价值降低 | 保留原始提示词作为备选方案 |
| 中文输出不一致 | 用户体验受影响 | 加强中文输出要求，增加测试用例 |
| 详细度不足 | 用户满意度降低 | 强化详细度要求，增加评估指标 |
| **性能影响过大** | **用户体验严重受影响** | **进一步精简提示词，提供性能开关选项** |
| Token使用量仍高 | 成本增加 | 监控使用量，提供成本预警 |
| 现有功能破坏 | 系统不稳定 | 充分回归测试，保留回滚方案 |

---

## 七、预期收益

### 7.1 功能收益

1. **提升代码质量**: 生成的代码更符合工业级标准
2. **增强上下文感知**: 更好地理解项目结构和编码风格
3. **改善输出详细度**: 提供更详细的解释和文档
4. **提高开发效率**: 减少后续澄清和修正的需求
5. **降低成本**: 减少30-50%的token使用量
6. ****优化中文体验**: 模型回复尽可能使用中文，提升中文用户满意度**
7. ****增强回答质量**: 针对用户问题提供详细、有条理的回答，提升用户体验**
8. ****性能保障**: 确保提示词增加不影响系统响应性能**

### 7.2 量化收益目标

| 指标 | 当前基线 | 目标提升 | 测量方法 |
|------|---------|---------|---------|
| 代码质量评分 | 7.0/10 | ≥8.5/10 | 专家评审 |
| 一次解决率 | 65% | ≥80% | 用户反馈 |
| 平均响应长度 | 500字符 | ≥800字符 | 自动统计 |
| Token效率 | 1.0x | ≥1.5x | (质量分/token数) |
| **中文使用率** | 10% | ≥90% | 文本分析 |
| **中文体验满意度** | 3.0/5 | ≥4.5/5 | 用户调查 |
| **回答详细度评分** | 6.5/10 | ≥8.5/10 | 专家评审 |
| **回答条理性评分** | 6.0/10 | ≥8.5/10 | 专家评审 |
| **客户端处理时间增加** | 0ms | < 1ms | 性能监控 |
| **端到端响应延迟增加** | 0ms | < 200ms | 性能监控 |
| 用户满意度 | 4.0/5 | ≥4.5/5 | 调查问卷 |

---

## 八、后续扩展考虑

虽然本次只实现默认系统提示词，但为未来扩展预留了可能性：

1. **配置开关**: 可通过设置禁用系统提示词或选择不同版本
2. **模块化设计**: 系统提示词注入逻辑独立，便于替换
3. **性能监控**: 内置性能指标收集，便于持续优化
4. **A/B测试**: 支持不同提示词版本的对比测试
5. **多语言支持**: 未来可扩展支持其他语言偏好
6. **动态性能优化**: 根据用户反馈自动调整提示词长度和复杂度

此优化方案在保持核心价值的同时，显著提升了效率、成本效益、中文用户体验、回答质量和性能保障，为用户提供更好的AI编码助手体验。