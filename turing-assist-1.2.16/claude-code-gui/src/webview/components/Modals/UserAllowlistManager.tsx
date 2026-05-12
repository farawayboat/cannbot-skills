/**
 * User Allowlist Manager Dialog
 *
 * R4.5 M4：用户永久白名单管理页面。
 * 在 Settings → CANNBOT → User Allowlist Pins 中打开。
 * 支持 CRUD + 查看审计日志。
 *
 * @module components/Modals/UserAllowlistManager
 */

import React, { useCallback, useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Plus, Trash2, Shield, FileText, Loader2, AlertTriangle, X } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import type { AuditLogEntry } from "../../../extension/services/auditLog";

// ============================================================================
// Types
// ============================================================================

export interface UserAllowlistData {
    skills: string[];
    agents: string[];
}

export interface UserAllowlistManagerProps {
    /** 是否打开 */
    isOpen: boolean;
    /** 关闭回调 */
    onClose: () => void;
    /** VS Code postMessage */
    vscode: any;
}

// ============================================================================
// Component
// ============================================================================

export const UserAllowlistManager: React.FC<UserAllowlistManagerProps> = ({
    isOpen,
    onClose,
    vscode,
}) => {
    const [allow, setAllow] = useState<UserAllowlistData>({ skills: [], agents: [] });
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [newPattern, setNewPattern] = useState("");
    const [newScope, setNewScope] = useState<"skill" | "agent">("skill");
    const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
    const [showAuditLogs, setShowAuditLogs] = useState(false);
    const [pinCount, setPinCount] = useState(0);
    const [isUpdating, setIsUpdating] = useState(false);

    // 加载白名单数据
    const loadAllowlist = useCallback(() => {
        if (!vscode) return;
        setLoading(true);
        setError(null);
        vscode.postMessage({ type: "listUserAllowlist" });
        vscode.postMessage({ type: "getPinCount" });
    }, [vscode]);

    useEffect(() => {
        if (!isOpen) return;
        loadAllowlist();
    }, [isOpen, loadAllowlist]);

    useEffect(() => {
        if (!isOpen || !vscode) return;

        const handleMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object") return;

            if (msg.type === "userAllowlistLoaded") {
                if (msg.error) {
                    setError(msg.error);
                } else if (msg.allow) {
                    setAllow({
                        skills: Array.isArray(msg.allow.skills) ? msg.allow.skills : [],
                        agents: Array.isArray(msg.allow.agents) ? msg.allow.agents : [],
                    });
                }
                setLoading(false);
            }

            if (msg.type === "userAllowlistUpdated") {
                setIsUpdating(false);
                if (msg.error) {
                    setError(msg.error);
                } else {
                    // 刷新列表
                    vscode.postMessage({ type: "listUserAllowlist" });
                    vscode.postMessage({ type: "getPinCount" });
                }
            }

            if (msg.type === "pinCountLoaded") {
                setPinCount(typeof msg.count === "number" ? msg.count : 0);
            }

            if (msg.type === "auditLogsLoaded") {
                if (Array.isArray(msg.logs)) {
                    setAuditLogs(msg.logs);
                }
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, [isOpen, vscode]);

    const handleAdd = useCallback(() => {
        const pattern = newPattern.trim();
        if (!pattern || !vscode) return;
        setIsUpdating(true);
        setError(null);
        vscode.postMessage({
            type: "addUserAllowlistEntry",
            scope: newScope,
            pattern,
        });
        setNewPattern("");
    }, [newPattern, newScope, vscode]);

    const handleRemove = useCallback(
        (scope: "skill" | "agent", pattern: string) => {
            if (!vscode) return;
            setIsUpdating(true);
            setError(null);
            vscode.postMessage({
                type: "removeUserAllowlistEntry",
                scope,
                pattern,
            });
        },
        [vscode],
    );

    const handleLoadAuditLogs = useCallback(() => {
        if (!vscode) return;
        vscode.postMessage({ type: "getAuditLogs", limit: 50 });
        setShowAuditLogs((v) => !v);
    }, [vscode]);

    const formatAuditTime = (iso: string) => {
        try {
            const d = new Date(iso);
            return d.toLocaleString("zh-CN", {
                month: "2-digit",
                day: "2-digit",
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch {
            return iso;
        }
    };

    const actionLabels: Record<string, string> = {
        allowlist_add: "添加",
        allowlist_remove: "移除",
        allowlist_pin: "Pin",
        allowlist_unpin: "Unpin",
        allowlist_migrate: "迁移",
        allowlist_clear: "清空",
    };

    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
            {/* Backdrop */}
            <div
                className="absolute inset-0 bg-black/50 backdrop-blur-sm"
                onClick={onClose}
                aria-hidden="true"
            />

            {/* Dialog */}
            <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.95 }}
                transition={{ duration: 0.15 }}
                className="relative z-10 flex w-full max-w-2xl max-h-[80vh] flex-col rounded-lg border border-white/10 bg-[var(--vscode-editor-background)] shadow-xl"
                role="dialog"
                aria-label="用户白名单管理"
            >
                {/* Header */}
                <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
                    <div className="flex items-center gap-2">
                        <Shield className="size-4 text-emerald-400" />
                        <h2 className="text-sm font-semibold text-foreground">
                            用户永久白名单
                        </h2>
                        <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] font-medium text-emerald-400">
                            {pinCount} 条
                        </span>
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        className="rounded p-1 text-muted-foreground hover:bg-white/10 hover:text-foreground"
                        aria-label="关闭"
                    >
                        <X className="size-4" />
                    </button>
                </div>

                {/* Content */}
                <div className="flex-1 overflow-y-auto px-4 py-3">
                    {loading ? (
                        <div className="flex items-center justify-center py-8 text-muted-foreground">
                            <Loader2 className="mr-2 size-4 animate-spin" />
                            <span className="text-xs">加载中...</span>
                        </div>
                    ) : (
                        <>
                            {/* Error */}
                            {error && (
                                <div className="mb-3 flex items-center gap-2 rounded border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                                    <AlertTriangle className="size-3 shrink-0" />
                                    <span>{error}</span>
                                </div>
                            )}

                            {/* Add new entry */}
                            <div className="mb-4 flex items-center gap-2">
                                <select
                                    value={newScope}
                                    onChange={(e) =>
                                        setNewScope(e.target.value as "skill" | "agent")
                                    }
                                    className="rounded border border-white/10 bg-[var(--vscode-input-background)] px-2 py-1.5 text-xs text-foreground"
                                    aria-label="作用域"
                                >
                                    <option value="skill">Skill</option>
                                    <option value="agent">Agent</option>
                                </select>
                                <input
                                    type="text"
                                    value={newPattern}
                                    onChange={(e) => setNewPattern(e.target.value)}
                                    onKeyDown={(e) => {
                                        if (e.key === "Enter") handleAdd();
                                    }}
                                    placeholder="pattern（如 my-* 或 exact-name）"
                                    className="min-w-0 flex-1 rounded border border-white/10 bg-[var(--vscode-input-background)] px-2 py-1.5 text-xs text-foreground placeholder:text-muted-foreground/50"
                                    aria-label="白名单 pattern"
                                />
                                <button
                                    type="button"
                                    onClick={handleAdd}
                                    disabled={isUpdating || !newPattern.trim()}
                                    className="flex shrink-0 items-center gap-1 rounded bg-emerald-500/20 px-2 py-1.5 text-xs font-medium text-emerald-400 transition-colors hover:bg-emerald-500/30 disabled:opacity-50"
                                >
                                    <Plus className="size-3" />
                                    添加
                                </button>
                            </div>

                            {/* Skills list */}
                            <div className="mb-4">
                                <h3 className="mb-2 text-xs font-semibold text-muted-foreground">
                                    Skill 白名单（{allow.skills.length}）
                                </h3>
                                {allow.skills.length === 0 ? (
                                    <p className="py-2 text-xs text-muted-foreground/60">
                                        暂无 skill 白名单规则
                                    </p>
                                ) : (
                                    <ul className="space-y-1">
                                        {allow.skills.map((pattern) => (
                                            <li
                                                key={`skill:${pattern}`}
                                                className="flex items-center justify-between rounded border border-white/5 bg-white/[0.02] px-3 py-1.5"
                                            >
                                                <code className="text-xs text-foreground">
                                                    {pattern}
                                                </code>
                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        handleRemove("skill", pattern)
                                                    }
                                                    disabled={isUpdating}
                                                    className="rounded p-0.5 text-muted-foreground hover:bg-destructive/20 hover:text-destructive disabled:opacity-50"
                                                    aria-label={`移除 ${pattern}`}
                                                >
                                                    <Trash2 className="size-3" />
                                                </button>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </div>

                            {/* Agents list */}
                            <div className="mb-4">
                                <h3 className="mb-2 text-xs font-semibold text-muted-foreground">
                                    Agent 白名单（{allow.agents.length}）
                                </h3>
                                {allow.agents.length === 0 ? (
                                    <p className="py-2 text-xs text-muted-foreground/60">
                                        暂无 agent 白名单规则
                                    </p>
                                ) : (
                                    <ul className="space-y-1">
                                        {allow.agents.map((pattern) => (
                                            <li
                                                key={`agent:${pattern}`}
                                                className="flex items-center justify-between rounded border border-white/5 bg-white/[0.02] px-3 py-1.5"
                                            >
                                                <code className="text-xs text-foreground">
                                                    {pattern}
                                                </code>
                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        handleRemove("agent", pattern)
                                                    }
                                                    disabled={isUpdating}
                                                    className="rounded p-0.5 text-muted-foreground hover:bg-destructive/20 hover:text-destructive disabled:opacity-50"
                                                    aria-label={`移除 ${pattern}`}
                                                >
                                                    <Trash2 className="size-3" />
                                                </button>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </div>

                            {/* Audit log section */}
                            <div>
                                <button
                                    type="button"
                                    onClick={handleLoadAuditLogs}
                                    className="mb-2 flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                                >
                                    <FileText className="size-3" />
                                    {showAuditLogs ? "隐藏" : "查看"}审计日志
                                </button>

                                <AnimatePresence>
                                    {showAuditLogs && (
                                        <motion.div
                                            initial={{ height: 0, opacity: 0 }}
                                            animate={{ height: "auto", opacity: 1 }}
                                            exit={{ height: 0, opacity: 0 }}
                                            className="overflow-hidden"
                                        >
                                            {auditLogs.length === 0 ? (
                                                <p className="py-2 text-xs text-muted-foreground/60">
                                                    暂无审计日志
                                                </p>
                                            ) : (
                                                <ul className="space-y-1">
                                                    {auditLogs.map((log, i) => (
                                                        <li
                                                            key={i}
                                                            className="rounded border border-white/5 bg-white/[0.02] px-3 py-1.5 text-[11px]"
                                                        >
                                                            <div className="flex items-center gap-2">
                                                                <span className="text-muted-foreground/60">
                                                                    {formatAuditTime(
                                                                        log.timestamp,
                                                                    )}
                                                                </span>
                                                                <span
                                                                    className={cn(
                                                                        "rounded px-1.5 py-0.5 font-medium",
                                                                        log.action ===
                                                                            "allowlist_add"
                                                                            ? "bg-emerald-500/20 text-emerald-400"
                                                                            : log.action ===
                                                                                  "allowlist_remove"
                                                                              ? "bg-destructive/20 text-destructive"
                                                                              : "bg-amber-500/20 text-amber-400",
                                                                    )}
                                                                >
                                                                    {actionLabels[
                                                                        log.action
                                                                    ] ?? log.action}
                                                                </span>
                                                                {log.pattern && (
                                                                    <code className="text-foreground/80">
                                                                        {log.pattern}
                                                                    </code>
                                                                )}
                                                                {log.scope && (
                                                                    <span className="text-muted-foreground/60">
                                                                        ({log.scope})
                                                                    </span>
                                                                )}
                                                            </div>
                                                        </li>
                                                    ))}
                                                </ul>
                                            )}
                                        </motion.div>
                                    )}
                                </AnimatePresence>
                            </div>
                        </>
                    )}
                </div>
            </motion.div>
        </div>
    );
};

export default UserAllowlistManager;
