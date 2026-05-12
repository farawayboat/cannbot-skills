/**
 * TeamDetail
 *
 * Detail view for a single Team. Layout (top-to-bottom):
 *   1. Header: back button + icon + display name + status chip.
 *   2. Action zone (one-screen visible):
 *      - DirectoryPicker (operator directory).
 *      - Task description textarea with an optional "示例" dropdown.
 *      - 🚀 主 CTA "一键启动 Team".
 *   3. Accordions (default collapsed):
 *      - "这个 Team 能做什么" → examples list.
 *      - "工作流程"            → WorkflowDiagram.
 *      - "包含 N Agent · M Skill" → chip lists.
 *
 * The launch handler is a prop so the caller (HomePage container) can wire
 * to `developer`'s `startTeam` message once the backend signature lands.
 * Until then the caller can pass a stub that logs + optimistically sets
 * `activeExecutionStore` so the mode tag shows "Team 模式".
 */

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
    ArrowLeft,
    BookOpen,
    ChevronRight,
    ExternalLink,
    FileText,
    Loader2,
    Pencil,
    PlayCircle,
    RotateCcw,
    Users,
    Wrench,
} from "lucide-react";
import { useTeamDetail } from "../../hooks/useMarketplace";
import type {
    AgentRef,
    PluginIndex,
    TeamSkillRef,
} from "../../../shared/types/marketplace";
import { DirectoryPicker } from "../Common/DirectoryPicker";
import { postMessageToExtension } from "../../hooks/useVSCode";
import { WorkflowDiagram } from "./WorkflowDiagram";
import "./team-detail.css";

export interface TeamDetailLaunchPayload {
    teamName: string;
    directory: string;
    task: string;
}

export interface TeamDetailProps {
    plugin: PluginIndex;
    onBack: () => void;
    onLaunch: (payload: TeamDetailLaunchPayload) => void;
    /** True while the extension handshake is in progress. */
    launching?: boolean;
    /** Error message to surface below the launch button (extension reported). */
    launchError?: string | null;
}

const DEFAULT_ICON = "📦";

function resolveIcon(icon?: string): string {
    if (!icon) return DEFAULT_ICON;
    return icon.length <= 4 ? icon : DEFAULT_ICON;
}

interface SectionProps {
    title: string;
    icon?: React.ReactNode;
    meta?: string;
    defaultOpen?: boolean;
    children: React.ReactNode;
}

const Section: React.FC<SectionProps> = ({ title, icon, meta, defaultOpen = false, children }) => {
    const [open, setOpen] = useState(defaultOpen);
    return (
        <div className="team-detail__section">
            <button
                type="button"
                className="team-detail__section-toggle"
                aria-expanded={open}
                onClick={() => setOpen((v) => !v)}
            >
                <ChevronRight
                    className="team-detail__section-icon"
                    size={14}
                    aria-hidden="true"
                />
                {icon}
                <span className="team-detail__section-title-text">{title}</span>
                {meta && <span className="team-detail__section-meta">{meta}</span>}
            </button>
            <div className="team-detail__section-body" data-open={open}>
                <div className="team-detail__section-inner">{children}</div>
            </div>
        </div>
    );
};

