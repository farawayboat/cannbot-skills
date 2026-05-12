/**
 * 会话模式类型定义
 * 用于区分 Claude Code 和 OpenCode 两种会话模式
 *
 * 参考 palot/apps/desktop/src/renderer/lib/types.ts 实现
 * 使用 @opencode-ai/sdk/v2/client 类型
 */

// ============================================================================
// SDK 类型重导出
// ============================================================================

/**
 * 从 OpenCode SDK v2 重导出类型
 * 参考：palot/apps/desktop/src/renderer/lib/types.ts
 */
export type {
    Session,
    Message,
    Part,
    TextPart,
    ToolPart,
    ToolState,
    ReasoningPart,
    FilePart,
    FilePartInput,
    PermissionRequest,
    QuestionRequest,
    QuestionOption,
    QuestionInfo,
    SessionStatus,
    Event,
    Todo,
    AssistantMessage,
    UserMessage,
} from "@opencode-ai/sdk/v2/client"

// 导入 SDK 类型用于本地类型定义
import type {
    PermissionRequest as SdkPermissionRequest,
    QuestionRequest as SdkQuestionRequest,
} from "@opencode-ai/sdk/v2/client"

// ============================================================================
// 会话模式枚举
// ============================================================================

/**
 * 会话模式枚举
 */
export enum SessionMode {
    /** Claude Code 模式（原有） */
    CLAUDE_CODE = 'claude-code',
    /** OpenCode 模式（新增） */
    OPENCODE = 'opencode',
}

/**
 * 会话配置接口
 */
export interface SessionConfig {
    /** 会话模式 */
    mode: SessionMode;
    /** 会话唯一标识 */
    sessionId: string;
    /** 工作目录（可选） */
    directory?: string;
    /** 模型配置（可选） */
    model?: string;
    /** 创建时间戳 */
    createdAt: number;
    /** 更新时间戳 */
    updatedAt: number;
}

/**
 * OpenCode 会话状态
 */
export enum OpenCodeSessionStatus {
    /** 空闲 */
    IDLE = 'idle',
    /** 运行中 */
    RUNNING = 'running',
    /** 等待用户输入 */
    WAITING = 'waiting',
    /** 已完成 */
    COMPLETED = 'completed',
    /** 出错 */
    ERROR = 'error',
}

/**
 * OpenCode 会话信息
 */
/**
 * Revert 状态信息
 */
export interface OpenCodeRevertInfo {
    /** 撤销到的消息 ID */
    messageID: string;
    /** 撤销时间戳 */
    timestamp: number;
}

export interface OpenCodeSessionInfo {
    /** 会话 ID */
    sessionId: string;
    /** 会话状态 */
    status: OpenCodeSessionStatus;
    /** 工作目录 */
    directory: string;
    /** 会话标题 */
    title?: string;
    /** 项目名称 */
    projectName?: string;
    /** 创建时间 */
    createdAt: number;
    /** 更新时间 */
    updatedAt: number;
    /** Revert 状态（撤销信息） */
    revert?: OpenCodeRevertInfo;
    /**
     * 父会话 ID（用于子会话场景，如 Agent 任务）
     * 参考 palot 的 parentID 字段实现树形权限冒泡
     */
    parentID?: string;
    /**
     * 待处理的权限请求列表（用于子会话权限检测）
     * 参考 palot 的 Agent.permissions 字段
     */
    permissions?: SdkPermissionRequest[];
    /**
     * 待处理的问题请求列表（用于子会话问题检测）
     * 参考 palot 的 Agent.questions 字段
     */
    questions?: SdkQuestionRequest[];
    /**
     * R4.5 §3.2：绑定的 team 名（归一化小写）。
     * 值来自 SessionBindingStore.getBinding(sessionId).teamName；
     * session 未进入 team 模式时 undefined。
     */
    teamName?: string;
    /**
     * R4.5 §Q5：session 绑定的版本通道（M0 默认 "stable"，R4 实施后随 binding）。
     */
    versionChannel?: "stable" | "latest" | "user";
    /**
     * R4.5 §3.3：session 绑定的 workspace 根绝对路径（realpath 归一后）。
     * SDK 所有请求的 `directory` 参数以此为准。
     */
    sessionDirectory?: string;
    /**
     * Phase 5：session 所属的 workspace folder URI（vscode.Uri.fsPath）。
     * 多工作区场景下用于前端按 workspace 分组展示 Tab；
     * 单工作区场景为 undefined，UI 保持原有单行布局。
     */
    workspaceUri?: string;
}

