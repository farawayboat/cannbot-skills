/**
 * Status Bar Component
 *
 * 输入框下方的状态栏，显示连接状态、显示模式、上下文使用率和 Git 分支
 * 参考 Palot 的 prompt-toolbar.tsx 设计
 *
 * @module components/OpenCode/StatusBar
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Code, Monitor, Wifi, WifiOff, GitBranch, List, Maximize, Wrench, BookOpen } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import { Tooltip, TooltipContent, TooltipTrigger } from "../../ui/tooltip";
import { useOpenCodeDisplayMode, useOpenCodeStore } from "../../stores/opencodeStore";
import { TeamSelector } from "./TeamSelector";
import { ParallelRunningIndicator } from "./ParallelRunningIndicator";
import { WorkspaceSelector } from "./WorkspaceSelector";
import type {
    OpenCodeDisplayMode,
    OpenCodeVcsData,
    OpenCodeContextUsage,
    OpenCodeCompactionConfig,
    OpenCodeProvidersData,
    OpenCodeMessage,
    OpenCodeModelRef,
} from "../../../shared/types/session";
import { formatPercentage, computeContextUsage } from "../../lib/session-metrics";

// ============================================================================
// Types
// ============================================================================

interface StatusBarProps {
    /** VCS 数据（Git 分支等） */
    vcsData: OpenCodeVcsData | null;
    /** 是否已连接 */
    isConnected: boolean;
    /** 会话是否正在运行 */
    isWorking?: boolean;
    /** ESC 按下次数（用于中断提示） */
    interruptCount?: number;
    /** 当前会话 ID */
    sessionId?: string;
    /** Provider 数据（用于上下文限制查找） */
    providers?: OpenCodeProvidersData | null;
    /** 压缩配置 */
    compaction?: OpenCodeCompactionConfig;
    /** 当前会话的消息列表 */
    messages?: OpenCodeMessage[];
    /** 当前选择的模型 */
    selectedModel?: OpenCodeModelRef | null;
    /** Skills 弹窗是否打开 */
    skillsDialogOpen?: boolean;
    /** 打开 Skills 弹窗的回调 */
    onOpenSkillsDialog?: () => void;
    /** MCP 面板是否打开 */
    mcpPanelOpen?: boolean;
    /** 打开 MCP 面板的回调 */
    onOpenMcpPanel?: () => void;
    /** Review Panel 是否打开 */
    reviewPanelOpen?: boolean;
    /** 打开 Review Panel 的回调 */
    onOpenReviewPanel?: () => void;
    /** 切 tab 回调（用于 ParallelRunningIndicator 的 popover 点击） */
    onSwitchTo?: (sessionId: string) => void;
    /** 打开 User Allowlist Manager */
    onOpenAllowlistManager?: () => void;
    /** VS Code API for postMessage communication */
    vscode?: any;
    /** 是否处于 Team 模式 */
    isTeamMode?: boolean;
    /** 当前 Team 名称 */
    currentTeamName?: string;
    /** Team 模式变化回调 */
    onTeamModeChange?: (isTeamMode: boolean, teamName?: string) => void;
}

// ============================================================================
// Constants
// ============================================================================

const DISPLAY_MODE_CYCLE: OpenCodeDisplayMode[] = ["default", "verbose"];
const DISPLAY_MODE_LABELS: Record<OpenCodeDisplayMode, string> = {
    default: "Default",
    verbose: "Verbose",
};
const DISPLAY_MODE_ICONS: Record<OpenCodeDisplayMode, typeof List> = {
    default: List,
    verbose: Maximize,
};

// ============================================================================
// Animated Icon Switcher Component
// ============================================================================

interface AnimatedIconSwitcherProps {
    icon: React.ElementType;
    mode: OpenCodeDisplayMode;
}

/**
 * 带动画的图标切换组件
 * 图标切换时有旋转和淡入淡出效果
 */