export const TeamDetail: React.FC<TeamDetailProps> = ({
    plugin,
    onBack,
    onLaunch,
    launching,
    launchError,
}) => {
    const { detail, loading, error } = useTeamDetail(plugin.name);

    const [directory, setDirectory] = useState("");
    const [task, setTask] = useState("");
    const [examplesOpen, setExamplesOpen] = useState(false);

    useEffect(() => {
        setExamplesOpen(false);
    }, [plugin.name]);

    const displayName = plugin.displayName || plugin.name;
    const icon = resolveIcon(plugin.icon);
    const status = plugin.status || "stable";

    const statusLabels: Record<string, string> = {
        stable: "稳定",
        beta: "测试",
        preview: "预览",
        wip: "开发中",
    };

    const examples = detail?.examples ?? [];
    const agents: AgentRef[] = detail?.agents ?? [];
    const skills: TeamSkillRef[] = detail?.skills ?? [];
    const steps = detail?.workflow?.steps ?? [];

    const description = detail?.description || plugin.description || "";

    const canLaunch = directory.trim().length > 0 && !launching;

    const handleLaunch = useCallback(() => {
        if (!canLaunch) return;
        onLaunch({
            teamName: plugin.name,
            directory: directory.trim(),
            task: task.trim(),
        });
    }, [canLaunch, onLaunch, plugin.name, directory, task]);

    const agentSkillMeta = useMemo(() => {
        const a = agents.length;
        const s = skills.length;
        if (a === 0 && s === 0) return "";
        return `${a} Agent · ${s} Skill`;
    }, [agents.length, skills.length]);

    return (
        <div className="team-detail">
            {/* Header */}
            <div className="team-detail__header">
                <button
                    type="button"
                    className="team-detail__back"
                    onClick={onBack}
                    aria-label="返回首页"
                    title="返回首页"
                >
                    <ArrowLeft size={16} aria-hidden="true" />
                </button>
                <div className="team-detail__title-row">
                    <span className="team-detail__icon" aria-hidden="true">
                        {icon}
                    </span>
                    <span className="team-detail__title" title={displayName}>
                        {displayName}
                    </span>
                </div>
                <span className="team-detail__status" data-status={status}>
                    {statusLabels[status] || status}
                </span>
            </div>

            {description && (
                <p className="team-detail__description">{description}</p>
            )}

            {error && (
                <div
                    className="home-state home-state--error"
                    role="alert"
                    style={{ marginBottom: 0 }}
                >
                    <span className="home-state__icon" aria-hidden="true">
                        ⚠️
                    </span>
                    <div className="home-state__title">Team 详情加载失败</div>
                    <div className="home-state__hint">{error}</div>
                </div>
            )}

            {/* Action zone */}
            <div className="team-detail__action">
                <DirectoryPicker
                    label="选择算子目录"
                    value={directory}
                    onChange={setDirectory}
                    placeholder="点击选择或扫描工作区候选目录"
                />

                <div className="team-detail__task">
                    <div className="team-detail__task-label-row">
                        <label className="team-detail__field-label" htmlFor="team-task">
                            <FileText size={14} aria-hidden="true" />
                            任务描述（可选）
                        </label>
                        {examples.length > 0 && (
                            <button
                                type="button"
                                className="team-detail__task-examples"
                                onClick={() => setExamplesOpen((v) => !v)}
                            >
                                {examplesOpen ? "收起示例" : `示例（${examples.length}）`}
                            </button>
                        )}
                    </div>
                    <textarea
                        id="team-task"
                        className="team-detail__textarea"
                        placeholder="简述要完成的任务，比如：为 Add 算子补齐 FP16 实现"
                        rows={3}
                        value={task}
                        onChange={(e) => setTask(e.target.value)}
                    />
                    {examples.length > 0 && (
                        <div
                            className="team-detail__examples-list"
                            data-open={examplesOpen}
                        >
                            {examples.map((text, i) => (
                                <button
                                    key={i}
                                    type="button"
                                    className="team-detail__example"
                                    onClick={() => {
                                        setTask(text);
                                        setExamplesOpen(false);
                                    }}
                                >
                                    <span className="team-detail__example-index">
                                        {i + 1}.
                                    </span>
                                    <span>{text}</span>
                                </button>
                            ))}
                        </div>
                    )}
                </div>

                <button
                    type="button"
                    className="team-detail__launch"
                    onClick={handleLaunch}
                    disabled={!canLaunch}
                >
                    {launching ? (
                        <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                    ) : (
                        <PlayCircle size={16} aria-hidden="true" />
                    )}
                    {launching ? "启动中…" : "🚀 一键启动 Team"}
                </button>
                <button
                    type="button"
                    className="team-detail__open-folder"
                    onClick={() => postMessageToExtension({
                        type: "openTeamFolder",
                        teamName: plugin.name,
                    })}
                >
                    <ExternalLink size={14} /> 查看 Team 文件
                </button>
                {!directory && !launchError && (
                    <div className="team-detail__launch-hint">
                        请先选择算子目录，然后即可一键启动
                    </div>
                )}
                {launchError && (
                    <div
                        className="team-detail__launch-hint team-detail__launch-hint--error"
                        role="alert"
                    >
                        ⚠️ {launchError}
                    </div>
                )}
            </div>

            {/* Accordions */}
            <Section
                title="这个 Team 能做什么"
                icon={<BookOpen size={14} aria-hidden="true" />}
                meta={examples.length > 0 ? `${examples.length} 个示例` : undefined}
            >
                {loading ? (
                    <div className="team-detail__empty-hint">加载中…</div>
                ) : examples.length > 0 ? (
                    <div className="team-detail__examples-list" data-open="true">
                        {examples.map((text, i) => (
                            <button
                                key={i}
                                type="button"
                                className="team-detail__example"
                                onClick={() => {
                                    setTask(text);
                                }}
                            >
                                <span className="team-detail__example-index">
                                    {i + 1}.
                                </span>
                                <span>{text}</span>
                            </button>
                        ))}
                    </div>
                ) : (
                    <div className="team-detail__empty-hint">
                        尚未提供示例，你可以在上方任务描述里直接告诉 Team。
                    </div>
                )}
            </Section>

            <Section
                title="工作流程"
                icon={<PlayCircle size={14} aria-hidden="true" />}
                meta={steps.length > 0 ? `${steps.length} 步` : undefined}
            >
                <WorkflowDiagram steps={steps} />
            </Section>

            <Section
                title={`包含 ${agentSkillMeta || "Agent / Skill"}`}
                icon={<Users size={14} aria-hidden="true" />}
            >
                {loading ? (
                    <div className="team-detail__empty-hint">加载中…</div>
                ) : agents.length === 0 && skills.length === 0 ? (
                    <div className="team-detail__empty-hint">
                        Team 清单中未声明 agents/skills，这通常表示 Team 启动后会动态调用。
                    </div>
                ) : (
                    <div
                        style={{
                            display: "flex",
                            flexDirection: "column",
                            gap: 16,
                        }}
                    >
                        {agents.length > 0 && (
                            <div>
                                <div
                                    className="team-detail__field-label"
                                    style={{ marginBottom: 8 }}
                                >
                                    <Users size={14} aria-hidden="true" />
                                    Agent（{agents.length}）
                                </div>
                                <div className="team-detail__chip-list">
                                    {agents.map((agent) => (
                                        <div key={agent.name} className="team-detail__chip-row">
                                        <span
                                            className="team-detail__chip"
                                            title={agent.role || agent.name}
                                        >
                                            <span
                                                className="team-detail__chip-icon"
                                                aria-hidden="true"
                                            >
                                                🤖
                                            </span>
                                            {agent.displayName || agent.name}
                                            {agent.role && (
                                                <span className="team-detail__chip-role">
                                                    · {agent.role}
                                                </span>
                                            )}
                                        </span>
                                        <button
                                            className="team-detail__chip-action"
                                            title="编辑 Agent"
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                postMessageToExtension({
                                                    type: "editAgent",
                                                    teamName: plugin.name,
                                                    agentName: agent.name,
                                                });
                                            }}
                                        >
                                            <Pencil size={12} />
                                        </button>
                                        <button
                                            className="team-detail__chip-action"
                                            title="恢复原始"
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                postMessageToExtension({
                                                    type: "restoreAgent",
                                                    teamName: plugin.name,
                                                    agentName: agent.name,
                                                });
                                            }}
                                        >
                                            <RotateCcw size={12} />
                                        </button>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}
                        {skills.length > 0 && (
                            <div>
                                <div
                                    className="team-detail__field-label"
                                    style={{ marginBottom: 8 }}
                                >
                                    <Wrench size={14} aria-hidden="true" />
                                    Skill（{skills.length}）
                                </div>
                                <div className="team-detail__chip-list">
                                    {skills.map((skill) => (
                                        <span
                                            key={skill.name}
                                            className="team-detail__chip"
                                            title={
                                                skill.usedBy && skill.usedBy.length > 0
                                                    ? `被 ${skill.usedBy.join(", ")} 使用`
                                                    : skill.name
                                            }
                                        >
                                            <span
                                                className="team-detail__chip-icon"
                                                aria-hidden="true"
                                            >
                                                🛠
                                            </span>
                                            {skill.name}
                                        </span>
                                    ))}
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </Section>
        </div>
    );
};

export default TeamDetail;