/**
 * OpenCode 消息部件类型
 */
export enum OpenCodePartType {
    /** 文本内容 */
    TEXT = 'text',
    /** 推理内容 */
    REASONING = 'reasoning',
    /** 工具调用 */
    TOOL = 'tool',
    /** Skill 调用 */
    SKILL = 'skill',
    /** 文件内容 */
    FILE = 'file',
    /** 图片内容 */
    IMAGE = 'image',
    /** 步骤开始 */
    STEP_START = 'step-start',
    /** 步骤完成 */
    STEP_FINISH = 'step-finish',
    /** 步骤失败 */
    STEP_FAILED = 'step-failed',
    /** 代码差异 */
    DIFF = 'diff',
    /** 会话压缩 */
    COMPACTION = 'compaction',
}

/**
 * OpenCode 消息部件基础接口
 */
export interface OpenCodePart {
    /** 部件类型 */
    type: OpenCodePartType;
    /** 部件 ID */
    id: string;
    /** 所属会话 ID（可选，用于子会话场景） */
    sessionID?: string;
    /** 所属消息 ID（可选） */
    messageID?: string;
}

/**
 * 文本部件
 */
export interface OpenCodeTextPart extends OpenCodePart {
    type: OpenCodePartType.TEXT;
    /** 文本内容 */
    text: string;
}

/**
 * 推理部件
 */
export interface OpenCodeReasoningPart extends OpenCodePart {
    type: OpenCodePartType.REASONING;
    /** 推理内容（使用 text 字段，与 Palot 保持一致） */
    text: string;
    /** 开始时间（可选） */
    time?: { start?: number; end?: number };
    /** 是否展开 */
    expanded?: boolean;
}

/**
 * 工具部件状态
 */
export interface OpenCodeToolPartState {
    /** 工具状态 */
    status: 'pending' | 'running' | 'completed' | 'failed';
    /** 工具输入 */
    input: Record<string, unknown>;
    /** 工具输出 */
    output?: unknown;
    /** 错误信息（如果失败） */
    error?: string;
    /** 原始数据 */
    raw?: string;
    /** 时间信息 */
    time?: {
        start: number;
        end?: number;
    };
}

/**
 * 工具部件
 */
export interface OpenCodeToolPart extends OpenCodePart {
    type: OpenCodePartType.TOOL;
    /** 工具调用 ID */
    callID: string;
    /** 工具名称 */
    tool: string;
    /** 工具状态（嵌套结构） */
    state: OpenCodeToolPartState;
    /** 可选标题 */
    title?: string;
    /** 元数据 */
    metadata?: {
        count?: number;
        truncated?: boolean;
        preview?: string;
        loaded?: unknown;
        /** 子会话 ID - 当 tool 为 "task" 时，包含子会话的 ID */
        sessionId?: string;
    };
}

/**
 * Skill 部件
 */
export interface OpenCodeSkillPart extends OpenCodePart {
    type: OpenCodePartType.SKILL;
    /** Skill 名称（不带斜杠前缀） */
    skillName: string;
    /** Skill 参数 */
    args?: string;
    /** Skill 状态 */
    status: 'pending' | 'running' | 'completed' | 'failed';
    /** Skill 描述 */
    description?: string;
    /** Skill 响应内容 */
    content?: string;
}

