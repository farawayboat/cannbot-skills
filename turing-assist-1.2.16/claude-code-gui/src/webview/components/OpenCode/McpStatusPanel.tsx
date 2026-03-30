/**
 * OpenCode MCP Status Panel
 *
 * OpenCode 模式专用的 MCP 服务器状态面板
 * 使用独立的 `useOpenCodeMCPStore`，与 Claude Code 模式完全隔离
 *
 * 功能：
 * - 显示已配置的 MCP 服务器列表及其状态
 * - 支持启用/禁用服务器
 * - 点击打开配置对话框
 * - 手动刷新配置
 *
 * @module components/OpenCode/McpStatusPanel
 */

import React, { memo, useCallback, useEffect, useRef, useState } from "react";
import {
    CheckCircle2,
    XCircle,
    AlertCircle,
    Loader2,
    Power,
    Settings,
    Plus,
    Wrench,
    Globe,
    Terminal,
    RefreshCw,
    Trash2,
} from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import {
    useOpenCodeMCPStore,
    type OpenCodeMCPServerState,
    type OpenCodeMCPServerStatus,
    isBuiltInMCPName,
} from "../../stores/opencodeMcpStore";
import { getVSCode } from "../../hooks/useVSCode";
import {
    Dialog,
    DialogContent,
    DialogHeader,
    DialogTitle,
    DialogDescription,
    DialogFooter,
    DialogClose,
} from "../../ui/dialog";
import { Button } from "../../ui/button";

// ============================================================================
// Types
// ============================================================================

