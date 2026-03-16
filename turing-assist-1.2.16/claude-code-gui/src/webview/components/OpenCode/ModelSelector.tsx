/**
 * Model Selector Component
 *
 * A searchable dropdown for selecting AI models from available providers
 * 完全参照 Palot 的样式设计
 *
 * @module components/OpenCode/ModelSelector
 */

import React, { useCallback, useMemo, useState } from "react"
import { ChevronDown, Check, Sparkles } from "lucide-react"
import { cn } from "../../../shared/utils/cn"
import {
    SearchableListPopover,
    SearchableListPopoverTrigger,
    SearchableListPopoverContent,
    SearchableListPopoverSearch,
    SearchableListPopoverList,
    SearchableListPopoverGroup,
    SearchableListPopoverItem,
    SearchableListPopoverEmpty,
    useSearchableListPopoverSearch,
} from "../../ui/searchable-list-popover"
import { ProviderIcon } from "./ProviderIcon"
import type {
    OpenCodeProvider,
    OpenCodeModelRef,
    OpenCodeProvidersData,
} from "../../../shared/types/session"

// ============================================================================
// Shared toolbar trigger styles - 与 palot 完全一致
// ============================================================================

/** Base classes shared by ALL toolbar triggers (Popover + Select). */
const TOOLBAR_TRIGGER_BASE_CN =
    "flex h-7 items-center gap-1 rounded-md border-none bg-transparent px-2 text-xs shadow-none transition-colors"

// ============================================================================
// Types
// ============================================================================

interface ModelOption {
    /** Composite value: "providerID/modelID" */
    value: string
    providerID: string
    modelID: string
    displayName: string
    providerName: string
    reasoning: boolean
}