/**
 * 压缩部件
 * 参考 @opencode-ai/sdk CompactionPart
 */
export interface OpenCodeCompactionPart extends OpenCodePart {
    type: OpenCodePartType.COMPACTION;
    /** 是否为自动压缩 */
    auto: boolean;
    /** 是否因上下文溢出触发 */
    overflow?: boolean;
}

/**
 * OpenCode Token 使用信息
 */
export interface OpenCodeTokens {
    /** 输入 token 数 */
    input?: number;
    /** 输出 token 数 */
    output?: number;
    /** 推理 token 数 */
    reasoning?: number;
    /** 缓存读取 token 数 */
    cache?: {
        read?: number;
        write?: number;
    };
}

/**
 * OpenCode 消息接口
 */
export interface OpenCodeMessage {
    /** 消息 ID */
    id: string;
    /** 消息角色 */
    role: 'user' | 'assistant' | 'system';
    /** 消息内容部件 */
    parts: OpenCodePart[];
    /** 时间戳 */
    timestamp: number;
    /** 所属会话 ID */
    sessionId: string;
    /** 消息状态 */
    status?: 'pending' | 'streaming' | 'completed' | 'failed' | 'stopped' | 'queued';
    /** Provider ID（用于上下文计算） */
    providerID?: string;
    /** Model ID（用于上下文计算） */
    modelID?: string;
    /** Token 使用信息（用于上下文计算） */
    tokens?: OpenCodeTokens;
}

/**
 * OpenCode 服务器配置
 */
export interface OpenCodeServerConfig {
    /** 服务器 URL */
    url: string;
    /** 是否需要认证 */
    authRequired?: boolean;
    /** 用户名（可选） */
    username?: string;
    /** 密码（可选） */
    password?: string;
}

/**
 * OpenCode 连接状态
 */
export enum OpenCodeConnectionStatus {
    /** 未连接 */
    DISCONNECTED = 'disconnected',
    /** 连接中 */
    CONNECTING = 'connecting',
    /** 已连接 */
    CONNECTED = 'connected',
    /** 连接错误 */
    ERROR = 'error',
}

/**
 * OpenCode 模型能力
 */
export interface OpenCodeModelCapabilities {
    /** 是否支持推理 */
    reasoning?: boolean;
    /** 是否支持图片 */
    image?: boolean;
    /** 是否支持 PDF */
    pdf?: boolean;
    /** 是否支持文档文件 (md, txt, json 等) */
    document?: boolean;
    /** 是否支持代码文件 */
    code?: boolean;
}

/**
 * OpenCode 模型变体
 */
export interface OpenCodeModelVariant {
    /** 变体名称 */
    name: string;
}

/**
 * OpenCode 模型限制
 */
export interface OpenCodeModelLimit {
    /** 上下文窗口大小 */
    context?: number;
    /** 输出 token 限制 */
    output?: number;
}

/**
 * OpenCode 模型信息
 */
export interface OpenCodeModel {
    /** 模型 ID */
    id: string;
    /** 模型显示名称 */
    name: string;
    /** 模型能力 */
    capabilities?: OpenCodeModelCapabilities;
    /** 模型变体 */
    variants?: Record<string, OpenCodeModelVariant>;
    /** 模型限制 */
    limit?: OpenCodeModelLimit;
}

/**
 * Provider 认证来源类型
 */
export type OpenCodeProviderSource = "env" | "api" | "oauth" | "custom" | "config";

/**
 * OpenCode Provider 信息
 */
export interface OpenCodeProvider {
    /** Provider ID */
    id: string;
    /** Provider 名称 */
    name: string;
    /** Provider 下的模型列表 */
    models: Record<string, OpenCodeModel>;
    /** 认证来源（仅在已连接时有值） */
    source?: OpenCodeProviderSource;
}

/**
 * OpenCode Providers 数据
 */
