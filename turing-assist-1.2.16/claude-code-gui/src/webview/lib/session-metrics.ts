/**
 * Session Metrics Utilities
 *
 * 纯工具函数，用于计算会话时间、成本和 Token 指标
 * 所有函数都是无副作用的，可以在任何地方使用
 *
 * @module lib/session-metrics
 */

import type {
    OpenCodeMessage,
    OpenCodeModelRef,
    OpenCodeProvider,
    OpenCodeProvidersData,
    OpenCodeCompactionOptions,
    OpenCodeModelLimitInfo,
    OpenCodeContextUsage,
    OpenCodePart,
} from "../../shared/types/session";
import { OpenCodePartType } from "../../shared/types/session";

// ============================================================================
// 格式化函数
// ============================================================================

/**
 * 格式化毫秒为紧凑的持续时间字符串
 * 例如: "12s", "1m 34s", "2h 5m"
 */
export function formatWorkDuration(ms: number): string {
    const seconds = Math.floor(ms / 1000);
    if (seconds < 1) return "0s";
    if (seconds < 60) return `${seconds}s`;
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;
    if (minutes < 60) {
        return remainingSeconds > 0 ? `${minutes}m ${remainingSeconds}s` : `${minutes}m`;
    }
    const hours = Math.floor(minutes / 60);
    const remainingMinutes = minutes % 60;
    return remainingMinutes > 0 ? `${hours}h ${remainingMinutes}m` : `${hours}h`;
}

/**
 * 格式化 USD 成本
 * 例如: "$0.00", "$0.12", "$1.23"
 */
export function formatCost(cost: number): string {
    if (cost < 0.005) return "$0.00";
    return `$${cost.toFixed(2)}`;
}

/**
 * 格式化 Token 数量
 * 例如: "0", "1.2k", "45.3k", "1.2M"
 */
export function formatTokens(count: number): string {
    if (count < 1000) return `${Math.round(count)}`;
    if (count < 1_000_000) {
        const k = count / 1000;
        return k >= 10 ? `${Math.round(k)}k` : `${k.toFixed(1)}k`;
    }
    const m = count / 1_000_000;
    return m >= 10 ? `${Math.round(m)}M` : `${m.toFixed(1)}M`;
}

/**
 * 格式化百分比
 * 例如: "0%", "42%", "99.5%"
 */
export function formatPercentage(pct: number): string {
    if (pct < 0.5) return "0%";
    if (pct >= 99.5) return "100%";
    return pct >= 10 ? `${Math.round(pct)}%` : `${pct.toFixed(1)}%`;
}

/**
 * 缩短模型 ID 用于紧凑显示
 * 例如: "claude-sonnet-4-20250514" -> "sonnet-4"
 */
export function shortModelName(modelID: string): string {
    if (!modelID) return "";

    // Claude 模型: claude-{variant}-{version}-{date}
    const claudeMatch = modelID.match(/^claude-(.+?)(-\d{8})?$/);
    if (claudeMatch) return claudeMatch[1];

    // GPT 模型: gpt-{variant}-{date}
    const gptMatch = modelID.match(/^(gpt-\w+?)(-\d{4}-\d{2}-\d{2})?$/);
    if (gptMatch) return gptMatch[1];

    // Gemini 模型: gemini-{variant}-{date}
    const geminiMatch = modelID.match(/^(gemini-[\w.-]+?)(-\d{4}-?\d{2})?$/);
    if (geminiMatch) return geminiMatch[1];

    // 通用：去除尾部日期模式 (YYYYMMDD or YYYY-MM-DD)
    const genericMatch = modelID.match(/^(.+?)(-\d{8}|-\d{4}-\d{2}-\d{2})$/);
    if (genericMatch) return genericMatch[1];

    return modelID;
}

// ============================================================================
// 上下文使用率计算
// ============================================================================

/** 压缩前为输出 token 保留的默认缓冲区 */
const COMPACTION_BUFFER = 20_000;

/** OpenCode 请求的最大输出 token（上限值） */
const OUTPUT_TOKEN_MAX = 32_000;

/**
 * 计算压缩阈值，镜像 opencode 的 SessionCompaction.isOverflow 逻辑
 * 返回触发压缩的可用 token 数
 */
export function computeCompactionThreshold(
    limit: { context: number; input?: number; output: number },
    configReserved?: number,
): number {
    const maxOutput = Math.min(limit.output, OUTPUT_TOKEN_MAX) || OUTPUT_TOKEN_MAX;
    const reserved = configReserved ?? Math.min(COMPACTION_BUFFER, maxOutput);
    return limit.input ? limit.input - reserved : limit.context - maxOutput;
}

/** 默认上下文窗口大小（当服务器未提供时使用） */
const DEFAULT_CONTEXT_LIMIT = 128_000;

/**
 * 从最后一条带有 token 数据的助手消息计算上下文使用率
 * 返回 null 如果没有助手消息或模型限制不可用
 */