function AnimatedIconSwitcher({ icon: Icon, mode }: AnimatedIconSwitcherProps) {
    return (
        <AnimatePresence mode="wait">
            <motion.div
                key={mode}
                initial={{ opacity: 0, rotate: -90, scale: 0.5 }}
                animate={{ opacity: 1, rotate: 0, scale: 1 }}
                exit={{ opacity: 0, rotate: 90, scale: 0.5 }}
                transition={{
                    duration: 0.2,
                    ease: "easeInOut",
                }}
                className="flex items-center justify-center"
            >
                <Icon className="size-3" />
            </motion.div>
        </AnimatePresence>
    );
}

// ============================================================================
// Display Mode Segmented Toggle Component
// ============================================================================

interface DisplayModeToggleProps {
    displayMode: OpenCodeDisplayMode;
    onChange: (mode: OpenCodeDisplayMode) => void;
}

/**
 * 显示模式分段切换按钮
 * 样式：[图标+文字 default][图标+文字 verbose]
 * 点击对应图标切换到对应模式，带有平滑的滑块动画
 */
function DisplayModeToggle({ displayMode, onChange }: DisplayModeToggleProps) {
    const modes: OpenCodeDisplayMode[] = ["default", "verbose"];
    const buttonRefs = React.useRef<(HTMLButtonElement | null)[]>([]);

    // 计算滑块位置和宽度
    const getSliderStyle = useCallback(() => {
        const activeIndex = modes.indexOf(displayMode);
        const button = buttonRefs.current[activeIndex];
        if (!button) {
            return { x: 2, width: 60 };
        }
        const parent = button.parentElement;
        if (!parent) {
            return { x: 2, width: 60 };
        }
        const parentRect = parent.getBoundingClientRect();
        const buttonRect = button.getBoundingClientRect();
        return {
            x: buttonRect.left - parentRect.left - 2, // 减去 padding
            width: buttonRect.width,
        };
    }, [displayMode]);

    const [sliderStyle, setSliderStyle] = React.useState({ x: 2, width: 60 });

    React.useEffect(() => {
        // 延迟计算以确保 DOM 已渲染
        const timer = setTimeout(() => {
            setSliderStyle(getSliderStyle());
        }, 0);
        return () => clearTimeout(timer);
    }, [displayMode, getSliderStyle]);

    // 窗口大小变化时重新计算
    React.useEffect(() => {
        const handleResize = () => {
            setSliderStyle(getSliderStyle());
        };
        window.addEventListener("resize", handleResize);
        return () => window.removeEventListener("resize", handleResize);
    }, [getSliderStyle]);

    return (
        <div className="relative flex items-center rounded-md bg-white/5 p-0.5">
            {/* 滑块背景动画 */}
            <motion.div
                className="absolute h-[calc(100%-4px)] rounded-sm bg-white/10 shadow-sm"
                initial={false}
                animate={{
                    x: sliderStyle.x,
                    width: sliderStyle.width,
                }}
                transition={{
                    type: "spring",
                    stiffness: 400,
                    damping: 30,
                }}
            />

            {modes.map((mode, index) => {
                const Icon = DISPLAY_MODE_ICONS[mode];
                const isActive = displayMode === mode;

                return (
                    <motion.button
                        key={mode}
                        ref={(el) => {
                            buttonRefs.current[index] = el;
                        }}
                        type="button"
                        onClick={() => onChange(mode)}
                        className={cn(
                            "relative z-10 flex h-5 items-center gap-1 px-1.5 transition-colors",
                            isActive
                                ? "text-foreground font-medium"
                                : "text-muted-foreground/60 hover:text-muted-foreground",
                        )}
                        whileTap={{ scale: 0.95 }}
                    >
                        <Icon className="size-3 shrink-0" />
                        <span className="text-[10px]">{DISPLAY_MODE_LABELS[mode]}</span>
                    </motion.button>
                );
            })}
        </div>
    );
}

// ============================================================================
// Context Circle Component
// ============================================================================

interface ContextCircleProps {
    percentage: number;
    size?: number;
    strokeWidth?: number;
}

