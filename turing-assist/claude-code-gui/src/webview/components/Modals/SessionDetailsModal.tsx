/**
 * SessionDetailsModal - 会话详情弹窗
 *
 * 显示会话的详细信息和文件差异
 *
 * @module components/Modals/SessionDetailsModal
 */

import React, { useState, useEffect, useCallback } from "react";
import { X, FileText, GitBranch, RefreshCw } from "lucide-react";

export interface SessionDetailsModalProps {
    isOpen: boolean;
    onClose: () => void;
    sessionId: string;
    sessionTitle: string;
    onRefresh?: () => void;
}

export const SessionDetailsModal: React.FC<SessionDetailsModalProps> = ({
    isOpen,
    onClose,
    sessionId,
    sessionTitle,
    onRefresh,
}) => {
    const [activeTab, setActiveTab] = useState<"info" | "diff">("info");
    const [diffs, setDiffs] = useState<any[]>([]);
    const [isLoadingDiffs, setIsLoadingDiffs] = useState(false);
    const [diffError, setDiffError] = useState<string | null>(null);

    // 加载文件差异
    const loadDiffs = useCallback(() => {
        if (typeof window !== "undefined" && (window as any).vscode) {
            setIsLoadingDiffs(true);
            setDiffError(null);
            (window as any).vscode.postMessage({
                type: "opencode.getSessionDiff",
                sessionId,
            });
        }
    }, [sessionId]);

    // 监听文件差异响应
    useEffect(() => {
        if (!isOpen) return;

        const handleMessage = (event: MessageEvent) => {
            const message = event.data;
            if (message && message.type === "opencode.sessionDiff" && message.sessionId === sessionId) {
                setIsLoadingDiffs(false);
                if (message.error) {
                    setDiffError(message.error);
                } else {
                    setDiffs(message.diffs || []);
                }
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, [isOpen, sessionId]);

    // 当切换到 diff 标签时自动加载
    useEffect(() => {
        if (isOpen && activeTab === "diff" && diffs.length === 0 && !isLoadingDiffs) {
            loadDiffs();
        }
    }, [isOpen, activeTab, diffs.length, isLoadingDiffs, loadDiffs]);

    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
            {/* Backdrop */}
            <div
                className="absolute inset-0 bg-black/60 backdrop-blur-sm"
                onClick={onClose}
            />

            {/* Modal */}
            <div className="relative bg-[#1e1e2e] border border-white/10 rounded-lg shadow-2xl w-full max-w-2xl max-h-[80vh] overflow-hidden flex flex-col">
                {/* Header */}
                <div className="flex items-center justify-between px-4 py-3 border-b border-white/10">
                    <h2 className="text-lg font-semibold text-white truncate flex-1">
                        会话详情
                    </h2>
                    <div className="flex items-center gap-2">
                        {onRefresh && (
                            <button
                                onClick={onRefresh}
                                className="p-1.5 text-white/50 hover:text-white hover:bg-white/10 rounded transition-colors"
                                title="刷新"
                            >
                                <RefreshCw size={16} />
                            </button>
                        )}
                        <button
                            onClick={onClose}
                            className="p-1.5 text-white/50 hover:text-white hover:bg-white/10 rounded transition-colors"
                        >
                            <X size={18} />
                        </button>
                    </div>
                </div>

                {/* Tabs */}
                <div className="flex border-b border-white/10">
                    <button
                        onClick={() => setActiveTab("info")}
                        className={`flex-1 px-4 py-2 text-sm font-medium transition-colors ${
                            activeTab === "info"
                                ? "text-white border-b-2 border-blue-500"
                                : "text-white/50 hover:text-white/70"
                        }`}
                    >
                        <FileText size={14} className="inline mr-2" />
                        基本信息
                    </button>
                    <button
                        onClick={() => setActiveTab("diff")}
                        className={`flex-1 px-4 py-2 text-sm font-medium transition-colors ${
                            activeTab === "diff"
                                ? "text-white border-b-2 border-blue-500"
                                : "text-white/50 hover:text-white/70"
                        }`}
                    >
                        <GitBranch size={14} className="inline mr-2" />
                        文件差异
                    </button>
                </div>

                {/* Content */}
                <div className="flex-1 overflow-y-auto p-4">
                    {activeTab === "info" ? (
                        <div className="space-y-4">
                            {/* Session ID */}
                            <div>
                                <label className="block text-xs text-white/50 mb-1">会话 ID</label>
                                <div className="bg-black/30 rounded px-3 py-2 font-mono text-sm text-white/80 break-all">
                                    {sessionId}
                                </div>
                            </div>

                            {/* Title */}
                            <div>
                                <label className="block text-xs text-white/50 mb-1">标题</label>
                                <div className="bg-black/30 rounded px-3 py-2 text-sm text-white/80">
                                    {sessionTitle}
                                </div>
                            </div>

                            {/* Info message */}
                            <div className="text-center text-white/30 text-sm py-8">
                                <FileText size={32} className="mx-auto mb-2 opacity-50" />
                                <p>更多详情功能开发中...</p>
                            </div>
                        </div>
                    ) : (
                        <div>
                            {isLoadingDiffs ? (
                                <div className="flex items-center justify-center h-32 text-white/40">
                                    <RefreshCw size={20} className="animate-spin mr-2" />
                                    <span>加载中...</span>
                                </div>
                            ) : diffError ? (
                                <div className="text-center text-red-400 text-sm py-8">
                                    <p>加载文件差异失败</p>
                                    <p className="text-xs text-white/30 mt-2">{diffError}</p>
                                </div>
                            ) : diffs.length === 0 ? (
                                <div className="text-center text-white/30 text-sm py-8">
                                    <GitBranch size={32} className="mx-auto mb-2 opacity-50" />
                                    <p>暂无文件差异</p>
                                </div>
                            ) : (
                                <div className="space-y-2">
                                    {diffs.map((diff, index) => (
                                        <div
                                            key={index}
                                            className="bg-black/30 rounded p-3 text-sm"
                                        >
                                            <div className="flex items-center gap-2 text-white/70 mb-1">
                                                <FileText size={14} />
                                                <span className="font-mono truncate flex-1">
                                                    {diff.path || diff.file || `差异 ${index + 1}`}
                                                </span>
                                            </div>
                                            {diff.summary && (
                                                <div className="text-xs text-white/50 pl-6">
                                                    {diff.summary}
                                                </div>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    )}
                </div>

                {/* Footer */}
                <div className="px-4 py-3 border-t border-white/10 bg-black/20">
                    <div className="flex justify-end">
                        <button
                            onClick={onClose}
                            className="px-4 py-1.5 text-sm bg-white/10 hover:bg-white/20 text-white rounded transition-colors"
                        >
                            关闭
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default SessionDetailsModal;
