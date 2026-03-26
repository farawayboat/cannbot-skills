/**
 * Prompt Toolbar Component
 *
 * 输入框内的工具栏，组合 Agent、Model、Variant 选择器
 * 参考 Palot 的 prompt-toolbar.tsx 设计
 *
 * @module components/OpenCode/PromptToolbar
 */

import React, { useMemo } from "react";
import { Separator } from "../../ui/separator";
import { AgentSelector } from "./AgentSelector";
import { ModelSelector } from "./ModelSelector";
import { VariantSelector } from "./VariantSelector";
import type {
    OpenCodeAgentConfig,
    OpenCodeModelRef,
    OpenCodeProvidersData,
    OpenCodeProvider,
} from "../../../shared/types/session";

// ============================================================================
// Types
// ============================================================================

export interface PromptToolbarProps {
    // ========== Agent 选择器 ==========
    /** 可用的 Agent 列表 */
    agents: OpenCodeAgentConfig[];
    /** 当前选中的 Agent 名称 */
    selectedAgent: string | null;
    /** 默认 Agent（从配置中获取） */
    defaultAgent?: string;
    /** 选择 Agent 的回调 */
    onSelectAgent: (agentName: string) => void;

    // ========== Model 选择器 ==========
    /** Provider 数据 */
    providers: OpenCodeProvidersData | null;
    /** 当前有效模型（已解析） */
    effectiveModel: OpenCodeModelRef | null;
    /** 选择模型的回调 */
    onSelectModel: (model: OpenCodeModelRef | null) => void;
    /** 最近使用的模型列表 */
    recentModels?: OpenCodeModelRef[];
    /** 是否正在加载 providers */
    isLoadingProviders?: boolean;
    /** 刷新 providers 的回调 */
    onRefreshProviders?: () => void;

    // ========== Variant 选择器 ==========
    /** 当前选中的变体 */
    selectedVariant: string | undefined;
    /** 选择变体的回调 */
    onSelectVariant: (variant: string | undefined) => void;

    // ========== 通用 ==========
    /** 是否禁用所有选择器 */
    disabled?: boolean;
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * 获取指定模型的变体列表
 */
function getModelVariants(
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

// ============================================================================
// Component
// ============================================================================

export const PromptToolbar: React.FC<PromptToolbarProps> = ({
    agents,
    selectedAgent,
    defaultAgent,
    onSelectAgent,
    providers,
    effectiveModel,
    onSelectModel,
    recentModels,
    isLoadingProviders,
    onRefreshProviders,
    selectedVariant,
    onSelectVariant,
    disabled,
}) => {
    // 计算当前有效模型的变体列表
    const variants = useMemo(() => {
        if (!effectiveModel || !providers?.providers) return [];
        return getModelVariants(effectiveModel.providerID, effectiveModel.modelID, providers.providers);
    }, [effectiveModel, providers]);

    const hasAgents = agents.length > 0;
    const hasVariants = variants.length > 0;

    return (
        <div className="flex min-w-0 flex-wrap items-center gap-0.5">
            {/* Agent 选择器 */}
            {hasAgents && (
                <AgentSelector
                    agents={agents}
                    selectedAgent={selectedAgent}
                    defaultAgent={defaultAgent}
                    onSelectAgent={onSelectAgent}
                    disabled={disabled}
                />
            )}

            {/* 分隔符 */}
            {hasAgents && (
                <Separator orientation="vertical" className="mx-0.5 my-2 self-stretch" />
            )}

            {/* Model 选择器 */}
            <ModelSelector
                providers={providers}
                selectedModel={effectiveModel}
                onSelectModel={onSelectModel}
                recentModels={recentModels}
                disabled={disabled}
                isLoadingProviders={isLoadingProviders}
                onRefreshProviders={onRefreshProviders}
            />

            {/* 变体分隔符 */}
            {hasVariants && (
                <Separator orientation="vertical" className="mx-0.5 my-2 self-stretch" />
            )}

            {/* Variant 选择器 */}
            {hasVariants && (
                <VariantSelector
                    variants={variants}
                    selectedVariant={selectedVariant}
                    onSelectVariant={onSelectVariant}
                    disabled={disabled}
                />
            )}
        </div>
    );
};

export default PromptToolbar;