export interface OpenCodeProvidersData {
    /** Provider 列表 */
    providers: OpenCodeProvider[];
    /** 默认模型映射 (providerID -> modelID) */
    defaults: Record<string, string>;
}

/**
 * OpenCode 模型引用（用于选择和传递）
 */
export interface OpenCodeModelRef {
    /** Provider ID */
    providerID: string;
    /** Model ID */
    modelID: string;
    /** 变体（可选） */
    variant?: string;
}

// ============================================================================
// Agent 类型
// ============================================================================

/**
 * OpenCode Agent 配置
 */
export interface OpenCodeAgentConfig {
    /** Agent 名称 */
    name: string;
    /** Agent 标题 */
    title?: string;
    /** Agent 描述 */
    description?: string;
    /** Agent 模式 */
    mode?: "primary" | "subagent" | "all";
    /** 是否隐藏 */
    hidden?: boolean;
    /** Agent 颜色 */
    color?: string;
    /** Agent 关联的模型 */
    model?: OpenCodeModelRef;
    /** Agent 变体 */
    variant?: string;
}

// ============================================================================
// 显示模式和状态类型
// ============================================================================

/**
 * 显示模式
 */
export type OpenCodeDisplayMode = "default" | "verbose";

/**
 * VCS 数据
 */
export interface OpenCodeVcsData {
    /** Git 分支名 */
    branch: string;
}

/**
 * 压缩配置
 */
export interface OpenCodeCompactionConfig {
    /** 是否自动压缩 */
    auto?: boolean;
    /** 保留的 token 数量 */
    reserved?: number;
}

/**
 * 配置数据
 */
export interface OpenCodeConfigData {
    /** 默认模型 */
    model?: string;
    /** 小模型 */
    smallModel?: string;
    /** 默认 Agent */
    defaultAgent?: string;
    /** 压缩配置 */
    compaction?: OpenCodeCompactionConfig;
}

// ============================================================================
// 上下文使用率类型
// ============================================================================

/**
 * 上下文使用率信息
 */
export interface OpenCodeContextUsage {
    /** 最后一条消息的 token 数 */
    lastMessageTokens: number;
    /** 上下文窗口限制 */
    contextLimit: number;
    /** 使用百分比 0-100 */
    percentage: number;
    /** Provider ID */
    providerID: string;
    /** Model ID */
    modelID: string;
    /** 压缩阈值（触发压缩的 token 数） */
    compactionThreshold: number | null;
    /** 相对于压缩阈值的百分比 */
    compactionPercentage: number | null;
}

/**
 * 模型限制信息
 */
export interface OpenCodeModelLimitInfo {
    /** 上下文窗口大小 */
    context: number;
    /** 输入 token 限制 */
    input?: number;
    /** 输出 token 限制 */
    output: number;
}

/**
 * 压缩选项
 */
export interface OpenCodeCompactionOptions {
    /** 是否启用自动压缩 */
    auto?: boolean;
    /** 保留的 token 缓冲区 */
    reserved?: number;
}

// ============================================================================
// 会话指标类型
// ============================================================================

/**
 * 会话 Token 统计
 */
export interface OpenCodeSessionTokens {
    /** 输入 token */
    input: number;
    /** 输出 token */
    output: number;
    /** 推理 token */
    reasoning: number;
    /** 缓存读取 token */
    cacheRead: number;
    /** 缓存写入 token */
    cacheWrite: number;
    /** 总计 */
    total: number;
}

/**
 * 会话指标
 */
