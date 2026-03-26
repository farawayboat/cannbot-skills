/**
 * SubAgentCard - 子代理执行过程卡片
 *
 * 显示 Agent (task 工具) 的执行过程，包括：
 * - 实时工具调用状态
 * - 流式文本输出
 * - 多层级嵌套 agent 支持
 * - 子会话权限/问题等待状态指示
 * - 智能折叠（并行 sub-agent 默认折叠）
 *
 * 参考 palot/apps/desktop/src/renderer/components/chat/sub-agent-card.tsx 实现
 *
 * @module components/OpenCode/parts/SubAgentCard
 */

import {
	ChevronDown,
	ChevronRight,
	ChevronUp,
	Loader2,
	MessageCircleQuestion,
	ShieldAlert,
	Zap,
} from "lucide-react";
import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
	OpenCodePartType,
	OpenCodeTextPart,
	OpenCodeToolPart,
	OpenCodeReasoningPart,
} from "../../../../shared/types/session";
import { cn } from "../../../../shared/utils/cn";
import { useSubSessionMessages } from "../../../hooks/useSubSessionMessages";
import { useToolElapsedTime } from "../../../hooks/useToolElapsedTime";
import { useOpenCodeStore, useStreamingVersion } from "../../../stores/opencodeStore";
import { getToolCategory, TOOL_CATEGORY_COLORS } from "../../../ui/tool-card";
import { getStreamingPartsForSession } from "../../../stores/streaming";

// ============================================================================
// Types
// ============================================================================

type CollapseState = "closed" | "summary" | "expanded";