function ContextCircle({ percentage, size = 12, strokeWidth = 1.5 }: ContextCircleProps) {
    const radius = (size - strokeWidth) / 2;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference - (Math.min(percentage, 100) / 100) * circumference;

    const strokeColor =
        percentage >= 90
            ? "stroke-red-400"
            : percentage >= 70
                ? "stroke-yellow-400"
                : "stroke-current";

    return (
        <svg
            width={size}
            height={size}
            viewBox={`0 0 ${size} ${size}`}
            className="shrink-0"
            aria-hidden="true"
        >
            <circle
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                className="stroke-muted-foreground/15"
                strokeWidth={strokeWidth}
            />
            <circle
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                className={strokeColor}
                strokeWidth={strokeWidth}
                strokeDasharray={circumference}
                strokeDashoffset={offset}
                strokeLinecap="round"
                transform={`rotate(-90 ${size / 2} ${size / 2})`}
            />
        </svg>
    );
}

// ============================================================================
// Context Usage Indicator Component
// ============================================================================

interface ContextUsageIndicatorProps {
    messages: OpenCodeMessage[];
    providers?: OpenCodeProvidersData | null;
    compaction?: OpenCodeCompactionConfig;
    selectedModel?: OpenCodeModelRef | null;
}

function ContextUsageIndicator({ messages, providers, compaction, selectedModel }: ContextUsageIndicatorProps) {
    const getModelLimit = useCallback(
        (providerID: string, modelID: string) => {
            if (!providers?.providers) return undefined;
            for (const provider of providers.providers) {
                if (provider.id !== providerID) continue;
                const model = provider.models[modelID];
                if (model?.limit?.context) {
                    return {
                        context: model.limit.context,
                        output: model.limit.output ?? 4096,
                    };
                }
            }
            return undefined;
        },
        [providers],
    );

    const compactionOptions = useMemo(
        () => (compaction ? { auto: compaction.auto, reserved: compaction.reserved } : undefined),
        [compaction],
    );

    const usage = computeContextUsage(messages, getModelLimit, compactionOptions);

    // 获取当前选择模型的上下文限制（用于显示默认值）
    const selectedModelLimit = useMemo(() => {
        if (!selectedModel || !providers?.providers) return 128000;
        const provider = providers.providers.find(p => p.id === selectedModel.providerID);
        if (!provider) return 128000;
        const model = provider.models[selectedModel.modelID];
        // 只有当 context > 0 时才使用，否则使用默认值
        return model?.limit?.context && model.limit.context > 0 ? model.limit.context : 128000;
    }, [selectedModel, providers]);

    // 如果没有使用数据，显示 0%（会话刚开始时）
    const displayUsage = useMemo(
        () => usage ?? {
            lastMessageTokens: 0,
            contextLimit: selectedModelLimit,
            percentage: 0,
            providerID: selectedModel?.providerID ?? "",
            modelID: selectedModel?.modelID ?? "",
            compactionThreshold: null,
            compactionPercentage: null,
        },
        [usage, selectedModelLimit, selectedModel],
    );

    const pct = displayUsage.percentage;
    const color = pct >= 90 ? "text-red-400" : pct >= 70 ? "text-yellow-400" : "";

    const compPct = displayUsage.compactionPercentage;
    const compColor =
        compPct != null && compPct >= 100
            ? "text-red-400"
            : compPct != null && compPct >= 80
                ? "text-yellow-400"
                : "text-muted-foreground/60";

    return (
        <Tooltip>
            <TooltipTrigger
                render={
                    <span
                        className={cn(
                            "inline-flex cursor-default items-center gap-1 tabular-nums transition-colors hover:text-foreground",
                            color,
                        )}
                    />
                }
            >
                <ContextCircle percentage={pct} size={12} strokeWidth={1.5} />
                <span>{formatPercentage(pct)}</span>
            </TooltipTrigger>
            <TooltipContent side="top" align="end">
                <div className="space-y-1.5 text-xs">
                    <p className="font-medium">上下文窗口</p>
                    <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-muted-foreground">
                        <span>使用率</span>
                        <span className="text-right tabular-nums">{formatPercentage(pct)}</span>
                        <span>词元</span>
                        <span className="text-right tabular-nums">
                            {displayUsage.lastMessageTokens.toLocaleString()}
                        </span>
                        <span>限制</span>
                        <span className="text-right tabular-nums">
                            {displayUsage.contextLimit.toLocaleString()}
                        </span>
                    </div>
                    {displayUsage.compactionThreshold != null && compPct != null && (
                        <div className="border-t border-border/30 pt-1">
                            <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-muted-foreground">
                                <span>压缩阈值</span>
                                <span className={cn("text-right tabular-nums", compColor)}>
                                    {compPct >= 100
                                        ? "立即"
                                        : `${displayUsage.compactionThreshold.toLocaleString()} 词元`}
                                </span>
                                <span>剩余</span>
                                <span className={cn("text-right tabular-nums", compColor)}>
                                    {compPct >= 100
                                        ? "已溢出"
                                        : `${(displayUsage.compactionThreshold - displayUsage.lastMessageTokens).toLocaleString()} 词元`}
                                </span>
                            </div>
                        </div>
                    )}
                </div>
            </TooltipContent>
        </Tooltip>
    );
}

