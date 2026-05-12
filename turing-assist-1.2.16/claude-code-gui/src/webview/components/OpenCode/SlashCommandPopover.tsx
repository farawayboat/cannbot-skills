/**
 * Slash Command Popover
 *
 * 输入 `/` 时显示的命令选择器
 * 支持模糊搜索、键盘导航
 *
 * @module components/OpenCode/SlashCommandPopover
 */

import fuzzysort from "fuzzysort";
import {
    BookOpen,
    Cloud,
    Code,
    GitFork,
    LucideIcon,
    MessageSquare,
    Redo2,
    Search,
    Settings,
    Sparkles,
    Terminal,
    Trash2,
    Undo2,
    Users,
    Wrench,
} from "lucide-react";
import React, {
    forwardRef,
    memo,
    useCallback,
    useEffect,
    useImperativeHandle,
    useMemo,
    useRef,
    useState,
} from "react";
import {
    CLIENT_COMMANDS,
    SlashCommand,
    SlashCommandAction,
} from "../../../shared/types/slash-commands";
import { cn } from "../../../shared/utils/cn";
import { getVSCode } from "../../hooks/useVSCode";

// ============================================================================
// Types
// ============================================================================

/**
 * 服务器命令类型（从 SDK 获取）
 */
export interface ServerCommand {
    name: string;
    description?: string;
    source: "command" | "mcp" | "skill";
}

/**
 * SlashCommandPopover 暴露的方法
 */
export interface SlashCommandPopoverHandle {
    /** 处理键盘事件，返回 true 表示已消费 */
    handleKeyDown: (e: React.KeyboardEvent) => boolean;
}

/**
 * SlashCommandPopover 属性
 */
interface SlashCommandPopoverProps {
    /** 搜索查询（/ 后面的文本） */
    query: string;
    /** 是否显示 */
    open: boolean;
    /** 是否启用 */
    enabled: boolean;
    /** 工作目录 */
    directory: string | null;
    /** 服务器命令列表 */
    serverCommands?: ServerCommand[];
    /** 选择命令回调 */
    onSelect: (command: string) => void;
    /** 打开skills选择器回调 */
    onSkillsOpen?: () => void;
    /** 打开connect对话框回调 */
    onConnectOpen?: () => void;
    /** 打开team选择器回调 */
    onTeamOpen?: () => void;
    /** 关闭回调 */
    onClose: () => void;
}

// ============================================================================
// Constants
// ============================================================================

/**
 * 命令图标映射
 */
const COMMAND_ICONS: Record<string, LucideIcon> = {
    undo: Undo2,
    redo: Redo2,
    compact: Sparkles,
    fork: GitFork,
    skills: BookOpen,
    clear: Trash2,
    init: Settings,
    review: Code,
    feedback: MessageSquare,
    mcp: Wrench,
    connect: Cloud,
    team: Users,
};

/**
 * 获取命令图标
 */
function getCommandIcon(name: string): LucideIcon {
    return COMMAND_ICONS[name] || Terminal;
}

/**
 * 将客户端命令转换为显示格式
 */
function clientCommandToDisplay(cmd: SlashCommand): DisplayCommand {
    return {
        name: cmd.name,
        description: cmd.description,
        source: "client",
        action: cmd.action,
        shortcut: cmd.shortcut,
        Icon: getCommandIcon(cmd.name),
    };
}

/**
 * 翻译缓存
 */
const translationCache = new Map<string, string>();

/**
 * 待翻译的队列（避免重复请求）
 */
const pendingTranslations = new Map<string, Promise<string>>();

/**
 * 调用后端翻译 API
 * @param text 要翻译的文本
 * @returns 翻译后的文本
 */
async function translateText(text: string): Promise<string> {
    // 检查缓存
    const cached = translationCache.get(text);
    if (cached) return cached;

    // 检查是否已有相同的请求在进行中
    const pending = pendingTranslations.get(text);
    if (pending) return pending;

    // 创建新的翻译请求
    const translationPromise = (async () => {
        try {
            const vscode = getVSCode();
            if (vscode) {
                return new Promise<string>((resolve) => {
                    const handleMessage = (event: MessageEvent) => {
                        const message = event.data;
                        if (message.type === "opencode.translated" && message.original === text) {
                            window.removeEventListener("message", handleMessage);
                            const translated = message.translated || text;
                            translationCache.set(text, translated);
                            resolve(translated);
                        }
                    };
                    window.addEventListener("message", handleMessage);

                    // 设置超时
                    setTimeout(() => {
                        window.removeEventListener("message", handleMessage);
                        resolve(text); // 超时返回原文
                    }, 5000);

                    vscode.postMessage({
                        type: "opencode.translate",
                        text,
                    });
                });
            }
            return text;
        } catch {
            return text;
        } finally {
            pendingTranslations.delete(text);
        }
    })();

    pendingTranslations.set(text, translationPromise);
    return translationPromise;
}

/**
 * 将服务器命令转换为显示格式
 */
