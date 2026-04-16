/**
 * Agent Selector Component
 *
 * 选择 OpenCode Agent 的下拉选择器
 * 参考 Palot 的样式设计
 *
 * @module components/OpenCode/AgentSelector
 */

import React from "react";
import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from "../../ui/select";
import type { OpenCodeAgentConfig } from "../../../shared/types/session";

// ============================================================================
// Shared toolbar trigger styles
// ============================================================================

/**
 * SelectTrigger 覆盖样式，使用 `!` 修饰符覆盖基础组件样式
 */
const TOOLBAR_TRIGGER_CN =
    "h-7! gap-1 border-none bg-transparent! hover:bg-muted! px-2! py-0! text-xs shadow-none transition-colors";

// ============================================================================
// Types
// ============================================================================

interface AgentSelectorProps {
    /** 可用的 Agent 列表 */
    agents: OpenCodeAgentConfig[];
    /** 当前选中的 Agent 名称 */
    selectedAgent: string | null;
    /** 默认 Agent（从配置中获取） */
    defaultAgent?: string;
    /** 选择 Agent 的回调 */
    onSelectAgent: (agentName: string) => void;
    /** 是否禁用 */
    disabled?: boolean;
}

// ============================================================================
// Component
// ============================================================================

export const AgentSelector: React.FC<AgentSelectorProps> = ({
    agents,
    selectedAgent,
    defaultAgent,
    onSelectAgent,
    disabled,
}) => {
    if (agents.length === 0) return null;

    // 确定要显示的 Agent
    // 如果首选名称不匹配任何可用 Agent，回退到已知有效的 Agent
    const preferred = selectedAgent ?? defaultAgent ?? agents[0]?.name ?? "build";
    const currentAgentObj =
        agents.find((a) => a.name === preferred) ??
        agents.find((a) => a.name === defaultAgent) ??
        agents[0];
    const currentAgent = currentAgentObj?.name ?? preferred;

    // 构建 items 映射（用于 SelectValue 解析标签）
    const items: Record<string, string> = {};
    for (const agent of agents) {
        items[agent.name] = agent.title || agent.name;
    }

    return (
        <Select
            value={currentAgent}
            onValueChange={(v) => {
                if (v !== null) onSelectAgent(v);
            }}
            disabled={disabled}
            items={items}
        >
            <SelectTrigger className={TOOLBAR_TRIGGER_CN}>
                <span className="flex items-center gap-1.5">
                    {currentAgentObj?.color && (
                        <span
                            className="inline-block size-2 rounded-full"
                            style={{ backgroundColor: currentAgentObj.color }}
                        />
                    )}
                    <span className="capitalize">{currentAgent}</span>
                </span>
            </SelectTrigger>
            <SelectContent side="top" align="start" alignItemWithTrigger={false}>
                {agents.map((agent) => (
                    <SelectItem key={agent.name} value={agent.name}>
                        <div className="flex flex-col gap-0.5">
                            <div className="flex items-center gap-2">
                                {agent.color && (
                                    <span
                                        className="inline-block size-2 rounded-full"
                                        style={{ backgroundColor: agent.color }}
                                    />
                                )}
                                <span className="capitalize">{agent.title || agent.name}</span>
                            </div>
                            {agent.description && (
                                <span className="ml-6 text-[10px] text-muted-foreground">
                                    {agent.description}
                                </span>
                            )}
                        </div>
                    </SelectItem>
                ))}
            </SelectContent>
        </Select>
    );
};

export default AgentSelector;