interface SubAgentCardProps {
	/** 父工具部件 */
	part: OpenCodeToolPart;
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * 从 markdown 字符串中提取第一行有意义的文本
 */
function extractFirstLine(md: string): string | undefined {
	const lines = md.split("\n");
	for (const raw of lines) {
		const line = raw
			.replace(/^#{1,6}\s+/, "") // 移除标题标记
			.replace(/^[-*_]{3,}\s*$/, "") // 移除水平线
			.replace(/\*{1,2}([^*]+)\*{1,2}/g, "$1") // 移除加粗/斜体
			.replace(/`([^`]+)`/g, "$1") // 移除行内代码
			.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1") // 移除链接
			.replace(/^[-*+]\s+/, "") // 移除无序列表标记
			.replace(/^\d+\.\s+/, "") // 移除有序列表标记
			.trim();
		if (line.length > 0) return line;
	}
	return undefined;
}

/**
 * 获取工具图标和标题
 */
function getToolInfo(tool: string): { icon: typeof Zap; title: string } {
	switch (tool) {
		case "read":
			return { icon: Zap, title: "Read" };
		case "glob":
		case "grep":
		case "list":
			return { icon: Zap, title: "Search" };
		case "webfetch":
			return { icon: Zap, title: "Fetch" };
		case "bash":
			return { icon: Zap, title: "Shell" };
		case "edit":
			return { icon: Zap, title: "Edit" };
		case "write":
			return { icon: Zap, title: "Write" };
		case "apply_patch":
			return { icon: Zap, title: "Patch" };
		case "task":
			return { icon: Zap, title: "Agent" };
		case "todowrite":
		case "todoread":
			return { icon: Zap, title: "Todos" };
		case "question":
			return { icon: MessageCircleQuestion, title: "Question" };
		default:
			return { icon: Zap, title: tool };
	}
}

/**
 * 获取工具副标题
 */
function getToolSubtitle(part: OpenCodeToolPart): string | undefined {
	const state = part.state;
	const input = state.input;

	switch (part.tool) {
		case "read":
			return (input.filePath as string) ?? (input.path as string);
		case "glob":
		case "grep":
		case "list":
			return (input.pattern as string) ?? (input.path as string);
		case "bash":
			return (input.command as string)?.slice(0, 60);
		case "edit":
		case "write":
			return (input.filePath as string) ?? (input.path as string);
		case "webfetch":
			return (input.url as string);
		case "task":
			return (input.description as string);
		default:
			return undefined;
	}
}

/**
 * 根据工具类型获取状态描述
 */
function getStatusDescription(tool: string): string {
	switch (tool) {
		case "task":
			return "委派任务中...";
		case "todowrite":
		case "todoread":
			return "规划中...";
		case "read":
			return "读取文件...";
		case "list":
		case "grep":
		case "glob":
			return "搜索代码库...";
		case "webfetch":
			return "获取网络内容...";
		case "edit":
		case "write":
		case "apply_patch":
			return "编辑文件...";
		case "bash":
			return "执行命令...";
		default:
			return `执行 ${tool}...`;
	}
}

// ============================================================================
// SubAgentCard Component
// ============================================================================

/**
 * 子代理卡片组件
 *
 * 三层折叠状态：
 * - closed: 仅显示标题栏
 * - summary: 标题 + 文本预览（第一行）
 * - expanded: 标题 + 工具活动 + 完整 Markdown 响应
 *
 * 智能折叠：
 * - 并行 sub-agent 默认 summary
 * - 非并行 sub-agent 运行时 expanded，完成后 summary
 */
const SubAgentCardComponent: React.FC<SubAgentCardProps> = ({ part: propPart }) => {
	// ========== 从 store 读取实时 part 状态 ==========
	// 获取消息的部件列表（用于并行检测和实时状态）
	const messageParts = useOpenCodeStore((state) => {
		if (!propPart.messageID) return undefined;
		// 查找包含此部件的消息
		for (const [, msgs] of state.messages) {
			const msg = msgs.find((m) => m.parts.some((p) => p.id === propPart.id));
			if (msg) return msg.parts;
		}
		return undefined;
	});

	// 获取实时的 part（避免 props 过时）
	const livePart = useMemo(() => {
		return messageParts?.find(
			(p): p is OpenCodeToolPart =>
				p.id === propPart.id && p.type === OpenCodePartType.TOOL
		);
	}, [messageParts, propPart.id]);
	const part = livePart ?? propPart;

	// ========== 并行 sub-agent 检测 ==========
	// 当同一消息中有多个 task 工具时，默认使用 summary 状态
	const hasParallelSiblings = useMemo(() => {
		const taskCount = messageParts?.filter(
			(p) => p.type === OpenCodePartType.TOOL && (p as OpenCodeToolPart).tool === "task"
		).length ?? 0;
		return taskCount > 1;
	}, [messageParts]);

	// ========== 会话状态 ==========
	const currentSessionId = useOpenCodeStore((state) => state.currentSessionId);
	const subSessions = useOpenCodeStore((state) => state.subSessions);
	const sessions = useOpenCodeStore((state) => state.sessions);

	// 任务标题
	const taskTitle = useMemo(() => {
		return (
			(part.state.input?.description as string) ??
			("title" in part.state ? (part.state.title as string) : undefined) ??
			"子代理"
		);
	}, [part]);

	// ========== 子会话 ID 获取 ==========
	// 参考 palot 的 sessionId 提取逻辑
	const childSessionId = useMemo(() => {
		if (part.tool !== "task") return null;

		// 方法 1: 从 part.state.metadata 获取（palot 方式）
		const metadataSessionId = part.metadata?.sessionId as string | undefined;
		if (metadataSessionId) {
			return metadataSessionId;
		}

		// 方法 2: 从 part.sessionID 获取
		if (part.sessionID && part.sessionID !== currentSessionId) {
			return part.sessionID;
		}

		// 方法 3: 通过任务描述匹配子会话（兜底）
		if (!currentSessionId || !taskTitle) return null;

		for (const [subId, parentId] of subSessions.entries()) {
			if (parentId === currentSessionId) {
				const sessionInfo = sessions.get(subId);
				if (sessionInfo?.title?.includes(taskTitle.substring(0, 30))) {
					return subId;
				}
			}
		}

		return null;
	}, [part, currentSessionId, subSessions, sessions, taskTitle]);

	// ========== 子会话消息和流式版本 ==========
	const { messages: childMessages } = useSubSessionMessages(
		childSessionId,
		currentSessionId ?? undefined,
	);

	// 订阅子会话的流式版本（仅当子会话流式传输时触发重渲染）
	const streamingVersion = useStreamingVersion(childSessionId);

	// 获取子会话的流式数据
	const streamingParts = useMemo(() => {
		if (!childSessionId) return {};
		void streamingVersion; // 触发依赖
		return getStreamingPartsForSession(childSessionId);
	}, [childSessionId, streamingVersion]);

	// ========== 子会话权限/问题检测 ==========
	// 参考 palot 的 childSessionEntry 检测
	const childSessionEntry = useOpenCodeStore((state) =>
		childSessionId ? state.sessions.get(childSessionId) : undefined
	);
	const childHasPendingPermission = (childSessionEntry?.permissions?.length ?? 0) > 0;
	const childHasPendingQuestion = (childSessionEntry?.questions?.length ?? 0) > 0;

	// ========== 运行状态 ==========
	const isRunning = part.state.status === "running" || part.state.status === "pending";
	const isError = part.state.status === "failed";
	const isCompleted = part.state.status === "completed";

	// 子会话等待状态（运行中且有权限/问题待处理）
	const childIsWaiting = isRunning && (childHasPendingPermission || childHasPendingQuestion);

	// Agent 类型
	const agentType = useMemo(() => {
		return (part.state.input?.subagent_type as string) ?? "general";
	}, [part]);

	// ========== 折叠状态（智能折叠） ==========
	// 并行 sub-agent 默认 summary，非并行默认 expanded
	const [collapseState, setCollapseState] = useState<CollapseState>(
		hasParallelSiblings ? "summary" : "expanded"
	);
	const wasRunningRef = useRef(isRunning);

	// 运行时保持展开，完成时自动折叠
	useEffect(() => {
		if (wasRunningRef.current && !isRunning) {
			// 从运行变为完成/错误，延迟折叠
			requestAnimationFrame(() => {
				setCollapseState((prev) => (prev === "expanded" ? "summary" : prev));
			});
		}
		wasRunningRef.current = isRunning;
	}, [isRunning]);

	// 如果没有文本且处于 summary 状态，回退到 closed
	const firstLineRef = useRef<string | undefined>();
	useEffect(() => {
		if (collapseState === "summary" && !firstLineRef.current) {
			setCollapseState("closed");
		}
	}, [collapseState]);

	// ========== 折叠控制 ==========
	const handleHeaderToggle = useCallback(() => {
		setCollapseState((prev) => {
			if (prev === "closed") return isRunning ? "expanded" : "summary";
			return "closed";
		});
	}, [isRunning]);

	const handleShowMore = useCallback((e: React.MouseEvent) => {
		e.stopPropagation();
		setCollapseState("expanded");
	}, []);

	const handleShowLess = useCallback((e: React.MouseEvent) => {
		e.stopPropagation();
		setCollapseState("summary");
	}, []);

	// ========== 耗时计算 ==========
	const elapsedTime = useToolElapsedTime(part);
	const duration = useMemo(() => {
		if (part.state.time?.start) {
			const start = part.state.time.start;
			const end = part.state.time.end || Date.now();
			const seconds = Math.round((end - start) / 1000);
			if (seconds < 60) return `${seconds}s`;
			const minutes = Math.floor(seconds / 60);
			const remainingSeconds = seconds % 60;
			return `${minutes}m ${remainingSeconds}s`;
		}
		return undefined;
	}, [part.state.time]);

	// ========== 从子会话消息提取活动和文本 ==========
	const { latestToolParts, latestText, childStatus } = useMemo(() => {
		if (!childMessages || childMessages.length === 0) {
			return { latestToolParts: [], latestText: undefined, childStatus: undefined };
		}

		const toolParts: OpenCodeToolPart[] = [];
		let latestText: string | undefined;
		let lastStatus: string | undefined;

		for (const msg of childMessages) {
			// 获取该消息的流式覆盖
			const overrides = streamingParts[msg.id];

			for (const bp of msg.parts) {
				// 应用流式覆盖
				const p = overrides?.[bp.id] ?? bp;

				if (p.type === OpenCodePartType.TOOL) {
					const toolPart = p as OpenCodeToolPart;
					if (toolPart.tool !== "todoread") {
						toolParts.push(toolPart);
					}
				}

				// 跟踪最后的文本（向前遍历时覆盖）
				if (p.type === OpenCodePartType.TEXT) {
					const textPart = p as OpenCodeTextPart;
					if (textPart.text?.trim()) {
						latestText = textPart.text.trim();
					}
				}

				// 跟踪状态
				if (p.type === OpenCodePartType.TOOL) {
					lastStatus = getStatusDescription((p as OpenCodeToolPart).tool);
				} else if (p.type === OpenCodePartType.REASONING) {
					lastStatus = "思考中...";
				} else if (p.type === OpenCodePartType.TEXT) {
					lastStatus = "生成响应...";
				}
			}
		}

		return {
			latestToolParts: toolParts.slice(-3),
			latestText,
			childStatus: lastStatus ?? "工作中...",
		};
	}, [childMessages, streamingParts]);

	// 提取第一行用于摘要预览
	const firstLine = useMemo(() => extractFirstLine(latestText ?? ""), [latestText]);
	firstLineRef.current = firstLine;

	const hasMore = useMemo(() => {
		if (!latestText || !firstLine) return false;
		const rest = latestText.slice(latestText.indexOf(firstLine) + firstLine.length).trim();
		return rest.length > 0;
	}, [latestText, firstLine]);

	const showSummary = collapseState === "summary" || collapseState === "expanded";
	const showExpanded = collapseState === "expanded";

	return (
		<div
			className={cn(
				"overflow-hidden rounded-lg border-l-2 glass-panel",
				TOOL_CATEGORY_COLORS.delegate,
				isError && "bg-red-500/5",
			)}
		>
			{/* 标题栏 - 始终可见 */}
			<div className="flex items-center gap-2.5 bg-white/[0.02] px-3 py-2 hover:bg-white/5">
				{/* 点击区域切换折叠状态 */}
				<button
					type="button"
					onClick={handleHeaderToggle}
					className="flex min-w-0 flex-1 items-center gap-2.5 text-left transition-colors"
				>
					<ChevronRight
						className={cn(
							"size-3 shrink-0 text-muted-foreground/50 transition-transform",
							collapseState !== "closed" && "rotate-90",
						)}
					/>
					<Zap
						className={cn(
							"size-3.5 shrink-0",
							isRunning ? "text-muted-foreground animate-pulse" : "text-muted-foreground",
						)}
					/>
					<span className="text-xs font-medium text-foreground/80">Agent</span>
					<span className="shrink-0 text-xs text-muted-foreground/60">({agentType})</span>
					<span className="min-w-0 truncate text-xs text-muted-foreground/50">{taskTitle}</span>
				</button>

				{/* 右侧：等待状态 / 状态 / 耗时 */}
				<div className="flex shrink-0 items-center gap-2.5">
					{/* 等待权限审批指示 */}
					{childIsWaiting && childHasPendingPermission && (
						<span className="flex items-center gap-1 text-[11px] font-medium text-amber-400">
							<ShieldAlert className="size-3 shrink-0" aria-hidden="true" />
							需要审批
						</span>
					)}
					{/* 等待问题回答指示 */}
					{childIsWaiting && childHasPendingQuestion && !childHasPendingPermission && (
						<span className="flex items-center gap-1 text-[11px] font-medium text-amber-400">
							<MessageCircleQuestion className="size-3 shrink-0" aria-hidden="true" />
							等待回答
						</span>
					)}
					{/* 运行状态 */}
					{isRunning && !childIsWaiting && childStatus && (
						<span className="text-[11px] text-muted-foreground/60">{childStatus}</span>
					)}
					{isRunning && elapsedTime && (
						<span className="text-[11px] tabular-nums text-muted-foreground/40">
							{elapsedTime}
						</span>
					)}
					{isRunning && !childIsWaiting && (
						<Loader2 className="size-3 animate-spin text-muted-foreground/40" />
					)}
					{childIsWaiting && (
						<Loader2 className="size-3 animate-spin text-amber-400/60" />
					)}
					{/* 完成后的耗时 */}
					{!isRunning && duration && (
						<span className="text-[11px] text-muted-foreground/40">{duration}</span>
					)}
				</div>
			</div>

			{/* 摘要状态：单行预览 */}
			{showSummary && !showExpanded && firstLine && (
				<div className="flex items-baseline gap-2 border-t border-border/30 px-3.5 py-2">
					<p className="min-w-0 flex-1 truncate text-[11px] leading-relaxed text-muted-foreground/70 italic">
						{firstLine}
					</p>
					{hasMore && (
						<button
							type="button"
							onClick={handleShowMore}
							className="inline-flex shrink-0 items-center gap-0.5 text-[10px] font-medium text-primary/70 transition-colors hover:text-primary"
						>
							显示更多
							<ChevronDown className="size-3" />
						</button>
					)}
				</div>
			)}

			{/* 展开状态：完整内容 */}
			{showExpanded && (
				<>
					{/* 实时工具活动 */}
					{latestToolParts.length > 0 && (
						<div className="border-t border-border/30 px-3.5 py-2">
							<div className="space-y-1">
								{latestToolParts.map((tp) => {
									const { icon: TpIcon, title } = getToolInfo(tp.tool);
									const tpSubtitle = getToolSubtitle(tp);
									const category = getToolCategory(tp.tool);
									const borderColor = TOOL_CATEGORY_COLORS[category];
									const tpRunning = tp.state.status === "running" || tp.state.status === "pending";
									const tpError = tp.state.status === "failed";

									return (
										<div
											key={tp.id}
											className={cn(
												"flex items-center gap-2 rounded border-l-2 px-2.5 py-1 text-[11px]",
												borderColor,
											)}
										>
											<TpIcon
												className={cn(
													"size-3 shrink-0",
													tpError
														? "text-red-400"
														: tpRunning
															? "text-muted-foreground animate-pulse"
															: "text-muted-foreground/60",
												)}
											/>
											<span
												className={cn(
													"font-medium",
													tpError ? "text-red-400" : "text-foreground/70",
												)}
											>
												{title}
											</span>
											{tpSubtitle && (
												<span className="min-w-0 truncate text-muted-foreground/50">
													{tpSubtitle.length > 40 ? tpSubtitle.slice(0, 40) + "..." : tpSubtitle}
												</span>
											)}
										</div>
									);
								})}
							</div>
						</div>
					)}

					{/* 完整响应内容 */}
					{latestText && (
						<div className="border-t border-border/30 px-3.5 py-2.5">
							<div className="max-h-96 overflow-y-auto text-xs text-muted-foreground">
								<pre className="whitespace-pre-wrap leading-relaxed font-sans">
									{latestText}
								</pre>
							</div>
							{hasMore && (
								<button
									type="button"
									onClick={handleShowLess}
									className="mt-2 inline-flex items-center gap-0.5 text-[10px] font-medium text-primary/70 transition-colors hover:text-primary"
								>
									收起
									<ChevronUp className="size-3" />
								</button>
							)}
						</div>
					)}

					{/* 完成 / 错误状态 */}
					{isCompleted && !latestToolParts.length && !latestText && (
						<div className="border-t border-border/30 px-3.5 py-2">
							<span className="text-[11px] text-muted-foreground/50">已完成</span>
						</div>
					)}
					{isError && (
						<div className="border-t border-red-500/20 bg-red-500/5 px-3.5 py-2">
							<span className="text-[11px] text-red-400">
								{part.state.error || "子代理执行失败"}
							</span>
						</div>
					)}
				</>
			)}

			{/* 错误在摘要状态也显示 */}
			{showSummary && !showExpanded && isError && (
				<div className="border-t border-red-500/20 bg-red-500/5 px-3.5 py-2">
					<span className="text-[11px] text-red-400">
						{part.state.error || "子代理执行失败"}
					</span>
				</div>
			)}
		</div>
	);
};

/**
 * 使用 memo 包装的 SubAgentCard 组件
 */
export const SubAgentCard = memo(SubAgentCardComponent);

export default SubAgentCard;