function serverCommandToDisplay(cmd: ServerCommand): DisplayCommand {
    const rawDescription = cmd.description || `运行 /${cmd.name}`;

    // 检查缓存中是否有翻译
    const cachedTranslation = translationCache.get(rawDescription);

    return {
        name: cmd.name,
        description: cachedTranslation || rawDescription,
        source: "server",
        serverSource: cmd.source,
        Icon: getCommandIcon(cmd.name),
        _needsTranslation: !cachedTranslation && rawDescription !== `运行 /${cmd.name}`,
        _rawDescription: rawDescription,
    };
}

/**
 * 显示命令格式
 */
interface DisplayCommand {
    name: string;
    description: string;
    source: "client" | "server";
    serverSource?: "command" | "mcp" | "skill";
    action?: SlashCommandAction;
    shortcut?: string;
    Icon: LucideIcon;
    /** 是否需要翻译（内部使用） */
    _needsTranslation?: boolean;
    /** 原始描述（内部使用） */
    _rawDescription?: string;
}

// ============================================================================
// SlashCommandPopover Component
// ============================================================================

export const SlashCommandPopover = memo(
    forwardRef<SlashCommandPopoverHandle, SlashCommandPopoverProps>(
        function SlashCommandPopover(
            {
                query,
                open,
                enabled,
                directory,
                serverCommands = [],
                onSelect,
                onSkillsOpen,
                onConnectOpen,
                onTeamOpen,
                onClose,
            },
            ref
        ) {
            const [activeIndex, setActiveIndex] = useState(0);
            const listRef = useRef<HTMLDivElement>(null);
            const popoverRef = useRef<HTMLDivElement>(null);

            // 翻译结果状态（用于触发重新渲染）
            const [, forceUpdate] = useState(0);

            // 合并客户端和服务器命令
            const allCommands = useMemo<DisplayCommand[]>(() => {
                const clientCmds = CLIENT_COMMANDS.map(clientCommandToDisplay);
                const serverCmds = serverCommands
                    .filter((c) => c.source !== "skill") // skills通过单独的选择器访问
                    .map(serverCommandToDisplay);
                // 服务器命令在前，客户端命令在后
                return [...serverCmds, ...clientCmds];
            }, [serverCommands]);

            // 触发翻译（异步更新描述）
            useEffect(() => {
                const commandsToTranslate = allCommands.filter(cmd => cmd._needsTranslation && cmd._rawDescription);
                if (commandsToTranslate.length === 0) return;

                // 批量翻译
                let hasUpdates = false;
                Promise.all(
                    commandsToTranslate.map(async (cmd) => {
                        if (!cmd._rawDescription) return;
                        const translated = await translateText(cmd._rawDescription);
                        if (translated !== cmd._rawDescription) {
                            cmd.description = translated;
                            cmd._needsTranslation = false;
                            hasUpdates = true;
                        }
                    })
                ).then(() => {
                    // 翻译完成后触发重新渲染
                    if (hasUpdates) {
                        forceUpdate((n) => n + 1);
                    }
                });
            }, [allCommands]);

            // 模糊搜索过滤
            const filteredCommands = useMemo<DisplayCommand[]>(() => {
                if (!query) return allCommands;
                const results = fuzzysort.go(query, allCommands, {
                    keys: ["name", "description"],
                    threshold: 0.3,
                });
                return results.map((r) => r.obj);
            }, [allCommands, query]);

            // 重置活动索引
            useEffect(() => {
                setActiveIndex(0);
            }, [filteredCommands.length, query]);

            // 自动滚动到活动项
            useEffect(() => {
                const list = listRef.current;
                if (!list) return;
                const active = list.querySelector("[data-active=true]");
                if (active) {
                    active.scrollIntoView({ block: "nearest" });
                }
            }, [activeIndex]);

            // 点击外部关闭
            useEffect(() => {
                if (!open) return;

                const handleClickOutside = (event: MouseEvent) => {
                    const popover = popoverRef.current;
                    if (popover && !popover.contains(event.target as Node)) {
                        onClose();
                    }
                };

                // 延迟添加事件监听器，避免立即触发
                const timeoutId = setTimeout(() => {
                    document.addEventListener("mousedown", handleClickOutside);
                }, 0);

                return () => {
                    clearTimeout(timeoutId);
                    document.removeEventListener("mousedown", handleClickOutside);
                };
            }, [open, onClose]);

            // 处理命令选择
            const handleSelect = useCallback(
                (cmd: DisplayCommand) => {
                    if (cmd.action === "skills") {
                        // skills 命令直接打开skills选择器
                        onClose();
                        onSkillsOpen?.();
                    } else if (cmd.action === "connect") {
                        // connect 命令打开 provider 连接对话框
                        onClose();
                        onConnectOpen?.();
                    } else if (cmd.action === "team") {
                        // team 命令打开 team 选择器
                        onClose();
                        onTeamOpen?.();
                    } else {
                        // 其他命令（包括 fork）将命令文本插入到输入框
                        onSelect(`/${cmd.name}`);
                    }
                },
                [onSelect, onClose, onSkillsOpen, onConnectOpen, onTeamOpen]
            );

            // 键盘事件处理
            const handleKeyDown = useCallback(
                (e: React.KeyboardEvent): boolean => {
                    // 弹窗未打开时不处理
                    if (!open) return false;

                    // Escape 键总是关闭弹窗
                    if (e.key === "Escape") {
                        e.preventDefault();
                        onClose();
                        return true;
                    }

                    // 没有命令时不处理其他键
                    if (filteredCommands.length === 0) return false;

                    switch (e.key) {
                        case "ArrowDown": {
                            e.preventDefault();
                            setActiveIndex(
                                (i) => (i + 1) % filteredCommands.length
                            );
                            return true;
                        }
                        case "ArrowUp": {
                            e.preventDefault();
                            setActiveIndex(
                                (i) =>
                                    (i - 1 + filteredCommands.length) %
                                    filteredCommands.length
                            );
                            return true;
                        }
                        case "Tab":
                        case "Enter": {
                            e.preventDefault();
                            const selected = filteredCommands[activeIndex];
                            if (selected) handleSelect(selected);
                            return true;
                        }
                        default:
                            return false;
                    }
                },
                [open, filteredCommands, activeIndex, handleSelect, onClose]
            );

            // 暴露方法给父组件
            useImperativeHandle(ref, () => ({ handleKeyDown }), [handleKeyDown]);

            if (!open || !enabled) return null;

            return (
                <div
                    ref={popoverRef}
                    role="listbox"
                    className="absolute inset-x-0 bottom-full z-50 mb-2 origin-bottom-left overflow-hidden rounded-xl border border-white/10 bg-[#1a1a1a] shadow-2xl backdrop-blur-xl"
                    onMouseDown={(e) => e.preventDefault()}
                >
                    {/* 搜索头部 */}
                    <div className="flex items-center gap-2 border-b border-white/5 px-3 py-2">
                        <Search className="size-3.5 shrink-0 text-white/50" />
                        <span className="text-sm text-white/50">
                            搜索命令
                        </span>
                    </div>

                    {/* 命令列表 */}
                    <div
                        ref={listRef}
                        className="max-h-72 overflow-y-auto py-1"
                    >
                        {filteredCommands.length === 0 ? (
                            <div className="py-8 text-center text-sm text-white/40">
                                未找到命令
                            </div>
                        ) : (
                            filteredCommands.map((cmd, idx) => (
                                <CommandItem
                                    key={`${cmd.source}-${cmd.name}`}
                                    command={cmd}
                                    isActive={idx === activeIndex}
                                    onSelect={() => handleSelect(cmd)}
                                    onHover={() => setActiveIndex(idx)}
                                />
                            ))
                        )}
                    </div>

                    {/* 快捷键提示 */}
                    <div className="flex items-center gap-3 border-t border-white/5 px-3 py-2 text-xs text-white/40">
                        <span>
                            <kbd className="rounded bg-white/10 px-1 py-0.5">
                                ↑
                            </kbd>
                            <kbd className="ml-0.5 rounded bg-white/10 px-1 py-0.5">
                                ↓
                            </kbd>{" "}
                            导航
                        </span>
                        <span>
                            <kbd className="rounded bg-white/10 px-1 py-0.5">
                                Enter
                            </kbd>{" "}
                            选择
                        </span>
                        <span>
                            <kbd className="rounded bg-white/10 px-1 py-0.5">
                                Esc
                            </kbd>{" "}
                            关闭
                        </span>
                    </div>
                </div>
            );
        }
    )
);