export function computeContextUsage(
    messages: OpenCodeMessage[],
    getModelLimit: (providerID: string, modelID: string) => OpenCodeModelLimitInfo | undefined,
    compaction?: OpenCodeCompactionOptions,
): OpenCodeContextUsage | null {
    // 从后往前查找最后一条有 token 数据的助手消息
    for (let i = messages.length - 1; i >= 0; i--) {
        const msg = messages[i];
        if (msg.role !== "assistant") continue;

        // 获取 token 数据（从消息的 tokens 字段）
        const t = msg.tokens;
        if (!t) continue;

        const total =
            (t.input ?? 0) +
            (t.output ?? 0) +
            (t.reasoning ?? 0) +
            (t.cache?.read ?? 0) +
            (t.cache?.write ?? 0);
        if (total <= 0) continue;

        const providerID = msg.providerID || "";
        const modelID = msg.modelID || "";
        const limit = getModelLimit(providerID, modelID);

        // 如果没有找到限制信息或 context 为 0，使用默认值
        const contextLimit = limit?.context && limit.context > 0
            ? limit.context
            : DEFAULT_CONTEXT_LIMIT;
        const outputLimit = limit?.output && limit.output > 0
            ? limit.output
            : 4096;

        // 仅当自动压缩未明确禁用时计算压缩
        const compactionEnabled = compaction?.auto !== false;
        const threshold = compactionEnabled
            ? computeCompactionThreshold({ context: contextLimit, output: outputLimit }, compaction?.reserved)
            : null;

        return {
            lastMessageTokens: total,
            contextLimit: contextLimit,
            percentage: Math.round((total / contextLimit) * 100),
            providerID,
            modelID,
            compactionThreshold: threshold != null && threshold > 0 ? threshold : null,
            compactionPercentage:
                threshold != null && threshold > 0 ? Math.round((total / threshold) * 100) : null,
        };
    }
    return null;
}

// ============================================================================
// 模型变体
// ============================================================================

/**
 * 获取指定模型的变体列表
 */
export function getModelVariants(
    providerID: string,
    modelID: string,
    providers: OpenCodeProvider[],
): string[] {
    for (const provider of providers) {
        if (provider.id !== providerID) continue;
        const model = provider.models[modelID];
        if (model?.variants) {
            return Object.keys(model.variants);
        }
    }
    return [];
}

/**
 * 解析模型引用字符串
 * 格式: "providerID/modelID"
 */
export function parseModelRef(ref: string): OpenCodeModelRef | null {
    const slashIndex = ref.indexOf("/");
    if (slashIndex === -1) return null;
    return {
        providerID: ref.slice(0, slashIndex),
        modelID: ref.slice(slashIndex + 1),
    };
}

/**
 * 获取模型显示名称
 */
export function getModelDisplayName(modelID: string, providers: OpenCodeProvider[]): string {
    for (const provider of providers) {
        const model = provider.models[modelID];
        if (model) return model.name;
    }
    return modelID
        .replace(/-\d{8}$/, "")
        .replace(/-/g, " ")
        .replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * 获取模型输入能力
 */
export function getModelInputCapabilities(
    model: OpenCodeModelRef | null,
    providers: OpenCodeProvider[],
): { image: boolean; pdf: boolean } | null {
    if (!model) return null;
    for (const provider of providers) {
        if (provider.id !== model.providerID) continue;
        const m = provider.models[model.modelID];
        if (m?.capabilities) {
            return {
                image: m.capabilities.image ?? false,
                pdf: m.capabilities.pdf ?? false,
            };
        }
    }
    return null;
}

// ============================================================================
// 工具分类
// ============================================================================

/** 工具分类 */
export type ToolCategory = "explore" | "edit" | "run" | "delegate" | "plan" | "ask" | "fetch" | "other";

/** 工具分类标签 */
export const TOOL_CATEGORY_LABELS: Record<ToolCategory, string> = {
    explore: "Read/Search",
    edit: "Edit/Write",
    run: "Run",
    delegate: "Agent",
    plan: "Plan",
    ask: "Ask",
    fetch: "Fetch",
    other: "Other",
};

/**
 * 根据工具名称获取分类
 */
export function getToolCategory(toolName: string): ToolCategory {
    // 读取/搜索类
    if (["read", "glob", "grep", "ls", "search"].includes(toolName)) {
        return "explore";
    }
    // 编辑/写入类
    if (["edit", "write", "insert", "delete", "replace"].includes(toolName)) {
        return "edit";
    }
    // 运行类
    if (["bash", "run", "execute", "shell"].includes(toolName)) {
        return "run";
    }
    // 代理委托类
    if (["agent", "delegate", "subagent"].includes(toolName)) {
        return "delegate";
    }
    // 计划类
    if (["plan", "task", "todo"].includes(toolName)) {
        return "plan";
    }
    // 询问类
    if (["ask", "question", "prompt"].includes(toolName)) {
        return "ask";
    }
    // 获取类
    if (["fetch", "download", "get"].includes(toolName)) {
        return "fetch";
    }
    return "other";
}

// ============================================================================
// 消息部件指标计算
// ============================================================================

/**
 * 计算消息部件中的工具调用数量
 * @param parts 消息部件数组
 * @returns 工具调用数量
 */
export function computeToolCallCount(parts: OpenCodePart[]): number {
    let count = 0;
    for (const part of parts) {
        if (part.type === OpenCodePartType.TOOL) {
            count++;
        }
    }
    return count;
}

/**
 * 计算消息部件中的工具分类统计
 * @param parts 消息部件数组
 * @returns 工具分类统计和总数
 */
export function computePartsMetrics(
    parts: OpenCodePart[],
): { toolBreakdown: Partial<Record<ToolCategory, number>>; toolCallCount: number } {
    const toolBreakdown: Partial<Record<ToolCategory, number>> = {};
    let toolCallCount = 0;

    for (const part of parts) {
        if (part.type === OpenCodePartType.TOOL) {
            toolCallCount++;
            const toolName = (part as any).tool || "";
            const cat = getToolCategory(toolName);
            toolBreakdown[cat] = (toolBreakdown[cat] ?? 0) + 1;
        }
    }

    return { toolBreakdown, toolCallCount };
}
