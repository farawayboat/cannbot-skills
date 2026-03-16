/**
 * OpenCode Chat Permission
 *
 * 权限请求组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-permission.tsx 适配
 *
 * @module components/OpenCode/ChatPermission
 */

import React from "react";
import { Shield, ShieldAlert, Check, X } from "lucide-react";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface PermissionRequest {
    id: string;
    toolName: string;
    description?: string;
    input?: Record<string, unknown>;
    suggestions?: string[];
}

export interface ChatPermissionProps {
    /** 权限请求数据 */
    permission: PermissionRequest;
    /** 是否正在处理 */
    processing?: boolean;
    /** 响应权限回调 */
    onResponse: (permissionId: string, approved: boolean) => void;
}

// ============================================================================
// Sub-Components
// ============================================================================

interface PermissionHeaderProps {
    toolName: string;
}

const PermissionHeader: React.FC<PermissionHeaderProps> = ({ toolName }) => {
    return (
        <div className="flex items-center gap-2 mb-3">
            <div className="p-2 rounded-lg bg-yellow-500/10">
                <ShieldAlert className="w-5 h-5 text-yellow-500" />
            </div>
            <div>
                <div className="text-sm font-medium">权限请求</div>
                <div className="text-xs text-muted-foreground">{toolName}</div>
            </div>
        </div>
    );
};

interface PermissionDescriptionProps {
    description?: string;
}

const PermissionDescription: React.FC<PermissionDescriptionProps> = ({ description }) => {
    if (!description) return null;

    return (
        <div className="mb-3 p-3 rounded-lg bg-muted/50 text-sm">
            <div className="text-xs text-muted-foreground mb-1">说明</div>
            <div>{description}</div>
        </div>
    );
};

interface PermissionInputProps {
    input?: Record<string, unknown>;
}

const PermissionInput: React.FC<PermissionInputProps> = ({ input }) => {
    if (!input || Object.keys(input).length === 0) return null;

    return (
        <div className="mb-3">
            <div className="text-xs text-muted-foreground mb-1.5">参数</div>
            <pre className="text-xs bg-muted/50 rounded-lg p-3 overflow-x-auto">
                <code>{JSON.stringify(input, null, 2)}</code>
            </pre>
        </div>
    );
};

interface PermissionSuggestionsProps {
    suggestions?: string[];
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
                        <span>{suggestion}</span>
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
            onResponse(permission.id, true);
        }
    };

    const handleDeny = () => {
        if (!processing) {
            onResponse(permission.id, false);
        }
    };

    return (
        <div className="rounded-xl border border-yellow-500/30 bg-yellow-500/5 p-4">
            <PermissionHeader toolName={permission.toolName} />
            <PermissionDescription description={permission.description} />
            <PermissionInput input={permission.input} />
            <PermissionSuggestions suggestions={permission.suggestions} />

            <div className="flex items-center gap-2 mt-4">
                <button
                    onClick={handleApprove}
                    disabled={processing}
                    className={cn(
                        "flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-lg",
                        "text-sm font-medium",
                        "bg-primary text-primary-foreground",
                        "hover:bg-primary/90",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                        "transition-colors",
                    )}
                >
                    <Check className="w-4 h-4" />
                    <span>允许</span>
                </button>
                <button
                    onClick={handleDeny}
                    disabled={processing}
                    className={cn(
                        "flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-lg",
                        "text-sm font-medium",
                        "bg-muted text-muted-foreground",
                        "hover:bg-muted/80",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                        "transition-colors",
                    )}
                >
                    <X className="w-4 h-4" />
                    <span>拒绝</span>
                </button>
            </div>
        </div>
    );
};

export default ChatPermission;
