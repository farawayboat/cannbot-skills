/**
 * Variant Selector Component
 *
 * 选择模型变体的下拉选择器
 * 参考 Palot 的样式设计
 *
 * @module components/OpenCode/VariantSelector
 */

import React, { useMemo } from "react";
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from "../../ui/select";

// ============================================================================
// Shared toolbar trigger styles
// ============================================================================

/**
 * SelectTrigger 覆盖样式
 */
const TOOLBAR_TRIGGER_CN =
    "h-7! gap-1 border-none bg-transparent! hover:bg-muted! px-2! py-0! text-xs shadow-none transition-colors";

// ============================================================================
// Types
// ============================================================================

interface VariantSelectorProps {
    /** 可用的变体名称列表 */
    variants: string[];
    /** 当前选中的变体（undefined = 模型默认） */
    selectedVariant: string | undefined;
    /** 选择变体的回调 */
    onSelectVariant: (variant: string | undefined) => void;
    /** 是否禁用 */
    disabled?: boolean;
}

// ============================================================================
// Constants
// ============================================================================

/** 默认变体的占位值 */
const DEFAULT_VARIANT_VALUE = "__default__";

// ============================================================================
// Component
// ============================================================================

export const VariantSelector: React.FC<VariantSelectorProps> = ({
    variants,
    selectedVariant,
    onSelectVariant,
    disabled,
}) => {
    // 构建 items 映射
    const items = useMemo(() => {
        const map: Record<string, string> = { [DEFAULT_VARIANT_VALUE]: "Default variant" };
        for (const v of variants) {
            map[v] = v.charAt(0).toUpperCase() + v.slice(1);
        }
        return map;
    }, [variants]);

    if (variants.length === 0) return null;

    // 如果选中的变体不在可用列表中，回退到默认
    const value =
        selectedVariant && variants.includes(selectedVariant)
            ? selectedVariant
            : DEFAULT_VARIANT_VALUE;

    return (
        <Select
            value={value}
            onValueChange={(v) =>
                onSelectVariant(v === DEFAULT_VARIANT_VALUE ? undefined : (v ?? undefined))
            }
            disabled={disabled}
            items={items}
        >
            <SelectTrigger className={TOOLBAR_TRIGGER_CN}>
                <SelectValue />
            </SelectTrigger>
            <SelectContent
                side="top"
                align="start"
                alignItemWithTrigger={false}
                className="min-w-[160px]"
            >
                <SelectItem value={DEFAULT_VARIANT_VALUE}>
                    <span className="text-muted-foreground">Default variant</span>
                </SelectItem>
                {variants.map((variant) => (
                    <SelectItem key={variant} value={variant}>
                        <span className="capitalize">{variant}</span>
                    </SelectItem>
                ))}
            </SelectContent>
        </Select>
    );
};

export default VariantSelector;
