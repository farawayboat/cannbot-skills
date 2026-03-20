/**
 * OpenCode Chat Permission
 *
 * 权限请求组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-permission.tsx 适配
 *
 * @module components/OpenCode/ChatPermission
 */

import React, { memo, useCallback, useState } from "react";
import { Check, X, Loader2 } from "lucide-react";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

/** 权限决策类型 */
export type PermissionDecision = "once" | "always" | "reject";

export interface PermissionRequest {
    id: string;
    sessionId: string;
    requestID: string;
    /** 权限类型名称（如 "bash", "edit", "read"） */
    permissionName?: string;
    /** 工具调用引用（用于响应时定位） */
    toolCallRef?: { messageID: string; callID: string };
    /** 工具名称（从 metadata 提取，是字符串） */
    tool?: string;
    path?: string;
    command?: string;
    message?: string;
    suggestions?: Array<{ type: string; description: string }>;
}

export interface ChatPermissionProps {
    /** 权限请求数据 */
    permission: PermissionRequest;
    /** 是否正在处理 */
    processing?: boolean;
    /** 响应权限回调 */
    onResponse: (permissionId: string, decision: PermissionDecision) => void;
}

export interface ChatPermissionFlowProps {
    /** 所有待处理的权限请求 */
    permissions: PermissionRequest[];
    /** 响应权限回调 */
    onRespond: (permissionId: string, decision: PermissionDecision) => Promise<void>;
    /** 是否禁用 */
    disabled?: boolean;
}

// ============================================================================
// Sub-Components
// ============================================================================

interface PermissionHeaderProps {
    /** 权限类型名称（如 "bash", "edit", "read"） */
    permissionName?: string;
    /** 工具名称（字符串，从 metadata 提取） */
    tool?: string;
}

/**
 * 获取权限类型的显示名称
 * 优先使用 tool（实际工具名称），其次使用 permissionName（权限类型）
 */
function getPermissionDisplayName(permissionName?: string, tool?: string): string {
    if (tool) return tool;
    if (permissionName) return permissionName;
    return "未知操作";
}

const PermissionHeader: React.FC<PermissionHeaderProps> = ({ permissionName, tool }) => {
    const displayName = getPermissionDisplayName(permissionName, tool);
    return (
        <div className="text-sm mb-3">
            <span>权限请求 </span>
            <span className="font-medium">{displayName}</span>
        </div>
    );
};

interface PermissionDescriptionProps {
    message?: string;
}

const PermissionDescription: React.FC<PermissionDescriptionProps> = ({ message }) => {
    if (!message) return null;

    return (
        <div className="mb-3 p-3 rounded-lg bg-muted/50 text-sm">
            <div className="text-xs text-muted-foreground mb-1">说明</div>
            <div>{message}</div>
        </div>
    );
};

interface PermissionDetailProps {
    path?: string;
    command?: string;
}

const PermissionDetail: React.FC<PermissionDetailProps> = ({ path, command }) => {
    if (!path && !command) return null;

    return (
        <div className="mb-3">
            {path && (
                <div className="mb-2">
                    <div className="text-xs text-muted-foreground mb-1">路径</div>
                    <pre className="text-xs bg-muted/50 rounded-lg p-2 overflow-x-auto">
                        <code>{path}</code>
                    </pre>
                </div>
            )}
            {command && (
                <div>
                    <div className="text-xs text-muted-foreground mb-1">命令</div>
                    <pre className="text-xs bg-muted/50 rounded-lg p-2 overflow-x-auto">
                        <code>{command}</code>
                    </pre>
                </div>
            )}
        </div>
    );
};

interface PermissionSuggestionsProps {
    suggestions?: Array<{ type: string; description: string }>;
}

const PermissionSuggestions: React.FC<PermissionSuggestionsProps> = ({ suggestions }) => {
    if (!suggestions || suggestions.length === 0) return null;

    return (
        <div className="mb-3">
            <div className="text-xs text-muted-foreground mb-1.5">建议操作</div>
            <ul className="text-xs space-y-1">
                {suggestions.map((suggestion, index) => (
                    <li key={index} className="flex items-start gap-2">
                        <span className="text-muted-foreground">•</span>
                        <span>{suggestion.description}</span>
                    </li>
                ))}
            </ul>
        </div>
    );
};

// ============================================================================
// Main Component
// ============================================================================

export const ChatPermission: React.FC<ChatPermissionProps> = ({
    permission,
    processing = false,
    onResponse,
}) => {
    const handleApprove = () => {
        if (!processing) {
            onResponse(permission.id, "once");
        }
    };

    const handleAlwaysAllow = () => {
        if (!processing) {
            onResponse(permission.id, "always");
        }
    };

    const handleDeny = () => {
        if (!processing) {
            onResponse(permission.id, "reject");
        }
    };

    return (
        <div className="message message-assistant">
            <PermissionHeader permissionName={permission.permissionName} tool={permission.tool} />
            <PermissionDescription message={permission.message} />
            <PermissionDetail path={permission.path} command={permission.command} />
            <PermissionSuggestions suggestions={permission.suggestions} />

            <div className="flex items-center gap-2 mt-4">
                <button
                    onClick={handleApprove}
                    disabled={processing}
                    className={cn(
                        "flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-lg",
                        "text-sm font-medium",
                        "bg-primary text-primary-foreground",
                        "hover:bg-primary/90",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                        "transition-colors",
                    )}
                >
                    {processing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                    <span>允许</span>
                </button>
                <button
                    onClick={handleAlwaysAllow}
                    disabled={processing}
                    className={cn(
                        "flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-lg",
                        "text-sm font-medium",
                        "bg-green-600 text-white",
                        "hover:bg-green-700",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                        "transition-colors",
                    )}
                >
                    {processing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                    <span>始终允许</span>
                </button>
                <button
                    onClick={handleDeny}
                    disabled={processing}
                    className={cn(
                        "flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-lg",
                        "text-sm font-medium",
                        "bg-muted text-muted-foreground",
                        "hover:bg-muted/80",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                        "transition-colors",
                    )}
                >
                    {processing ? <Loader2 className="w-4 h-4 animate-spin" /> : <X className="w-4 h-4" />}
                    <span>拒绝</span>
                </button>
            </div>
        </div>
    );
};

// ============================================================================
// Permission Flow Component
// ============================================================================

export const ChatPermissionFlow: React.FC<ChatPermissionFlowProps> = memo(({
    permissions,
    onRespond,
    disabled = false,
}) => {
    const [processingId, setProcessingId] = useState<string | null>(null);

    const handleRespond = useCallback(async (permissionId: string, decision: PermissionDecision) => {
        setProcessingId(permissionId);
        try {
            await onRespond(permissionId, decision);
        } finally {
            setProcessingId(null);
        }
    }, [onRespond]);

    // 只显示第一个待处理的权限请求
    const currentPermission = permissions[0];

    if (!currentPermission) return null;

    return (
        <div className="w-full flex justify-center">
            <div className="w-full">
                <ChatPermission
                    permission={currentPermission}
                    processing={processingId === currentPermission.id}
                    onResponse={handleRespond}
                />
                {permissions.length > 1 && (
                    <div className="text-xs text-muted-foreground text-center mt-2">
                        还有 {permissions.length - 1} 个权限请求待处理
                    </div>
                )}
            </div>
        </div>
    );
});

ChatPermissionFlow.displayName = "ChatPermissionFlow";

export default ChatPermission;