export interface OpenCodeSessionMetrics {
    /** 工作时间（毫秒） */
    workTimeMs: number;
    /** 已完成的工作时间 */
    completedWorkTimeMs: number;
    /** 当前活动消息开始时间 */
    activeStartMs: number | null;
    /** 成本（USD） */
    cost: number;
    /** Token 统计 */
    tokens: OpenCodeSessionTokens;
    /** 交换次数 */
    exchangeCount: number;
    /** 用户消息数 */
    userMessageCount: number;
    /** 助手消息数 */
    assistantMessageCount: number;
    /** 模型分布 */
    modelDistribution: Record<string, number>;
    /** 缓存效率 */
    cacheEfficiency: number;
    /** 错误数 */
    errorCount: number;
    /** 每次交换平均成本 */
    avgExchangeCost: number;
    /** 每次交换平均时间 */
    avgExchangeTimeMs: number;
    /** 工具调用总数 */
    toolCallCount: number;
}

// ============================================================================
// 文件附件类型
// ============================================================================

/**
 * 文件附件类型 - 用于发送到服务器
 * 与 OpenCode SDK 的 FilePartInput 兼容
 */
export interface OpenCodeFileAttachment {
    /** 部件类型 */
    type: "file";
    /** Data URL (base64 编码) */
    url: string;
    /** MIME 类型 */
    mediaType?: string;
    /** 文件名 */
    filename?: string;
}

/**
 * 文件分类类型
 */
export type FileCategory = "image" | "pdf" | "document" | "code" | "unknown";

/**
 * 输入框附件状态
 * 用于在 UI 中管理附件
 */
export interface OpenCodeInputAttachment {
    /** 唯一标识 */
    id: string;
    /** 部件类型 */
    type: "file";
    /** Blob URL 或 Data URL（用于预览） */
    url: string;
    /** MIME 类型 */
    mediaType?: string;
    /** 文件名 */
    filename?: string;
    /** 文件大小（字节） */
    size?: number;
    /** 文件分类 */
    category?: FileCategory;
}

// ============================================================================
// Agent Team 类型
// ============================================================================

/**
 * Agent Team 信息
 * 从 skills 仓库的 teams/{teamName}/AGENTS.md frontmatter 解析得到
 */
export interface TeamInfo {
    /** Team 名称（目录名），如 "ops-direct-invoke" */
    name: string;
    /** Team 显示名称（来自 AGENTS.md frontmatter） */
    displayName: string;
    /** Team 描述（来自 AGENTS.md frontmatter） */
    description: string;
}

/**
 * Webview <-> Extension 之间的 Team 相关消息类型
 */
export namespace TeamMessageType {
    /** 获取可用 teams 列表请求 */
    export interface GetAvailableTeamsRequest {
        type: "getAvailableTeams";
    }

    /** 可用 teams 列表响应 */
    export interface AvailableTeamsResponse {
        type: "availableTeams";
        /** Team 列表 */
        teams: TeamInfo[];
    }

    /** 进入 Team 模式请求 */
    export interface EnterTeamRequest {
        type: "enterTeam";
        /** Team 名称（目录名） */
        teamName: string;
    }

    /** 进入 Team 模式响应 */
    export interface TeamEnteredResponse {
        type: "teamEntered";
        /** 进入的 Team 名称 */
        teamName: string;
        /** Team 目录绝对路径 */
        teamDir: string;
    }

    /** 退出 Team 模式请求 */
    export interface ExitTeamRequest {
        type: "exitTeam";
    }

    /** 退出 Team 模式响应 */
    export interface TeamExitedResponse {
        type: "teamExited";
        /** 之前所在的 Team 名称（如果有） */
        previousTeamName?: string;
    }

    /** Team 模式状态变化通知 */
    export interface TeamModeChangedNotification {
        type: "teamModeChanged";
        /** 是否处于 Team 模式 */
        isTeamMode: boolean;
        /** 当前 Team 名称（处于 Team 模式时） */
        teamName?: string;
    }

    /** 所有 Team 请求消息的联合类型 */
    export type Request =
        | GetAvailableTeamsRequest
        | EnterTeamRequest
        | ExitTeamRequest;

    /** 所有 Team 响应消息的联合类型 */
    export type Response =
        | AvailableTeamsResponse
        | TeamEnteredResponse
        | TeamExitedResponse
        | TeamModeChangedNotification;
}