// ============================================================================
// Allowlist Pin Count Button (R4.5 M4)
// ============================================================================

interface AllowlistPinButtonProps {
    onClick: () => void;
}

const AllowlistPinButton: React.FC<AllowlistPinButtonProps> = ({ onClick }) => {
    const [pinCount, setPinCount] = useState(0);

    useEffect(() => {
        const handleMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "pinCountLoaded" && typeof msg.count === "number") {
                setPinCount(msg.count);
            }
        };
        window.addEventListener("message", handleMessage);
        // Request pin count
        if ((window as any).vscode) {
            (window as any).vscode.postMessage({ type: "getPinCount" });
        }
        return () => window.removeEventListener("message", handleMessage);
    }, []);

    if (pinCount === 0) return null;

    return (
        <button
            type="button"
            onClick={onClick}
            className="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-medium transition-colors hover:bg-white/10"
            title="管理用户永久白名单"
        >
            <span className="text-emerald-400/80" aria-hidden="true">&#128274;</span>
            <span className="text-emerald-400/80">{pinCount} 条授权</span>
        </button>
    );
};

// ============================================================================
// Status Bar Component
// ============================================================================

export const StatusBar: React.FC<StatusBarProps> = ({
    vcsData,
    isConnected,
    isWorking,
    interruptCount,
    sessionId,
    providers,
    compaction,
    messages,
    selectedModel,
    skillsDialogOpen,
    onOpenSkillsDialog,
    mcpPanelOpen,
    onOpenMcpPanel,
    reviewPanelOpen,
    onOpenReviewPanel,
    onSwitchTo,
    onOpenAllowlistManager,
    vscode,
    isTeamMode = false,
    currentTeamName,
    onTeamModeChange,
}) => {
    // 显示模式状态 - 暂时隐藏切换按钮
    // const displayMode = useOpenCodeDisplayMode();
    // const setDisplayMode = useOpenCodeStore((state) => state.setDisplayMode);

    return (
        <div className="flex min-w-0 items-center gap-3 overflow-hidden px-2 pt-1 pb-1.5 text-[11px] text-muted-foreground/60">
            {/* 左侧 — 环境 + 连接 + 中断提示 */}
            <div className="flex shrink-0 items-center gap-3">
                {/* 环境标识 */}
                <div className="flex items-center gap-1">
                    <Monitor className="size-3" />
                    <span>Local</span>
                </div>

                {/* 连接状态 */}
                {!isConnected && (
                    <div className="flex items-center gap-1 text-yellow-500/70">
                        <WifiOff className="size-3" />
                        <span>Disconnected</span>
                    </div>
                )}

                {/* ESC 中断提示 */}
                {isConnected && isWorking && (
                    <div
                        className={cn(
                            "flex items-center gap-1 transition-colors",
                            interruptCount && interruptCount > 0 ? "text-orange-400" : "",
                        )}
                    >
                        <kbd className="rounded border border-border px-1 py-0.5 font-mono text-[10px] leading-none">
                            Esc
                        </kbd>
                        <span>
                            {interruptCount && interruptCount > 0
                                ? "再按一次停止"
                                : "中断"}
                        </span>
                    </div>
                )}
            </div>

            {/* 右侧 — Skills + MCP 状态 + 上下文使用率 + Git 分支 + 显示模式 */}
            <div className="ml-auto flex min-w-0 items-center gap-3 overflow-hidden">
                {/* Skills 按钮 */}
                {onOpenSkillsDialog && (
                    <Tooltip>
                        <TooltipTrigger
                            render={
                                <button
                                    type="button"
                                    onClick={onOpenSkillsDialog}
                                    className={cn(
                                        "inline-flex cursor-default items-center gap-1 rounded-md px-1.5 py-0.5 transition-colors",
                                        skillsDialogOpen
                                            ? "bg-[var(--vscode-progressBar-background)]/20 text-[var(--vscode-progressBar-background)]"
                                            : "bg-white/5 hover:bg-white/10 hover:text-foreground"
                                    )}
                                >
                                    <BookOpen className="size-3" />
                                    <span>Skills</span>
                                </button>
                            }
                        />
                        <TooltipContent side="top" align="end">
                            <p className="text-xs">管理 Skills</p>
                        </TooltipContent>
                    </Tooltip>
                )}

                {/* MCP 服务器状态 */}
                {onOpenMcpPanel && (
                    <Tooltip>
                        <TooltipTrigger
                            render={
                                <button
                                    type="button"
                                    onClick={onOpenMcpPanel}
                                    className={cn(
                                        "inline-flex cursor-default items-center gap-1 rounded-md px-1.5 py-0.5 transition-colors",
                                        mcpPanelOpen
                                            ? "bg-[var(--vscode-progressBar-background)]/20 text-[var(--vscode-progressBar-background)]"
                                            : "bg-white/5 hover:bg-white/10 hover:text-foreground"
                                    )}
                                >
                                    <Wrench className="size-3" />
                                    <span>MCP</span>
                                </button>
                            }
                        />
                        <TooltipContent side="top" align="end">
                            <p className="text-xs">管理 MCP 服务器</p>
                        </TooltipContent>
                    </Tooltip>
                )}

                {/* Team Selector */}
                {vscode && (
                    <TeamSelector
                        vscode={vscode}
                        isTeamMode={isTeamMode}
                        currentTeamName={currentTeamName}
                        onTeamModeChange={onTeamModeChange}
                    />
                )}

                {/* Phase 5：Workspace Selector（多 workspace 时显示） */}
                {vscode && <WorkspaceSelector vscode={vscode} />}

                {/* R4.5 M3-4：多并行指示（≥ 2 session 在跑时显示） */}
                {onSwitchTo && <ParallelRunningIndicator onSwitchTo={onSwitchTo} />}

                {/* Review Panel 按钮 - 暂时隐藏 */}
                {/* {onOpenReviewPanel && (
                    <Tooltip>
                        <TooltipTrigger
                            render={
                                <button
                                    type="button"
                                    onClick={onOpenReviewPanel}
                                    className={cn(
                                        "inline-flex cursor-default items-center gap-1 rounded-md px-1.5 py-0.5 transition-colors",
                                        reviewPanelOpen
                                            ? "bg-orange-500/20 text-orange-400"
                                            : "bg-white/5 hover:bg-white/10 hover:text-foreground"
                                    )}
                                >
                                    <Code className="size-3" />
                                    <span>Diff</span>
                                </button>
                            }
                        />
                        <TooltipContent side="top" align="end">
                            <p className="text-xs">查看代码更改 (Ctrl+Shift+D)</p>
                        </TooltipContent>
                    </Tooltip>
                )} */}

                {/* 上下文使用率 */}
                {sessionId && messages && (
                    <ContextUsageIndicator
                        messages={messages}
                        providers={providers}
                        compaction={compaction}
                        selectedModel={selectedModel}
                    />
                )}

                {/* R4.5 M4：用户永久白名单 Pin 计数 */}
                {onOpenAllowlistManager && vscode && <AllowlistPinButton onClick={onOpenAllowlistManager} />}

                {/* Git 分支 */}
                {vcsData?.branch && (
                    <div className="flex items-center gap-1">
                        <GitBranch className="size-3" />
                        <span className="max-w-[140px] truncate">{vcsData.branch}</span>
                    </div>
                )}

                {/* 显示模式切换（带动画）- 暂时隐藏 */}
                {/* <DisplayModeToggle displayMode={displayMode} onChange={setDisplayMode} /> */}
            </div>
        </div>
    );
};

export default StatusBar;
