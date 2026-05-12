/**
 * Workspace Selector Component
 *
 * Phase 5：多工作区切换器
 * 在 StatusBar 中显示当前活跃工作区，点击可下拉切换到其他 workspace
 *
 * 单 workspace 场景：不渲染（隐藏）
 * 多 workspace 场景：显示 workspace 名称 + 颜色标记 + 下拉选择
 *
 * @module components/OpenCode/WorkspaceSelector
 */

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, Folder } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import {
    useActiveWorkspaceUri,
    useIsMultiWorkspace,
    useOpenCodeStore,
    useWorkspaceInfo,
    useWorkspaceList,
    type WorkspaceInfo,
} from "../../stores/opencodeStore";

// ============================================================================
// Types
// ============================================================================

interface WorkspaceSelectorProps {
    /** VS Code postMessage API */
    vscode?: any;
}

// ============================================================================
// Helpers
// ============================================================================

/** workspace colorIndex → CSS 颜色 */
function getWorkspaceColor(colorIndex: number | undefined): string {
    const colors = [
        "#1abc9c",
        "#2ecc71",
        "#3498db",
        "#9b59b6",
        "#e74c3c",
        "#e67e22",
        "#f1c40f",
        "#1f77b4",
    ];
    if (colorIndex == null) return "var(--vscode-descriptionForeground)";
    return colors[colorIndex % colors.length];
}

// ============================================================================
// Dropdown Component
// ============================================================================

interface WorkspaceDropdownProps {
    workspaces: WorkspaceInfo[];
    activeUri: string | null;
    onSelect: (uri: string) => void;
    onClose: () => void;
}

const WorkspaceDropdown = React.memo(function WorkspaceDropdown({
    workspaces,
    activeUri,
    onSelect,
    onClose,
}: WorkspaceDropdownProps) {
    const dropdownRef = useRef<HTMLDivElement>(null);

    // 点击外部关闭
    useEffect(() => {
        const handleClickOutside = (e: MouseEvent) => {
            if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
                onClose();
            }
        };
        // 延迟绑定，避免立即触发
        const timer = setTimeout(() => document.addEventListener("mousedown", handleClickOutside), 0);
        return () => {
            clearTimeout(timer);
            document.removeEventListener("mousedown", handleClickOutside);
        };
    }, [onClose]);

    // ESC 关闭
    useEffect(() => {
        const handleEsc = (e: KeyboardEvent) => {
            if (e.key === "Escape") onClose();
        };
        document.addEventListener("keydown", handleEsc);
        return () => document.removeEventListener("keydown", handleEsc);
    }, [onClose]);

    return (
        <div
            ref={dropdownRef}
            className="absolute bottom-full left-0 mb-1 z-50 min-w-[200px] rounded-md border border-white/10 bg-[var(--vscode-editor-background)] shadow-lg"
            role="listbox"
            aria-label="选择工作区"
        >
            <div className="py-1">
                {workspaces.map((ws) => {
                    const isActive = ws.uri === activeUri;
                    const color = getWorkspaceColor(ws.colorIndex);

                    return (
                        <button
                            key={ws.uri}
                            type="button"
                            onClick={() => {
                                onSelect(ws.uri);
                                onClose();
                            }}
                            className={cn(
                                "flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs transition-colors",
                                isActive
                                    ? "bg-[var(--vscode-list-activeSelectionBackground)] text-[var(--vscode-list-activeSelectionForeground)]"
                                    : "text-[var(--vscode-foreground)] hover:bg-[var(--vscode-list-hoverBackground)]",
                            )}
                            role="option"
                            aria-selected={isActive}
                            title={ws.fsPath}
                        >
                            <span
                                className="size-2 rounded-full shrink-0"
                                style={{ backgroundColor: color }}
                                aria-hidden="true"
                            />
                            <Folder className="size-3 shrink-0 opacity-60" aria-hidden="true" />
                            <span className="min-w-0 truncate">{ws.name}</span>
                            {isActive && (
                                <span className="ml-auto shrink-0 text-[10px] opacity-60">
                                    当前
                                </span>
                            )}
                        </button>
                    );
                })}
            </div>
        </div>
    );
});

// ============================================================================
// Main Component
// ============================================================================

export const WorkspaceSelector: React.FC<WorkspaceSelectorProps> = ({ vscode }) => {
    const isMultiWorkspace = useIsMultiWorkspace();
    const activeWorkspaceUri = useActiveWorkspaceUri();
    const workspaceList = useWorkspaceList();
    const setActiveWorkspace = useOpenCodeStore((s) => s.setActiveWorkspace);

    const [dropdownOpen, setDropdownOpen] = useState(false);

    const activeWorkspace = useWorkspaceInfo(activeWorkspaceUri);

    // 通知扩展侧切换工作区
    const handleSelect = useCallback(
        (uri: string) => {
            setActiveWorkspace(uri);
            if (vscode) {
                vscode.postMessage({
                    type: "opencode.switchWorkspace",
                    workspaceUri: uri,
                });
            }
        },
        [setActiveWorkspace, vscode],
    );

    // 单 workspace 场景不渲染
    if (!isMultiWorkspace) return null;

    const color = getWorkspaceColor(activeWorkspace?.colorIndex);

    return (
        <div className="relative">
            <button
                type="button"
                onClick={() => setDropdownOpen((v) => !v)}
                className={cn(
                    "inline-flex cursor-default items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-medium transition-colors",
                    "bg-white/5 hover:bg-white/10 hover:text-foreground",
                    dropdownOpen && "bg-white/10",
                )}
                title={`当前工作区: ${activeWorkspace?.name ?? "未知"}`}
                aria-label="切换工作区"
                aria-expanded={dropdownOpen}
            >
                <span
                    className="size-2 rounded-full"
                    style={{ backgroundColor: color }}
                    aria-hidden="true"
                />
                <span className="max-w-[120px] truncate">{activeWorkspace?.name ?? "工作区"}</span>
                <ChevronDown
                    className={cn(
                        "size-3 transition-transform",
                        dropdownOpen && "rotate-180",
                    )}
                    aria-hidden="true"
                />
            </button>

            {dropdownOpen && (
                <WorkspaceDropdown
                    workspaces={workspaceList}
                    activeUri={activeWorkspaceUri}
                    onSelect={handleSelect}
                    onClose={() => setDropdownOpen(false)}
                />
            )}
        </div>
    );
};

export default WorkspaceSelector;