// ============================================================================
// CommandItem Component
// ============================================================================

interface CommandItemProps {
    command: DisplayCommand;
    isActive: boolean;
    onSelect: () => void;
    onHover: () => void;
}

const CommandItem = memo(function CommandItem({
    command,
    isActive,
    onSelect,
    onHover,
}: CommandItemProps) {
    const { Icon } = command;

    return (
        <button
            type="button"
            data-active={isActive}
            className={cn(
                "flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm transition-colors",
                isActive
                    ? "bg-orange-500/10 text-orange-400"
                    : "text-white/80 hover:bg-white/5"
            )}
            onClick={onSelect}
            onMouseEnter={onHover}
        >
            <div className="flex min-w-0 items-center gap-2">
                <Icon className="size-4 shrink-0 text-white/50" />
                <span className="font-medium">/{command.name}</span>
                {command.description && (
                    <span className="truncate text-white/50">
                        {command.description}
                    </span>
                )}
            </div>
            <div className="flex shrink-0 items-center gap-2">
                {command.serverSource === "mcp" && (
                    <span className="rounded bg-purple-500/20 px-1.5 py-0.5 text-[10px] font-medium text-purple-400">
                        mcp
                    </span>
                )}
                {command.shortcut && (
                    <span className="text-xs text-white/40">
                        {command.shortcut}
                    </span>
                )}
            </div>
        </button>
    );
});

export default SlashCommandPopover;
