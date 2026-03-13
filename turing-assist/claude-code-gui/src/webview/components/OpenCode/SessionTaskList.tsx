/**
 * Session Task List
 *
 * 固定在输入区域上方的任务列表面板，实时显示当前会话的 todos 进度
 * 参考 Palot apps/desktop/src/renderer/components/chat/session-task-list.tsx
 *
 * @module components/OpenCode/SessionTaskList
 */

import React, { useMemo, useRef, useEffect, useState } from "react";
import { CheckCircle, CircleDot, Loader2, XCircle, Square } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import { OpenCodeMessage, OpenCodePartType } from "../../../shared/types/session";

// ============================================================================
// Types
// ============================================================================

interface Todo {
	content: string;
	status: "pending" | "in_progress" | "completed" | "cancelled";
}

interface SessionTaskListProps {
	/** 当前会话的消息列表 */
	messages: OpenCodeMessage[];
	/** 是否正在生成（用于判断是否显示动画） */
	isGenerating?: boolean;
	/** 消息是否已停止（用户点击了停止按钮） */
	isStopped?: boolean;
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * 从消息列表中提取最新的 todos
 * 只从最后一条用户消息之后的 assistant 消息中查找 todowrite
 * 这样每次用户发送新消息时，之前的 todos 就会被清除
 */
function extractLatestTodos(messages: OpenCodeMessage[]): Todo[] {
	if (!messages || messages.length === 0) return [];

	// 找到最后一条用户消息的索引
	let lastUserMessageIndex = -1;
	for (let i = messages.length - 1; i >= 0; i--) {
		if (messages[i].role === 'user') {
			lastUserMessageIndex = i;
			break;
		}
	}

	// 如果没有用户消息，不显示 todos
	if (lastUserMessageIndex === -1) return [];

	// 从最后一条用户消息之后的消息中，从后往前遍历查找最新的 todowrite
	for (let i = messages.length - 1; i > lastUserMessageIndex; i--) {
		const message = messages[i];
		if (!message.parts) continue;

		// 从后往前遍历 parts
		for (let j = message.parts.length - 1; j >= 0; j--) {
			const part = message.parts[j];

			// 检查是否是 tool 类型的 todowrite
			if (part.type === OpenCodePartType.TOOL) {
				const toolPart = part as any;
				if (toolPart.tool === "todowrite") {
					const todos = toolPart.state?.input?.todos as Todo[] | undefined;
					if (todos && todos.length > 0) {
						return todos;
					}
				}
			}
		}
	}

	return [];
}

/** 状态图标组件 */
function TodoStatusIcon({ status, isStopped }: { status: string; isStopped?: boolean }) {
	// 当消息已停止且 todo 正在进行中时，显示停止图标
	if (isStopped && status === "in_progress") {
		return <Square className="size-3 text-muted-foreground/60" />;
	}

	switch (status) {
		case "completed":
			return <CheckCircle className="size-3 text-emerald-500/80" />;
		case "in_progress":
			return <Loader2 className="size-3 animate-spin text-blue-400" />;
		case "cancelled":
			return <XCircle className="size-3 text-muted-foreground/30" />;
		default:
			return <CircleDot className="size-3 text-muted-foreground/30" />;
	}
}

// ============================================================================
// Main Component
// ============================================================================

export const SessionTaskList: React.FC<SessionTaskListProps> = ({
	messages,
	isGenerating = false,
	isStopped = false,
}) => {
	const [isExpanded, setIsExpanded] = useState(true);
	const scrollRef = useRef<HTMLDivElement>(null);

	// 保存上一次有效的 todos，用于在更新过程中保持显示
	const prevTodosRef = useRef<Todo[]>([]);

	// 提取最新的 todos
	const extractedTodos = useMemo(() => extractLatestTodos(messages), [messages]);

	// 如果提取到有效的 todos，更新 ref
	// 如果正在生成中且提取为空，使用上一次的 todos（防止闪烁）
	const todos = useMemo(() => {
		if (extractedTodos.length > 0) {
			prevTodosRef.current = extractedTodos;
			return extractedTodos;
		}
		// 如果正在生成中，保持上一次的 todos
		if (isGenerating && prevTodosRef.current.length > 0) {
			return prevTodosRef.current;
		}
		return [];
	}, [extractedTodos, isGenerating]);

	// 当发送新用户消息时（isGenerating 从 false 变为 true 且 todos 为空），清除缓存的 todos
	useEffect(() => {
		if (isGenerating && extractedTodos.length === 0) {
			// 检查是否是新会话开始（没有找到任何 todowrite）
			// 这里通过检查 extractLatestTodos 的逻辑来判断
			// 如果消息列表中最后一条用户消息之后没有任何 todowrite，说明是新会话
			prevTodosRef.current = [];
		}
	}, [isGenerating, extractedTodos.length]);

	// 计算完成的任务数
	const completedCount = useMemo(
		() => todos.filter((t) => t.status === "completed").length,
		[todos]
	);

	// 找到当前正在进行的任务
	const activeTask = useMemo(
		() => todos.find((t) => t.status === "in_progress"),
		[todos]
	);

	// 是否全部完成
	const allCompleted = completedCount === todos.length && todos.length > 0;

	// 自动滚动到底部
	useEffect(() => {
		if (isExpanded && scrollRef.current) {
			scrollRef.current.scrollTo({
				top: scrollRef.current.scrollHeight,
				behavior: "smooth",
			});
		}
	}, [todos, isExpanded]);

	// 没有任务时不显示
	if (todos.length === 0) return null;

	return (
		<div className="mb-2 animate-in fade-in duration-200 rounded-lg glass-panel">
			{/* Header — 始终可见，点击切换展开/折叠 */}
			<button
				type="button"
				onClick={() => setIsExpanded((prev) => !prev)}
				className={cn(
					"flex w-full items-center gap-2.5 px-3 py-1.5 text-left transition-colors hover:bg-white/5",
					isExpanded ? "rounded-t-lg" : "rounded-lg"
				)}
			>
				{/* 进度文本 */}
				<span className="flex-1 min-w-0 truncate text-xs text-muted-foreground">
					<span className={allCompleted ? "text-emerald-500/80" : "text-foreground"}>
						{completedCount}
					</span>{" "}
					/ {todos.length} 任务完成
					{!isExpanded && activeTask && (
						<>
							{" · "}
							<span className="text-foreground/80">{activeTask.content}</span>
						</>
					)}
				</span>

				{/* 展开/折叠指示器 */}
				<svg
					className={cn(
						"size-3 shrink-0 text-muted-foreground/30 transition-transform duration-200",
						isExpanded ? "rotate-180" : "rotate-0"
					)}
					aria-hidden="true"
					viewBox="0 0 16 16"
					fill="none"
					stroke="currentColor"
					strokeWidth="2"
					strokeLinecap="round"
					strokeLinejoin="round"
				>
					<path d="M4 6l4 4 4-4" />
				</svg>
			</button>

			{/* 可展开的任务列表 */}
			<div
				className={cn(
					"grid transition-[grid-template-rows] duration-200 ease-out",
					isExpanded ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
				)}
			>
				<div className="overflow-hidden">
					<div
						ref={scrollRef}
						className="max-h-44 overflow-y-auto border-t border-white/5 bg-black/10 px-3 pb-2 pt-1.5"
					>
						<ol className="space-y-1">
							{todos.map((todo, index) => (
								<li
									// key 包含 status，确保状态变化时重新挂载（触发动画）
									key={`${index}-${todo.status}`}
									className="flex items-start gap-2 animate-in fade-in-0 slide-in-from-bottom-1 duration-300"
									style={{
										animationDelay: `${index * 35}ms`,
										animationFillMode: "backwards",
									}}
								>
									<span className="mt-px shrink-0">
										<TodoStatusIcon status={todo.status} isStopped={isStopped} />
									</span>
									<span className="flex items-baseline gap-1 text-[11px] leading-relaxed">
										<span className="shrink-0 tabular-nums text-muted-foreground/30">
											{index + 1}.
										</span>
										<span
											className={cn(
												"transition-colors duration-300",
												todo.status === "completed"
													? "text-muted-foreground/40 line-through"
													: todo.status === "cancelled"
														? "text-muted-foreground/25 line-through"
														: todo.status === "in_progress"
															? "text-foreground/90"
															: "text-muted-foreground/60"
											)}
										>
											{todo.content}
										</span>
									</span>
								</li>
							))}
						</ol>
					</div>
				</div>
			</div>
		</div>
	);
};

export default SessionTaskList;