interface McpStatusPanelProps {
    /** 是否打开 */
    open: boolean;
    /** 打开/关闭状态变化回调 */
    onOpenChange?: (open: boolean) => void;
    /** 打开配置对话框回调 */
    onOpenConfig: (serverId?: string) => void;
    /** 关闭面板回调 */
    onClose: () => void;
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * 获取状态图标和颜色
 */
function getStatusInfo(status: OpenCodeMCPServerStatus): {
    icon: React.ReactNode;
    color: string;
    text: string;
} {
    switch (status) {
        case "connected":
            return {
                icon: <CheckCircle2 className="size-3.5" />,
                color: "text-green-400",
                text: "已连接",
            };
        case "connecting":
            return {
                icon: <Loader2 className="size-3.5 animate-spin" />,
                color: "text-yellow-400",
                text: "连接中",
            };
        case "error":
            return {
                icon: <XCircle className="size-3.5" />,
                color: "text-red-400",
                text: "连接错误",
            };
        case "disabled":
            return {
                icon: <Power className="size-3.5" />,
                color: "text-white/30",
                text: "已禁用",
            };
        case "disconnected":
        default:
            return {
                icon: <AlertCircle className="size-3.5" />,
                color: "text-white/50",
                text: "未连接",
            };
    }
}

/**
 * 获取服务器图标
 */
function getServerIcon(server: OpenCodeMCPServerState): React.ReactNode {
    if (server.config.icon) {
        // 如果是 emoji，直接显示
        if (server.config.icon.length <= 2) {
            return <span className="text-base">{server.config.icon}</span>;
        }
        // 否则显示为图片
        return (
            <img
                src={server.config.icon}
                alt={server.config.name}
                className="size-4 rounded"
            />
        );
    }
    // 根据服务器类型返回不同图标
    if (server.config.type === "remote") {
        return <Globe className="size-4" />;
    }
    return <Terminal className="size-4" />;
}

// ============================================================================
// ServerItem Component
// ============================================================================

interface ServerItemProps {
    server: OpenCodeMCPServerState;
    onToggle: () => void;
    onConfigure: () => void;
    onDelete: () => void;
}

const ServerItem = memo(function ServerItem({
    server,
    onToggle,
    onConfigure,
    onDelete,
}: ServerItemProps) {
    const statusInfo = getStatusInfo(server.status);
    const toolCount = server.tools.length;
    const isBuiltIn = server.config.isBuiltIn || isBuiltInMCPName(server.config.id);

    return (
        <div className="flex items-center gap-3 px-3 py-2.5 hover:bg-white/5 transition-colors group">
            {/* 服务器图标 */}
            <div className="flex-shrink-0 text-white/50">
                {getServerIcon(server)}
            </div>

            {/* 服务器信息 */}
            <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-white/90 truncate">
                        {server.config.name}
                    </span>
                    {/* 内置标签 */}
                    {isBuiltIn && (
                        <span className="text-xs bg-blue-500/20 text-blue-400 px-1.5 py-0.5 rounded">
                            内置
                        </span>
                    )}
                    {/* 状态徽章 */}
                    <span className={cn("flex items-center gap-1 text-xs", statusInfo.color)}>
                        {statusInfo.icon}
                        <span>{statusInfo.text}</span>
                    </span>
                </div>
                {/* 工具数量 */}
                {toolCount > 0 && (
                    <div className="text-xs text-white/40 mt-0.5">
                        {toolCount} 个工具可用
                    </div>
                )}
                {/* 错误信息 */}
                {server.error && (
                    <div className="text-xs text-red-400/80 mt-0.5 truncate">
                        {server.error}
                    </div>
                )}
            </div>

            {/* 操作按钮 */}
            <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                {/* 启用/禁用 */}
                <button
                    type="button"
                    onClick={onToggle}
                    className={cn(
                        "p-1.5 rounded-md transition-colors",
                        server.config.enabled
                            ? "text-green-400 hover:bg-green-400/10"
                            : "text-white/30 hover:bg-white/10"
                    )}
                    title={server.config.enabled ? "禁用服务器" : "启用服务器"}
                >
                    <Power className="size-3.5" />
                </button>

                {/* 配置 */}
                <button
                    type="button"
                    onClick={onConfigure}
                    className="p-1.5 rounded-md text-white/50 hover:text-white/80 hover:bg-white/10 transition-colors"
                    title={isBuiltIn ? "查看配置" : "配置服务器"}
                >
                    <Settings className="size-3.5" />
                </button>

                {/* 删除 - 内置 MCP 不显示删除按钮 */}
                {!isBuiltIn && (
                    <button
                        type="button"
                        onClick={onDelete}
                        className="p-1.5 rounded-md text-white/50 hover:text-red-400 hover:bg-red-400/10 transition-colors"
                        title="删除服务器"
                    >
                        <Trash2 className="size-3.5" />
                    </button>
                )}
            </div>
        </div>
    );
});

// ============================================================================
// McpStatusPanel Component
// ============================================================================

export const McpStatusPanel = memo(function McpStatusPanel({
    open,
    onOpenChange,
    onOpenConfig,
    onClose,
}: McpStatusPanelProps) {
    const servers = useOpenCodeMCPStore((state) => state.servers);
    const toggleServer = useOpenCodeMCPStore((state) => state.toggleServer);
    const deleteServer = useOpenCodeMCPStore((state) => state.deleteServer);
    const setSelectedServer = useOpenCodeMCPStore((state) => state.setSelectedServer);
    const [isRefreshing, setIsRefreshing] = useState(false);

    // 面板 ref，用于检测点击外部
    const panelRef = useRef<HTMLDivElement>(null);

    // 点击外部关闭面板
    useEffect(() => {
        if (!open || !onOpenChange) return;

        const handleClickOutside = (event: MouseEvent) => {
            if (panelRef.current && !panelRef.current.contains(event.target as Node)) {
                onOpenChange(false);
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
    }, [open, onOpenChange]);

    // 删除确认对话框状态
    const [deleteConfirm, setDeleteConfirm] = useState<{
        open: boolean;
        serverId: string | null;
        serverName: string;
    }>({
        open: false,
        serverId: null,
        serverName: "",
    });

    const handleToggle = useCallback(
        (id: string) => {
            // 获取服务器当前状态
            const server = servers.find((s) => s.config.id === id);
            if (!server) return;

            // 计算新的启用状态（与当前状态相反）
            const newEnabled = !server.config.enabled;

            // 更新本地 store
            toggleServer(id);

            // 发送消息到后端，持久化更改到配置文件
            const vscodeApi = getVSCode();
            if (vscodeApi) {
                const isBuiltIn = server.config.isBuiltIn || isBuiltInMCPName(id);
                const { setServerStatus } = useOpenCodeMCPStore.getState();

                // 如果是启用操作，先设置状态为 "connecting"
                if (newEnabled) {
                    setServerStatus(id, "connecting");
                    console.log("[McpStatusPanel] 设置 MCP 服务器", id, "状态为 connecting");
                }

                // 对于内置 MCP，只发送 type 和 enabled，由后端处理配置合并
                // 对于其他 MCP，发送完整配置（使用后端期望的格式）
                const fullConfig: {
                    type: "local" | "remote";
                    enabled: boolean;
                    command?: string[];
                    environment?: Record<string, string>;
                    url?: string;
                    headers?: Record<string, string>;
                } = {
                    type: server.config.type,
                    enabled: newEnabled,
                };

                if (!isBuiltIn) {
                    // 非 built-in MCP，添加完整配置
                    // 注意：后端期望 command 是数组格式
                    if (server.config.type === "local") {
                        // 将 command 和 args 合并为数组
                        const commandArray: string[] = [];
                        if (server.config.command) {
                            commandArray.push(server.config.command);
                        }
                        if (server.config.args && server.config.args.length > 0) {
                            commandArray.push(...server.config.args);
                        }
                        if (commandArray.length > 0) {
                            fullConfig.command = commandArray;
                        }
                        if (server.config.env) {
                            fullConfig.environment = server.config.env;
                        }
                    } else if (server.config.type === "remote") {
                        if (server.config.url) {
                            fullConfig.url = server.config.url;
                        }
                        if (server.config.headers) {
                            fullConfig.headers = server.config.headers;
                        }
                    }
                }

                // 使用服务器的 source 属性，如果没有则默认为 "global"
                // 注意：source 是在 importFromConfig 时根据配置来源设置的
                const target = server.config.source || "global";

                vscodeApi.postMessage({
                    type: "opencode.updateMcpServer",
                    name: id,
                    config: fullConfig,
                    target,
                });

                console.log("[McpStatusPanel] 切换 MCP 服务器:", id, "enabled:", newEnabled, "target:", target);
            }
        },
        [toggleServer, servers]
    );

    const handleConfigure = useCallback(
        (id: string) => {
            setSelectedServer(id);
            onOpenConfig(id);
        },
        [setSelectedServer, onOpenConfig]
    );

    // 点击删除按钮 - 显示确认对话框
    const handleDeleteClick = useCallback(
        (serverId: string) => {
            const server = servers.find((s) => s.config.id === serverId);
            if (!server) return;

            // 内置 MCP 不允许删除
            const isBuiltIn = server.config.isBuiltIn || isBuiltInMCPName(serverId);
            if (isBuiltIn) {
                console.warn("[McpStatusPanel] 内置 MCP 服务器不允许删除:", serverId);
                return;
            }

            setDeleteConfirm({
                open: true,
                serverId,
                serverName: server.config.name,
            });
        },
        [servers]
    );

    // 确认删除
    const handleConfirmDelete = useCallback(() => {
        if (!deleteConfirm.serverId) return;

        const server = servers.find((s) => s.config.id === deleteConfirm.serverId);
        if (!server) {
            setDeleteConfirm({ open: false, serverId: null, serverName: "" });
            return;
        }

        console.log("[McpStatusPanel] 删除 MCP 服务器:", deleteConfirm.serverId);

        // 从本地 store 删除
        deleteServer(deleteConfirm.serverId);

        // 发送消息到后端，从配置文件和 OpenCode API 中删除
        const vscodeApi = getVSCode();
        if (vscodeApi) {
            vscodeApi.postMessage({
                type: "opencode.deleteMcpServer",
                name: deleteConfirm.serverId,
                target: server.config.source || "global",
            });
        }

        // 关闭确认对话框
        setDeleteConfirm({ open: false, serverId: null, serverName: "" });
    }, [deleteConfirm.serverId, servers, deleteServer]);

    // 取消删除
    const handleCancelDelete = useCallback(() => {
        setDeleteConfirm({ open: false, serverId: null, serverName: "" });
    }, []);

    const handleAddNew = useCallback(() => {
        setSelectedServer(null);
        onOpenConfig();
    }, [setSelectedServer, onOpenConfig]);

    // 刷新 MCP 配置
    const handleRefresh = useCallback(() => {
        setIsRefreshing(true);
        console.log("[McpStatusPanel] 刷新 MCP 配置...");

        // 发送消息到后端重新加载配置
        const vscodeApi = getVSCode();
        if (vscodeApi) {
            vscodeApi.postMessage({
                type: "opencode.loadMcpConfig",
            });
        }

        // 设置一个短超时来重置刷新状态
        setTimeout(() => {
            setIsRefreshing(false);
        }, 1000);
    }, []);

    if (!open) return null;

    const connectedCount = servers.filter((s) => s.status === "connected").length;
    const enabledCount = servers.filter((s) => s.config.enabled).length;

    return (
        <div
            ref={panelRef}
            role="dialog"
            aria-modal="false"
            className="fixed inset-0 z-[100] flex items-center justify-center pointer-events-none"
        >
            <div
                className={cn(
                    "pointer-events-auto",
                    "w-full max-w-lg max-h-[80vh]",
                    "rounded-xl border border-white/10 bg-[#1a1a1a] shadow-2xl backdrop-blur-xl",
                    "flex flex-col overflow-hidden"
                )}
            >
            {/* 头部 */}
            <div className="flex items-center justify-between px-3 py-2 border-b border-white/5">
                <div className="flex items-center gap-2">
                    <Wrench className="size-3.5 text-purple-400" />
                    <span className="text-sm font-medium text-white/90">MCP 服务器</span>
                    <span className="text-xs text-white/40">
                        {connectedCount}/{enabledCount} 已连接
                    </span>
                </div>
                <div className="flex items-center gap-1">
                    {/* 刷新按钮 */}
                    <button
                        type="button"
                        onClick={handleRefresh}
                        disabled={isRefreshing}
                        className={cn(
                            "flex items-center gap-1 px-2 py-1 text-xs rounded-md transition-colors",
                            isRefreshing
                                ? "text-white/30 cursor-not-allowed"
                                : "text-blue-400 hover:bg-blue-400/10"
                        )}
                        title="从配置文件重新加载"
                    >
                        <RefreshCw className={cn("size-3", isRefreshing && "animate-spin")} />
                        刷新
                    </button>
                    {/* 添加按钮 */}
                    <button
                        type="button"
                        onClick={handleAddNew}
                        className="flex items-center gap-1 px-2 py-1 text-xs text-orange-400 hover:bg-orange-400/10 rounded-md transition-colors"
                    >
                        <Plus className="size-3" />
                        添加
                    </button>
                </div>
            </div>

            {/* 服务器列表 */}
            <div className="max-h-72 overflow-y-auto">
                {servers.length === 0 ? (
                    <div className="py-8 text-center text-sm text-white/40">
                        暂无配置的 MCP 服务器
                        <button
                            type="button"
                            onClick={handleAddNew}
                            className="block mx-auto mt-2 text-orange-400 hover:underline"
                        >
                            添加服务器
                        </button>
                    </div>
                ) : (
                    servers.map((server) => (
                        <ServerItem
                            key={server.config.id}
                            server={server}
                            onToggle={() => handleToggle(server.config.id)}
                            onConfigure={() => handleConfigure(server.config.id)}
                            onDelete={() => handleDeleteClick(server.config.id)}
                        />
                    ))
                )}
            </div>

            {/* 底部提示 */}
            <div className="px-3 py-2 border-t border-white/5 text-xs text-white/40">
                MCP 服务器提供额外的工具和能力
            </div>

            {/* 删除确认对话框 */}
            <Dialog open={deleteConfirm.open} onOpenChange={(open) => !open && handleCancelDelete()}>
                <DialogContent className="sm:max-w-md" showCloseButton={false}>
                    <DialogHeader>
                        <DialogTitle className="text-red-400">确认删除</DialogTitle>
                        <DialogDescription>
                            确定要删除 MCP 服务器 <strong>"{deleteConfirm.serverName}"</strong> 吗？
                            <br />
                            <span className="text-white/50 text-xs mt-2 block">
                                此操作将从配置文件中删除该服务器，且无法撤销。
                            </span>
                        </DialogDescription>
                    </DialogHeader>
                    <DialogFooter>
                        <DialogClose render={<Button variant="outline" size="sm" />}>
                            取消
                        </DialogClose>
                        <Button
                            size="sm"
                            variant="destructive"
                            onClick={handleConfirmDelete}
                            className="bg-red-500 hover:bg-red-600 text-white"
                        >
                            <Trash2 className="size-3.5 mr-1" />
                            删除
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
            </div>
        </div>
    );
});

export default McpStatusPanel;
