/**
 * MCP Status Panel
 *
 * 显示已配置的 MCP 服务器列表及其状态
 * 支持启用/禁用服务器，点击打开配置对话框
 *
 * @module components/OpenCode/McpStatusPanel
 */

import React, { memo, useCallback } from "react";
import {
    Server,
    CheckCircle2,
    XCircle,
    AlertCircle,
    Loader2,
    Power,
    Settings,
    Plus,
    Wrench,
} from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import {
    useMCPStore,
    type MCPServerState,
    type MCPServerStatus,
} from "../../stores/mcpStore";

// ============================================================================
// Types
// ============================================================================

interface McpStatusPanelProps {
    /** 是否打开 */
    open: boolean;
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
function getStatusInfo(status: MCPServerStatus): {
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
function getServerIcon(server: MCPServerState): React.ReactNode {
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
    // 默认图标
    return <Server className="size-4" />;
}

// ============================================================================
// ServerItem Component
// ============================================================================

interface ServerItemProps {
    server: MCPServerState;
    onToggle: () => void;
    onConfigure: () => void;
}

const ServerItem = memo(function ServerItem({
    server,
    onToggle,
    onConfigure,
}: ServerItemProps) {
    const statusInfo = getStatusInfo(server.status);
    const toolCount = server.tools.length;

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
                    title="配置服务器"
                >
                    <Settings className="size-3.5" />
                </button>
            </div>
        </div>
    );
});

// ============================================================================
// McpStatusPanel Component
// ============================================================================

export const McpStatusPanel = memo(function McpStatusPanel({
    open,
    onOpenConfig,
    onClose,
}: McpStatusPanelProps) {
    const servers = useMCPStore((state) => state.servers);
    const toggleServer = useMCPStore((state) => state.toggleServer);
    const setSelectedServer = useMCPStore((state) => state.setSelectedServer);

    const handleToggle = useCallback(
        (id: string) => {
            toggleServer(id);
        },
        [toggleServer]
    );

    const handleConfigure = useCallback(
        (id: string) => {
            setSelectedServer(id);
            onOpenConfig(id);
        },
        [setSelectedServer, onOpenConfig]
    );

    const handleAddNew = useCallback(() => {
        setSelectedServer(null);
        onOpenConfig();
    }, [setSelectedServer, onOpenConfig]);

    if (!open) return null;

    const connectedCount = servers.filter((s) => s.status === "connected").length;
    const enabledCount = servers.filter((s) => s.config.enabled).length;

    return (
        <div
            role="dialog"
            className="absolute inset-x-0 bottom-full z-50 mb-2 origin-bottom-left overflow-hidden rounded-xl border border-white/10 bg-[#1a1a1a] shadow-2xl backdrop-blur-xl"
            onMouseDown={(e) => e.preventDefault()}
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
                <button
                    type="button"
                    onClick={handleAddNew}
                    className="flex items-center gap-1 px-2 py-1 text-xs text-orange-400 hover:bg-orange-400/10 rounded-md transition-colors"
                >
                    <Plus className="size-3" />
                    添加
                </button>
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
                        />
                    ))
                )}
            </div>

            {/* 底部提示 */}
            <div className="px-3 py-2 border-t border-white/5 text-xs text-white/40">
                MCP 服务器提供额外的工具和能力
            </div>
        </div>
    );
});

export default McpStatusPanel;
