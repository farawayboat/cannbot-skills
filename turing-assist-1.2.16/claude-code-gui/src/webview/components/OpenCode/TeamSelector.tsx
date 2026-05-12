/**
 * Team Selector Component
 *
 * 选择 Agent Team 的下拉选择器
 * 支持 team 模式切换（进入/退出 team）
 *
 * @module components/OpenCode/TeamSelector
 */

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, Users, X, Check } from "lucide-react";
import type { TeamInfo } from "../../../shared/types/session";
import { useOpenCodeStore } from "../../stores/opencodeStore";

// ============================================================================
// Types
// ============================================================================

interface TeamSelectorProps {
    /** VS Code API for postMessage communication */
    vscode: any;
    /** 是否处于 Team 模式 */
    isTeamMode: boolean;
    /** 当前 Team 名称（处于 Team 模式时） */
    currentTeamName?: string;
    /** Team 模式变化回调 */
    onTeamModeChange?: (isTeamMode: boolean, teamName?: string) => void;
}

interface TeamState {
    /** 可用的 teams 列表 */
    availableTeams: TeamInfo[];
    /** 是否正在加载列表 */
    isLoading: boolean;
    /** 错误信息 */
    error: string | null;
}

// ============================================================================
// Component
// ============================================================================

export const TeamSelector: React.FC<TeamSelectorProps> = ({
    vscode,
    isTeamMode,
    currentTeamName,
    onTeamModeChange,
}) => {
    const [state, setState] = useState<TeamState>({
        availableTeams: [],
        isLoading: false,
        error: null,
    });
    const [isOpen, setIsOpen] = useState(false);
    const buttonRef = useRef<HTMLButtonElement>(null);
    const [dropdownPos, setDropdownPos] = useState({ right: 0, bottom: 0 });

    // 防止重复操作的锁
    const isOperatingRef = useRef(false);
    const [isEntering, setIsEntering] = useState(false);

    // 计算下拉菜单位置（向上弹出）
    const updateDropdownPos = useCallback(() => {
        if (buttonRef.current) {
            const rect = buttonRef.current.getBoundingClientRect();
            setDropdownPos({
                right: window.innerWidth - rect.right,
                bottom: window.innerHeight - rect.top + 4,
            });
        }
    }, []);

    /**
     * 发送消息到 extension 并等待特定类型的响应
     * 使用一次性 listener，避免多次调用时 listener 堆积
     */
    const sendMessageAndWait = useCallback(<T,>(message: any, responseType: string): Promise<T> => {
        return new Promise((resolve, reject) => {
            const listener = (event: any) => {
                if (event.data?.type === responseType) {
                    window.removeEventListener("message", listener);
                    if (event.data.error) {
                        reject(new Error(event.data.error));
                    } else {
                        resolve(event.data);
                    }
                }
            };

            window.addEventListener("message", listener);
            vscode.postMessage(message);

            // 30 秒超时
            setTimeout(() => {
                window.removeEventListener("message", listener);
                reject(new Error("Timeout waiting for response"));
            }, 30000);
        });
    }, [vscode]);

    // 加载可用 teams 列表
    const loadTeams = useCallback(async () => {
        if (isOperatingRef.current) return;
        isOperatingRef.current = true;
        setState((prev) => ({ ...prev, isLoading: true, error: null }));

        try {
            const response = await sendMessageAndWait<{ teams: TeamInfo[] }>(
                { type: "getAvailableTeams" },
                "availableTeams"
            );

            setState({
                availableTeams: response.teams || [],
                isLoading: false,
                error: null,
            });
        } catch (error) {
            setState({
                availableTeams: [],
                isLoading: false,
                error: error instanceof Error ? error.message : String(error),
            });
        } finally {
            isOperatingRef.current = false;
        }
    }, [sendMessageAndWait]);

    // 进入 team 模式
    const enterTeam = useCallback(async (teamName: string) => {
        // 防止重复点击
        if (isOperatingRef.current) return;
        isOperatingRef.current = true;
        setIsEntering(true);
        setState((prev) => ({ ...prev, error: null }));

        // 立即关闭下拉菜单
        setIsOpen(false);

        try {
            const result = await sendMessageAndWait<{
                ok: boolean;
                sessionId?: string;
                teamName?: string;
                error?: string;
            }>(
                {
                    type: "startTeam",
                    teamName,
                    workspaceUri: useOpenCodeStore.getState().activeWorkspaceUri ?? undefined,
                },
                "teamStarted"
            );

            if (!result.ok) {
                throw new Error(result.error || "启动 Team 失败");
            }

            onTeamModeChange?.(true, teamName);
        } catch (error) {
            setState((prev) => ({
                ...prev,
                error: error instanceof Error ? error.message : String(error),
            }));
        } finally {
            setIsEntering(false);
            isOperatingRef.current = false;
        }
    }, [sendMessageAndWait, onTeamModeChange]);

    // 退出 team 模式
    const exitTeam = useCallback(async () => {
        if (isOperatingRef.current) {
            return;
        }
        isOperatingRef.current = true;

        try {
            await sendMessageAndWait<{ previousTeamName?: string }>(
                { type: "exitTeam" },
                "teamExited"
            );

            onTeamModeChange?.(false);
        } catch (error) {
            setState((prev) => ({
                ...prev,
                error: error instanceof Error ? error.message : String(error),
            }));
        } finally {
            isOperatingRef.current = false;
        }
    }, [sendMessageAndWait, onTeamModeChange]);

    // 首次打开时加载 teams
    useEffect(() => {
        if (isOpen && state.availableTeams.length === 0 && !state.isLoading) {
            loadTeams();
        }
    }, [isOpen, state.availableTeams.length, state.isLoading, loadTeams]);

    // 打开时计算位置
    useEffect(() => {
        if (isOpen) {
            updateDropdownPos();
        }
    }, [isOpen, updateDropdownPos]);

    // 切换下拉菜单
    const toggleDropdown = useCallback(() => {
        if (isEntering) return; // 正在进入 team 时禁止切换
        if (!isOpen) {
            updateDropdownPos();
        }
        setIsOpen((prev) => !prev);
    }, [isOpen, isEntering, updateDropdownPos]);

    // 正在进入 team 时显示加载状态
    if (isEntering) {
        return (
            <div className="flex items-center gap-2 rounded-md bg-primary/10 px-3 py-1.5 text-sm">
                <Loader2 className="size-4 animate-spin text-primary" />
                <span className="text-primary">正在进入 Team 模式...</span>
            </div>
        );
    }

    // Team 模式状态条（当处于 team 模式时显示）
    if (isTeamMode) {
        const currentTeam = state.availableTeams.find(t => t.name === currentTeamName);

        return (
            <div className="flex items-center gap-2 rounded-md bg-primary/10 px-3 py-1.5 text-sm">
                <Users className="size-4 text-primary" />
                <span className="font-medium text-primary">
                    {currentTeam?.displayName || currentTeamName || "Team"}
                </span>
                <button
                    onClick={exitTeam}
                    className="text-muted-foreground hover:text-foreground ml-1 rounded p-0.5 transition-colors"
                    title="退出 Team 模式"
                >
                    <X className="size-3.5" />
                </button>
            </div>
        );
    }

    // 默认状态：显示 team 选择按钮
    return (
        <>
            {/* Team 选择按钮 */}
            <button
                ref={buttonRef}
                onClick={toggleDropdown}
                className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                title="选择 Agent Team"
            >
                <Users className="size-4" />
                <span>Teams</span>
                {state.isLoading && <Loader2 className="size-3 animate-spin" />}
            </button>

            {/* 使用固定定位的下拉菜单，避免被父容器 overflow-hidden 裁剪 */}
            {isOpen && (
                <>
                    {/* Backdrop */}
                    <div
                        className="fixed inset-0 z-40"
                        onClick={() => setIsOpen(false)}
                    />

                    {/* Dropdown Content - fixed 定位，向上弹出 */}
                    <div
                        className="bg-popover border-border fixed z-50 rounded-md border shadow-lg"
                        style={{
                            right: dropdownPos.right,
                            bottom: dropdownPos.bottom,
                            width: 320,
                        }}
                    >
                        <div className="p-3">
                            <h3 className="text-foreground mb-2 text-sm font-semibold">
                                选择 Agent Team
                            </h3>
                            <p className="text-muted-foreground mb-3 text-xs">
                                选择一个 team 进入专业模式，使用该 team 特定的 skills 和 agents
                            </p>

                            {/* Loading State */}
                            {state.isLoading && (
                                <div className="flex items-center justify-center py-8">
                                    <Loader2 className="text-muted-foreground size-6 animate-spin" />
                                </div>
                            )}

                            {/* Error State */}
                            {state.error && (
                                <div className="text-destructive bg-destructive/10 mb-3 rounded-md p-3 text-xs">
                                    {state.error}
                                </div>
                            )}

                            {/* Teams List */}
                            {!state.isLoading && !state.error && state.availableTeams.length === 0 && (
                                <div className="text-muted-foreground py-8 text-center text-sm">
                                    没有可用的 teams
                                </div>
                            )}

                            {!state.isLoading && !state.error && state.availableTeams.length > 0 && (
                                <div className="space-y-2">
                                    {state.availableTeams.map((team) => (
                                        <button
                                            key={team.name}
                                            onClick={() => enterTeam(team.name)}
                                            className="hover:bg-muted/50 bg-muted/10 w-full rounded-md p-3 text-left transition-colors"
                                        >
                                            <div className="flex items-start justify-between">
                                                <div className="flex-1">
                                                    <div className="text-foreground font-medium text-sm">
                                                        {team.displayName}
                                                    </div>
                                                    <div className="text-muted-foreground mt-1 text-xs">
                                                        {team.description}
                                                    </div>
                                                    <div className="text-muted-foreground mt-1.5 text-xs font-mono">
                                                        {team.name}
                                                    </div>
                                                </div>
                                                <Check className="text-primary size-4" />
                                            </div>
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </>
            )}
        </>
    );
};

export default TeamSelector;
