/**
 * useSessionDiff Hook
 *
 * 管理会话文件差异的获取和状态
 * 支持实时接收 diff 事件（参考 palot 项目）
 *
 * @module webview/hooks/useSessionDiff
 */

import { useCallback, useEffect, useState } from "react";
import type { FileDiff } from "../components/OpenCode/Review/ReviewPanel";

// ============================================================================
// Types
// ============================================================================

interface UseSessionDiffOptions {
    /** 会话 ID */
    sessionId: string | null;
    /** 是否启用 */
    enabled?: boolean;
}

interface UseSessionDiffResult {
    /** 差异数据 */
    diffs: FileDiff[];
    /** 是否正在加载 */
    isLoading: boolean;
    /** 错误信息 */
    error: string | null;
    /** 刷新 */
    refetch: () => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 转换差异格式
 */
function convertDiffs(diffs: any[]): FileDiff[] {
    return diffs.map((diff: any) => ({
        file: diff.file || diff.path || "",
        oldContent: diff.oldContent || diff.before || "",
        newContent: diff.newContent || diff.after || "",
        additions: diff.additions || 0,
        deletions: diff.deletions || 0,
        isNew: diff.isNew || diff.status === "added",
        isDeleted: diff.isDeleted || diff.status === "deleted",
        isRenamed: diff.isRenamed || diff.status === "renamed",
        oldFile: diff.oldFile || diff.oldPath,
    }));
}

// ============================================================================
// Hook Implementation
// ============================================================================

/**
 * 会话差异获取 Hook
 */
export function useSessionDiff(
    options: UseSessionDiffOptions
): UseSessionDiffResult {
    const { sessionId, enabled = true } = options;

    const [diffs, setDiffs] = useState<FileDiff[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    // 获取差异
    const fetchDiff = useCallback(() => {
        if (!sessionId || !enabled) return;

        setIsLoading(true);
        setError(null);

        (window as any).vscode?.postMessage({
            type: "opencode.getSessionDiff",
            sessionId,
        });
    }, [sessionId, enabled]);

    // 监听后端返回的差异（包括实时推送和主动请求的响应）
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "opencode.sessionDiff") {
                // 只处理当前会话的 diff
                if (msg.sessionId !== sessionId) return;

                setIsLoading(false);
                if (msg.error) {
                    setError(msg.error);
                } else {
                    const fileDiffs = convertDiffs(msg.diffs || []);
                    setDiffs(fileDiffs);
                    setError(null);
                    console.log("[useSessionDiff] 收到 diff 更新:", msg.sessionId, "数量:", fileDiffs.length);
                }
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [sessionId]);

    // 初始加载
    useEffect(() => {
        if (enabled && sessionId) {
            fetchDiff();
        }
    }, [enabled, sessionId, fetchDiff]);

    // 当 sessionId 变化时清空 diffs
    useEffect(() => {
        if (sessionId) {
            setDiffs([]);
        }
    }, [sessionId]);

    return {
        diffs,
        isLoading,
        error,
        refetch: fetchDiff,
    };
}

export default useSessionDiff;