interface ModelSelectorProps {
    /** Available providers data */
    providers: OpenCodeProvidersData | null
    /** Currently selected model */
    selectedModel: OpenCodeModelRef | null
    /** Callback when model is selected */
    onSelectModel: (model: OpenCodeModelRef | null) => void
    /** Whether the selector is disabled */
    disabled?: boolean
    /** Recent models for "Last used" group */
    recentModels?: OpenCodeModelRef[]
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * Flatten providers into a list of model options
 */
function flattenModels(providers: OpenCodeProvider[]): ModelOption[] {
    const models: ModelOption[] = []
    for (const provider of providers) {
        for (const [key, model] of Object.entries(provider.models)) {
            models.push({
                value: `${provider.id}/${key}`,
                providerID: provider.id,
                modelID: key,
                displayName: model.name,
                providerName: provider.name,
                reasoning: model.capabilities?.reasoning ?? false,
            })
        }
    }
    return models
}

/**
 * Group models by provider name
 */
function groupByProvider(models: ModelOption[]): Map<string, ModelOption[]> {
    const groups = new Map<string, ModelOption[]>()
    for (const model of models) {
        const existing = groups.get(model.providerName)
        if (existing) {
            existing.push(model)
        } else {
            groups.set(model.providerName, [model])
        }
    }
    return groups
}

// ============================================================================
// Model Selector List Component
// ============================================================================

interface ModelSelectorListProps {
    models: ModelOption[]
    /** 最近使用的模型（从 store 获取） */
    lastUsedModels?: ModelOption[]
    activeValue: string | null
    onSelect: (value: string) => void
}

function ModelSelectorList({ models, lastUsedModels, activeValue, onSelect }: ModelSelectorListProps) {
    const search = useSearchableListPopoverSearch()

    const filteredModels = useMemo(() => {
        if (!search) return models
        const q = search.toLowerCase()
        return models.filter(
            (m) =>
                m.displayName.toLowerCase().includes(q) ||
                m.providerName.toLowerCase().includes(q) ||
                m.modelID.toLowerCase().includes(q),
        )
    }, [models, search])

    const grouped = useMemo(() => groupByProvider(filteredModels), [filteredModels])

    return (
        <SearchableListPopoverList>
            {filteredModels.length === 0 ? (
                <SearchableListPopoverEmpty>No models found</SearchableListPopoverEmpty>
            ) : (
                <>
                    {/* Last used group — 仅在非搜索时显示 */}
                    {!search && lastUsedModels && lastUsedModels.length > 0 && (
                        <SearchableListPopoverGroup label="Last used">
                            {lastUsedModels.map((model) => (
                                <SearchableListPopoverItem
                                    key={`recent-${model.value}`}
                                    onSelect={() => onSelect(model.value)}
                                >
                                    <div className="min-w-0 flex-1">
                                        <div className="truncate">{model.displayName}</div>
                                        <div className="truncate text-[10px] text-muted-foreground/40">
                                            {model.providerName}
                                        </div>
                                    </div>
                                    {model.reasoning && (
                                        <span className="shrink-0 rounded bg-muted px-1 py-0.5 text-[10px] text-muted-foreground/60">
                                            reasoning
                                        </span>
                                    )}
                                    {model.value === activeValue && (
                                        <Check className="size-3.5 shrink-0 text-primary" />
                                    )}
                                </SearchableListPopoverItem>
                            ))}
                        </SearchableListPopoverGroup>
                    )}

                    {/* Provider-grouped models */}
                    {Array.from(grouped.entries()).map(([providerName, providerModels]) => {
                        const providerId = providerModels[0]?.providerID
                        return (
                            <SearchableListPopoverGroup
                                key={providerName}
                                label={
                                    <>
                                        {providerId && (
                                            <ProviderIcon
                                                id={providerId}
                                                name={providerName}
                                                size="xs"
                                            />
                                        )}
                                        <span>{providerName}</span>
                                    </>
                                }
                            >
                                {providerModels.map((model) => (
                                    <SearchableListPopoverItem
                                        key={model.value}
                                        onSelect={() => onSelect(model.value)}
                                    >
                                        <span className="min-w-0 flex-1 truncate">
                                            {model.displayName}
                                        </span>
                                        {model.reasoning && (
                                            <span className="shrink-0 rounded bg-muted px-1 py-0.5 text-[10px] text-muted-foreground/60">
                                                reasoning
                                            </span>
                                        )}
                                        {model.value === activeValue && (
                                            <Check className="size-3.5 shrink-0 text-primary" />
                                        )}
                                    </SearchableListPopoverItem>
                                ))}
                            </SearchableListPopoverGroup>
                        )
                    })}
                </>
            )}
        </SearchableListPopoverList>
    )
}

// ============================================================================
// Main Component
// ============================================================================

export const ModelSelector: React.FC<ModelSelectorProps> = ({
    providers,
    selectedModel,
    onSelectModel,
    disabled = false,
    recentModels,
}) => {
    const models = useMemo(
        () => (providers ? flattenModels(providers.providers) : []),
        [providers],
    )

    const activeValue = selectedModel
        ? `${selectedModel.providerID}/${selectedModel.modelID}`
        : null

    const activeModel = useMemo(
        () => models.find((m) => m.value === activeValue) ?? null,
        [models, activeValue],
    )

    // 构建 "Last used" 分组（最多3个，仅显示存在于 providers 中的模型）
    const lastUsedModels = useMemo(() => {
        if (!recentModels || recentModels.length === 0) return []
        return recentModels
            .slice(0, 3)
            .map((ref) =>
                models.find((m) => m.providerID === ref.providerID && m.modelID === ref.modelID),
            )
            .filter((m): m is ModelOption => m != null)
    }, [recentModels, models])

    const [open, setOpen] = useState(false)

    const handleSelect = useCallback(
        (value: string) => {
            const [providerID, modelID] = value.split("/")
            if (providerID && modelID) {
                onSelectModel({ providerID, modelID })
            }
            setOpen(false)
        },
        [onSelectModel],
    )

    if (!providers || models.length === 0) {
        return (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground/50">
                <Sparkles className="size-3" />
                <span>No models</span>
            </div>
        )
    }

    return (
        <SearchableListPopover open={open} onOpenChange={setOpen}>
            <SearchableListPopoverTrigger
                className={cn(
                    TOOLBAR_TRIGGER_BASE_CN,
                    "hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50",
                )}
                disabled={disabled}
            >
                {activeModel ? (
                    <>
                        <ProviderIcon
                            id={activeModel.providerID}
                            name={activeModel.providerName}
                            size="xs"
                        />
                        <span>{activeModel.displayName}</span>
                    </>
                ) : (
                    <span className="text-muted-foreground">Select model...</span>
                )}
                <ChevronDown className="size-4 shrink-0 text-muted-foreground pointer-events-none" />
            </SearchableListPopoverTrigger>
            <SearchableListPopoverContent side="top" align="start">
                <SearchableListPopoverSearch placeholder="Search models..." />
                <ModelSelectorList
                    models={models}
                    lastUsedModels={lastUsedModels}
                    activeValue={activeValue}
                    onSelect={handleSelect}
                />
            </SearchableListPopoverContent>
        </SearchableListPopover>
    )
}

export default ModelSelector
