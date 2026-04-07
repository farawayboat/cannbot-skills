/**
 * OpenCode Tool Part
 *
 * 工具调用部件组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-tool-call.tsx 适配
 *
 * @module components/OpenCode/parts/ToolPart
 */

import {
	AlertTriangle,
	BookOpen,
	CheckCircle,
	CheckSquare,
	Code,
	Edit3,
	Eye,
	FileCode,
	Globe,
	Loader2,
	MessageCircleQuestion,
	Minus,
	Plus,
	Search,
	Square,
	Terminal as TerminalIcon,
	Trash2,
	Wrench,
	Zap,
} from "lucide-react";
import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useToolElapsedTime } from "../../../hooks/useToolElapsedTime";
import { OpenCodeToolPart as ToolPartType } from "../../../../shared/types/session";
import { getVSCode } from "../../../hooks/useVSCode";
import { cn } from "../../../../shared/utils/cn";
import { SubAgentCard } from "./SubAgentCard";
import {
	CodeBlock,
	CodeBlockContent,
} from "../../../ui/ai-elements/code-block";
import { Diff, DiffContent } from "../../../ui/ai-elements/diff";
import {
	Terminal,
	TerminalContent,
	TerminalCopyButton,
	TerminalHeader,
	TerminalTitle,
} from "../../../ui/ai-elements/terminal";
import { getToolCategory, ToolCard } from "../../../ui/tool-card";

// ============================================================================
// Types
// ============================================================================

export interface ToolPartProps {
	/** 部件数据 */
	part: ToolPartType;
	/** 回答问题回调（用于 question 工具） */
	onAnswerQuestion?: (toolCallId: string, answers: string[][]) => void;
	/** 消息状态（用于判断会话是否正在进行中） */
	messageStatus?: 'pending' | 'streaming' | 'completed' | 'failed' | 'stopped';
	/** 删除回调 */
	onDelete?: () => void;
}

// ============================================================================
// Constants
// ============================================================================

const MAX_OUTPUT_LENGTH = 5000;

function truncateOutput(output: string, max = MAX_OUTPUT_LENGTH): string {
	if (output.length <= max) return output;
	return `${output.slice(0, max)}\n... (已截断)`;
}

// ============================================================================
// Helpers
// ============================================================================

/** 检测语言 */
function detectLanguage(filePath: string | undefined): string {
	if (!filePath) return "text";
	const ext = filePath.split(".").pop()?.toLowerCase();
	const languageMap: Record<string, string> = {
		ts: "typescript",
		tsx: "tsx",
		js: "javascript",
		jsx: "jsx",
		py: "python",
		rs: "rust",
		go: "go",
		java: "java",
		c: "c",
		cpp: "cpp",
		cs: "csharp",
		rb: "ruby",
		php: "php",
		swift: "swift",
		kt: "kotlin",
		sh: "bash",
		json: "json",
		xml: "xml",
		html: "html",
		css: "css",
		scss: "scss",
		md: "markdown",
		yml: "yaml",
		yaml: "yaml",
		sql: "sql",
	};
	return languageMap[ext || ""] || "text";
}

/** 缩短路径 */
function shortenPath(path: string | undefined): string | undefined {
	if (!path) return undefined;
	const parts = path.split("/");
	if (parts.length <= 2) return path;
	return parts.slice(-2).join("/");
}

/** Hook: 读取文件内容并提取上下文行 */
function useFileContext(
	filePath: string | undefined,
	targetString: string | undefined,
	contextLines: number = 5
): { contextBefore: string; contextAfter: string; startLine: number } | null {
	const [context, setContext] = useState<{ contextBefore: string; contextAfter: string; startLine: number } | null>(null);
	const cacheRef = useRef<Map<string, { contextBefore: string; contextAfter: string; startLine: number }>>(new Map());

	useEffect(() => {
		if (!filePath || !targetString) {
			setContext(null);
			return;
		}

		// 检查缓存
		const cacheKey = `${filePath}:${targetString.slice(0, 100)}`;
		const cached = cacheRef.current.get(cacheKey);
		if (cached) {
			setContext(cached);
			return;
		}

		// 请求文件内容
		const vscode = getVSCode();
		if (!vscode) {
			setContext(null);
			return;
		}

		const handleMessage = (event: MessageEvent) => {
			const message = event.data;
			if (message.type === "fileContentResponse" && message.results?.[0]) {
				window.removeEventListener("message", handleMessage);

				const result = message.results[0];
				if (result.error || !result.content) {
					setContext(null);
					return;
				}

				// 在文件内容中查找 targetString 的位置
				const lines = result.content.split("\n");
				const targetLines = targetString.split("\n");
				const firstTargetLine = targetLines[0];

				// 查找匹配的起始行
				let startLineIndex = -1;
				for (let i = 0; i <= lines.length - targetLines.length; i++) {
					if (lines[i] === firstTargetLine) {
						// 检查后续行是否匹配
						let match = true;
						for (let j = 1; j < targetLines.length; j++) {
							if (lines[i + j] !== targetLines[j]) {
								match = false;
								break;
							}
						}
						if (match) {
							startLineIndex = i;
							break;
						}
					}
				}

				if (startLineIndex === -1) {
					setContext(null);
					return;
				}

				// 提取上下文行
				const contextBeforeStart = Math.max(0, startLineIndex - contextLines);
				const contextAfterEnd = Math.min(lines.length, startLineIndex + targetLines.length + contextLines);

				const contextBefore = lines.slice(contextBeforeStart, startLineIndex).join("\n");
				const contextAfter = lines.slice(startLineIndex + targetLines.length, contextAfterEnd).join("\n");

				const result_context = {
					contextBefore: contextBefore ? contextBefore + "\n" : "",
					contextAfter: contextAfter ? "\n" + contextAfter : "",
					startLine: contextBeforeStart + 1, // 行号从 1 开始
				};

				cacheRef.current.set(cacheKey, result_context);
				setContext(result_context);
			}
		};

		window.addEventListener("message", handleMessage);

		// 发送请求 - 使用 fileContentRequest 类型
		vscode.postMessage({
			type: "fileContentRequest",
			filePaths: [filePath],
		});

		// 超时处理
		const timeout = setTimeout(() => {
			window.removeEventListener("message", handleMessage);
			setContext(null);
		}, 5000);

		return () => {
			clearTimeout(timeout);
			window.removeEventListener("message", handleMessage);
		};
	}, [filePath, targetString, contextLines]);

	return context;
}

/** 格式化输入参数 */
function formatInputParams(input: Record<string, unknown>): string | undefined {
	const entries = Object.entries(input);
	if (entries.length === 0) return undefined;

	const parts: string[] = [];
	for (const [key, value] of entries) {
		if (value == null) continue;
		const strVal = typeof value === "string" ? value : JSON.stringify(value);
		const truncated = strVal.length > 60 ? `${strVal.slice(0, 57)}...` : strVal;
		parts.push(`${key}=${truncated}`);
	}

	if (parts.length === 0) return undefined;
	return `[${parts.join(", ")}]`;
}

/** 从原始数据提取字段 */
function extractFromRaw(state: ToolPartType["state"], ...fields: string[]): string | undefined {
	if (!("raw" in state) || typeof state.raw !== "string" || !state.raw) return undefined;
	const raw = state.raw;
	for (const field of fields) {
		const pattern = new RegExp(`"${field}"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)"`);
		const match = raw.match(pattern);
		if (match?.[1]) return match[1];
	}
	return undefined;
}

/** 内置 slash command 列表（这些不是 skill） */
const BUILT_IN_SLASH_COMMANDS = new Set([
	"undo",
	"redo",
	"compact",
	"fork",
	"skills",
	"clear",
	"help",
	"init",
	"review"
])

/**
 * 检查是否是 MCP 工具
 * MCP 工具通常以 mcp__ 开头
 */
function isMcpTool(tool: string): boolean {
	return tool.startsWith("mcp__") || tool.startsWith("mcp_")
}

/** 获取工具信息 */
function getToolInfo(tool: string): { icon: typeof Wrench; title: string } {
	switch (tool) {
		case "read":
			return { icon: Eye, title: "Read" };
		case "glob":
			return { icon: Search, title: "Glob" };
		case "grep":
			return { icon: Search, title: "Grep" };
		case "list":
			return { icon: Search, title: "List" };
		case "webfetch":
			return { icon: Globe, title: "Fetch" };
		case "bash":
			return { icon: TerminalIcon, title: "Shell" };
		case "edit":
			return { icon: Edit3, title: "Edit" };
		case "write":
			return { icon: FileCode, title: "Write" };
		case "apply_patch":
			return { icon: Code, title: "Patch" };
		case "task":
			return { icon: Zap, title: "Agent" };
		case "todowrite":
			return { icon: CheckSquare, title: "Todos" };
		case "todoread":
			return { icon: CheckSquare, title: "Todos" };
		case "question":
			return { icon: MessageCircleQuestion, title: "Question" };
		default:
			// 排除 MCP 工具
			if (isMcpTool(tool)) {
				return { icon: Wrench, title: tool };
			}
			// 反向检测：以 / 开头，但不是内置 slash command，则是 skill
			if (tool.startsWith("/") && !BUILT_IN_SLASH_COMMANDS.has(tool.slice(1))) {
				return { icon: BookOpen, title: tool.slice(1) };
			}
			return { icon: Wrench, title: tool };
	}
}

/** 获取工具副标题 */
function getToolSubtitle(part: ToolPartType): string | undefined {
	const state = part.state;
	const input = state.input;
	const title = "title" in state ? (state.title as string | undefined) : undefined;

	let subtitle: string | undefined;

	switch (part.tool) {
		case "read":
			subtitle =
				shortenPath((input.filePath as string) ?? (input.path as string)) ??
				shortenPath(extractFromRaw(state, "filePath", "path"));
			break;
		case "glob":
		case "grep":
		case "list":
			subtitle =
				(input.pattern as string) ??
				(input.path as string) ??
				extractFromRaw(state, "pattern", "path");
			break;
		case "bash":
			subtitle =
				title ??
				(input.description as string) ??
				(input.command as string) ??
				extractFromRaw(state, "command", "description");
			break;
		case "edit":
		case "write":
			subtitle =
				shortenPath((input.filePath as string) ?? (input.path as string)) ??
				shortenPath(extractFromRaw(state, "filePath", "path"));
			break;
		case "webfetch":
			subtitle = (input.url as string) ?? extractFromRaw(state, "url");
			break;
		case "task":
			subtitle = (input.description as string) ?? title ?? extractFromRaw(state, "description");
			break;
		case "todowrite":
		case "todoread": {
			const todos = input?.todos as Array<{ status: string }> | undefined;
			if (todos && todos.length > 0) {
				const completed = todos.filter((t) => t.status === "completed").length;
				subtitle = `${completed}/${todos.length} completed`;
			} else {
				subtitle = title;
			}
			break;
		}
		default:
			subtitle = formatInputParams(input) ?? title;
			break;
	}

	return subtitle;
}

/** 计算差异统计 */
function computeDiffStats(oldStr: string, newStr: string): { additions: number; deletions: number } {
	const oldLines = oldStr.split("\n");
	const newLines = newStr.split("\n");
	const oldSet = new Set(oldLines);
	const newSet = new Set(newLines);

	let additions = 0;
	let deletions = 0;

	for (const line of newLines) {
		if (!oldSet.has(line)) additions++;
	}
	for (const line of oldLines) {
		if (!newSet.has(line)) deletions++;
	}

	return { additions, deletions };
}

// ============================================================================
// Tool-Specific Content Renderers
// ============================================================================

/** 错误内容 */
function ErrorContent({ error }: { error: string }) {
	return (
		<div className="flex items-start gap-2 rounded bg-red-500/5 mx-3.5 my-2.5 px-2 py-1.5 text-xs text-red-400">
			<AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
			<pre className="max-h-32 overflow-auto font-mono">
				<code>{error.length > 500 ? `${error.slice(0, 500)}...` : error}</code>
			</pre>
		</div>
	);
}

/** Bash 工具内容 */
function BashContent({ part }: { part: ToolPartType }) {
	const command = part.state.input?.command as string | undefined;
	const output = part.state.status === "completed" ? part.state.output : undefined;
	const error = part.state.status === "failed" ? part.state.error : undefined;
	const isStreaming = part.state.status === "running";

	const displayOutput = useMemo(() => {
		if (error) return error;
		if (!output) return "";
		let cleaned = String(output);
		if (command) {
			const prefix = `$ ${command}`;
			if (cleaned.startsWith(prefix)) {
				cleaned = cleaned.slice(prefix.length).replace(/^\r?\n/, "");
			}
		}
		return truncateOutput(cleaned);
	}, [output, error, command]);

	if (displayOutput || isStreaming) {
		return (
			<div className="space-y-1.5">
				{command && (
					<div className="px-3.5 pt-2.5">
						<div className="text-xs text-muted-foreground mb-1">命令</div>
						<pre className="text-xs bg-muted/50 rounded-lg p-3 overflow-x-auto">
							<code className="text-green-600 dark:text-green-400">$ {command}</code>
						</pre>
					</div>
				)}
				<Terminal
					output={displayOutput || "执行中..."}
					isStreaming={isStreaming}
					className={cn(
						"max-h-64 border-0 shadow-none rounded-none text-[11px]",
						error && "border border-red-500/20",
					)}
				>
					<TerminalHeader className="py-1.5 px-3">
						<TerminalTitle className="text-[11px]">输出</TerminalTitle>
						<TerminalCopyButton className="size-6" />
					</TerminalHeader>
					<TerminalContent className="max-h-48 p-3 text-[11px] leading-relaxed" />
				</Terminal>
			</div>
		);
	}

	if (command) {
		return (
			<div className="px-3.5 py-2.5">
				<pre className="text-xs bg-muted/50 rounded-lg p-3 overflow-x-auto">
					<code className="text-green-600 dark:text-green-400">$ {command}</code>
				</pre>
			</div>
		);
	}

	return null;
}

/** 读取文件工具内容 */
function ReadContent({ part }: { part: ToolPartType }) {
	const filePath = (part.state.input?.filePath as string) ?? (part.state.input?.path as string);
	const limit = part.state.input?.limit as number | undefined;
	const offset = part.state.input?.offset as number | undefined;
	const output = part.state.status === "completed" ? part.state.output : undefined;
	const error = part.state.status === "failed" ? part.state.error : undefined;

	if (error) return <ErrorContent error={error} />;
	if (!output) return null;

	// 检测文件类型
	const language = detectLanguage(filePath);

	// 解析 output，提取 content 标签内的内容
	const outputStr = String(output);
	let displayContent = outputStr;

	// 尝试从 output 中提取 <content> 标签内的内容
	const contentMatch = outputStr.match(/<content>([\s\S]*?)<\/content>/);
	if (contentMatch && contentMatch[1]) {
		displayContent = contentMatch[1].trim();
	}

	return (
		<div className="space-y-0">
			{/* 结构化属性显示 - 标签-值表格形式 */}
			<div className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 px-3.5 py-2.5 border-b border-border/50 text-xs">
				{filePath && (
					<>
						<span className="text-muted-foreground">path</span>
						<span className="font-mono text-foreground break-all">{filePath}</span>
					</>
				)}
				<>
					<span className="text-muted-foreground">type</span>
					<span className="font-mono text-foreground">{language}</span>
				</>
				{limit != null && (
					<>
						<span className="text-muted-foreground">limit</span>
						<span className="font-mono text-foreground">{limit}</span>
					</>
				)}
				{offset != null && (
					<>
						<span className="text-muted-foreground">offset</span>
						<span className="font-mono text-foreground">{offset}</span>
					</>
				)}
			</div>
			{/* 内容区域 - 保持代码块样式，无行号 */}
			<CodeBlock
				code={displayContent}
				language={language as any}
				showLineNumbers={false}
				className="max-h-[600px] border-0 shadow-none rounded-none text-[11px]"
			>
				<CodeBlockContent code={displayContent} language={language as any} showLineNumbers={false} />
			</CodeBlock>
		</div>
	);
}

/** 编辑文件工具内容 */
function EditContent({ part }: { part: ToolPartType }) {
	const filePath = (part.state.input?.filePath as string) ?? (part.state.input?.path as string);
	const oldString = part.state.input?.oldString as string | undefined;
	const newString = part.state.input?.newString as string | undefined;
	const error = part.state.status === "failed" ? part.state.error : undefined;

	// 获取文件上下文（前后各 2 行）
	// 获取文件上下文（前后各 5 行）
	const fileContext = useFileContext(filePath, oldString, 5);

	// 构建带上下文的 diff 内容
	const diffContent = useMemo(() => {
		if (!oldString || !newString) return null;

		// 如果有上下文信息，构建带上下文的内容
		if (fileContext) {
			const oldWithContext = fileContext.contextBefore + oldString + fileContext.contextAfter;
			const newWithContext = fileContext.contextBefore + newString + fileContext.contextAfter;
			return {
				oldContent: oldWithContext,
				newContent: newWithContext,
				startLine: fileContext.startLine,
			};
		}

		// 没有上下文，直接返回原始内容
		return {
			oldContent: oldString,
			newContent: newString,
			startLine: 1,
		};
	}, [oldString, newString, fileContext]);

	if (error) return <ErrorContent error={error} />;

	// 如果有新旧字符串，显示差异
	if (diffContent) {
		const fileName = filePath?.split("/").pop() ?? "file";
		return (
			<div className="relative">
				{/* 显示起始行号提示 */}
				{fileContext && fileContext.startLine > 1 && (
					<div className="absolute top-2 right-2 z-10">
						<span className="text-[10px] text-muted-foreground bg-background/80 px-1.5 py-0.5 rounded">
							从第 {fileContext.startLine} 行开始
						</span>
					</div>
				)}
				<Diff
					mode="files"
					oldFile={{ name: fileName, content: diffContent.oldContent }}
					newFile={{ name: fileName, content: diffContent.newContent }}
					className="max-h-96 text-[11px] border-0 shadow-none rounded-none"
				>
					<DiffContent
						maxHeight={384}
						showLineNumbers
						hideFileHeader
					/>
				</Diff>
			</div>
		);
	}

	// 回退显示输出
	const output = part.state.status === "completed" ? part.state.output : undefined;
	if (output) {
		return (
			<pre className="max-h-48 overflow-auto px-3.5 py-2.5 font-mono text-[11px] text-muted-foreground">
				<code>{truncateOutput(String(output))}</code>
			</pre>
		);
	}

	return null;
}

/** 写入文件工具内容 */
function WriteContent({ part }: { part: ToolPartType }) {
	const filePath = (part.state.input?.filePath as string) ?? (part.state.input?.path as string);
	const content = part.state.input?.content as string | undefined;
	const error = part.state.status === "failed" ? part.state.error : undefined;
	const isStreaming = part.state.status === "pending" || part.state.status === "running";

	// 使用 useMemo 优化内容处理
	const displayContent = useMemo(() => {
		if (!content) return undefined;
		// 流式状态下截断显示以保持响应速度
		const maxLen = isStreaming ? 5000 : 50000;
		const str = String(content);
		if (str.length > maxLen) {
			return str.slice(0, maxLen) + `\n\n... (已截断 ${str.length - maxLen} 字符)`;
		}
		return str;
	}, [content, isStreaming]);

	if (error) return <ErrorContent error={error} />;

	const language = detectLanguage(filePath);

	// 显示写入的代码内容（带语法高亮）
	if (displayContent) {
		return (
			<div className="relative">
				{isStreaming && (
					<div className="absolute top-2 right-2 z-10">
						<span className="text-[10px] text-muted-foreground bg-background/80 px-1.5 py-0.5 rounded">
							流式写入中...
						</span>
					</div>
				)}
				<CodeBlock
					code={displayContent}
					language={language as any}
					showLineNumbers
					className="max-h-[600px] border-0 shadow-none rounded-none text-[11px]"
				>
					<CodeBlockContent code={displayContent} language={language as any} showLineNumbers />
				</CodeBlock>
			</div>
		);
	}

	// 回退显示输出
	const output = part.state.status === "completed" ? part.state.output : undefined;
	if (output) {
		return (
			<pre className="max-h-[600px] overflow-auto px-3.5 py-2.5 font-mono text-[11px] text-muted-foreground">
				<code>{String(output)}</code>
			</pre>
		);
	}

	return null;
}

/** 搜索工具内容 */
function SearchContent({ part }: { part: ToolPartType }) {
	const pattern = part.state.input?.pattern as string | undefined;
	const path = part.state.input?.path as string | undefined;
	const output = part.state.status === "completed" ? part.state.output : undefined;

	return (
		<div className="space-y-1.5 px-3.5 py-2.5">
			<div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
				{pattern && (
					<span>
						模式: <span className="font-mono text-foreground">{pattern}</span>
					</span>
				)}
				{path && (
					<span>
						路径: <span className="font-mono text-foreground">{shortenPath(path)}</span>
					</span>
				)}
			</div>
			{output != null && (
				<pre className="max-h-48 overflow-auto rounded bg-muted/40 px-2 py-1 font-mono text-[11px] text-muted-foreground">
					<code>{truncateOutput(String(output))}</code>
				</pre>
			)}
		</div>
	);
}

/** 待办事项工具内容 */
function TodoContent({ part }: { part: ToolPartType }) {
	const todos =
		(part.state.input?.todos as Array<{ content: string; status: string }> | undefined) ?? [];

	if (todos.length === 0) return null;

	return (
		<div className="space-y-1 px-3.5 py-2.5">
			{todos.map((todo, i) => (
				<div
					key={`todo-${todo.content.slice(0, 20)}-${i}`}
					className="flex items-start gap-2 text-xs"
				>
					<span className="mt-0.5">
						{todo.status === "completed" ? (
							<CheckCircle className="size-3.5 text-green-500" />
						) : todo.status === "in_progress" ? (
							<Loader2 className="size-3.5 animate-spin text-blue-400" />
						) : todo.status === "cancelled" ? (
							<CheckSquare className="size-3.5 text-muted-foreground/40" />
						) : (
							<span className="inline-block size-3.5 rounded-sm border border-border" />
						)}
					</span>
					<span
						className={cn(
							todo.status === "completed"
								? "text-muted-foreground line-through"
								: todo.status === "cancelled"
									? "text-muted-foreground/50 line-through"
									: todo.status === "in_progress"
										? "text-foreground"
										: "text-foreground/80",
						)}
					>
						{todo.content}
					</span>
				</div>
			))}
		</div>
	);
}

/** 通用工具内容 */
function GenericContent({ part }: { part: ToolPartType }) {
	const output = part.state.status === "completed" ? part.state.output : undefined;
	const error = part.state.status === "failed" ? part.state.error : undefined;

	return (
		<div>
			{output != null && (
				<div className="px-3.5 py-2.5">
					<pre className="text-xs bg-muted/30 rounded-lg p-3 overflow-x-auto max-h-48 overflow-y-auto">
						<code>{truncateOutput(String(output))}</code>
					</pre>
				</div>
			)}
			{error && <ErrorContent error={error} />}
		</div>
	);
}

// ============================================================================
// Tool Content Resolver
// ============================================================================

function getToolContent(
	part: ToolPartType,
	onAnswer?: (toolCallId: string, answers: string[][]) => void
): React.ReactElement | null {
	const error = part.state.status === "failed" ? part.state.error : undefined;

	// 错误处理
	if (error && part.tool !== "bash" && part.tool !== "edit" && part.tool !== "write" && part.tool !== "read") {
		return <ErrorContent error={error} />;
	}

	switch (part.tool) {
		case "bash":
			return <BashContent part={part} />;
		case "edit":
			return <EditContent part={part} />;
		case "write":
			return <WriteContent part={part} />;
		case "read":
			return <ReadContent part={part} />;
		case "glob":
		case "grep":
		case "list":
			return <SearchContent part={part} />;
		case "todowrite":
		case "todoread":
			return <TodoContent part={part} />;
		default:
			return <GenericContent part={part} />;
	}
}

// ============================================================================
// Main Component
// ============================================================================

/**
 * 自定义比较函数 - 用于 React.memo
 * 只有当有意义的变化时才重新渲染
 *
 * 参照 palot 的 areToolPartsEqual 函数
 */
function areToolPartsEqual(prevProps: ToolPartProps, nextProps: ToolPartProps): boolean {
	const prevPart = prevProps.part;
	const nextPart = nextProps.part;

	// 引用相同，无需重新渲染
	if (prevPart === nextPart) return true;

	// ID 不同，需要重新渲染
	if (prevPart.id !== nextPart.id) return false;

	// 状态不同，需要重新渲染
	if (prevPart.state.status !== nextPart.state.status) return false;

	// messageStatus 变化，需要重新渲染
	if (prevProps.messageStatus !== nextProps.messageStatus) return false;

	const prevState = prevPart.state;
	const nextState = nextPart.state;

	// 在 pending 状态下，比较 raw 字段长度（用于流式参数更新）
	if (prevState.status === "pending" && nextState.status === "pending") {
		const prevRaw = prevState.raw ?? "";
		const nextRaw = nextState.raw ?? "";
		if (prevRaw.length !== nextRaw.length) return false;

		// 对于 write/edit 工具，还需要比较 content 长度
		if (prevPart.tool === "write" || prevPart.tool === "edit") {
			const prevContent = prevState.input?.content as string | undefined;
			const nextContent = nextState.input?.content as string | undefined;
			// 使用阈值比较，避免每个字符变化都触发渲染
			const prevLen = prevContent?.length ?? 0;
			const nextLen = nextContent?.length ?? 0;
			// 每 100 字符变化才触发渲染，减少重渲染频率
			if (Math.abs(prevLen - nextLen) >= 100) return false;
		}
	}

	// 在 running 状态下，比较 metadata.output 长度（用于流式输出）
	if (prevState.status === "running" && nextState.status === "running") {
		// 对于 bash 工具，检查 metadata 中的流式输出
		if (prevPart.tool === "bash") {
			const prevOutput = (prevState as any).metadata?.output as string | undefined;
			const nextOutput = (nextState as any).metadata?.output as string | undefined;
			if ((prevOutput?.length ?? 0) !== (nextOutput?.length ?? 0)) return false;
		}

		// 对于 write/edit 工具，比较 content 长度（使用阈值）
		if (prevPart.tool === "write" || prevPart.tool === "edit") {
			const prevContent = prevState.input?.content as string | undefined;
			const nextContent = nextState.input?.content as string | undefined;
			const prevLen = prevContent?.length ?? 0;
			const nextLen = nextContent?.length ?? 0;
			// 每 100 字符变化才触发渲染
			if (Math.abs(prevLen - nextLen) >= 100) return false;
		}
	}

	// 在 completed 状态下，比较 output 长度和结束时间
	if (prevState.status === "completed" && nextState.status === "completed") {
		const prevOutput = prevState.output;
		const nextOutput = nextState.output;
		if (typeof prevOutput === "string" && typeof nextOutput === "string") {
			if (prevOutput.length !== nextOutput.length) return false;
		}
		if (prevState.time?.end !== nextState.time?.end) return false;
	}

	// 在 failed 状态下，比较错误信息
	if (prevState.status === "failed" && nextState.status === "failed") {
		if (prevState.error !== nextState.error) return false;
	}

	// 对于 edit 工具，比较 oldString 和 newString
	if (prevPart.tool === "edit" && nextPart.tool === "edit") {
		const prevOld = prevState.input?.oldString as string | undefined;
		const nextOld = nextState.input?.oldString as string | undefined;
		const prevNew = prevState.input?.newString as string | undefined;
		const nextNew = nextState.input?.newString as string | undefined;
		if (prevOld !== nextOld || prevNew !== nextNew) return false;
	}

	// 回调函数引用比较（通常不会变化）
	if (prevProps.onAnswerQuestion !== nextProps.onAnswerQuestion) return false;

	return true;
}

const ToolPartComponent: React.FC<ToolPartProps> = ({ part, onAnswerQuestion, messageStatus, onDelete }) => {
	// Question 工具现在在输入区域显示，不在这里渲染 ToolCard
	if (part.tool === "question") {
		return null;
	}

	// Agent 工具使用 SubAgentCard 渲染
	if (part.tool === "task") {
		console.log("[ToolPart] 🤖 渲染 SubAgentCard:", {
			partId: part.id,
			callID: part.callID,
			status: part.state?.status,
			messageStatus,
		});
		return <SubAgentCard part={part} />;
	}

	// 判断是否是待办事项工具
	const isTodoTool = part.tool === "todowrite" || part.tool === "todoread";

	// 判断会话是否正在进行中
	const isSessionActive = messageStatus === 'streaming' || messageStatus === 'pending';

	// 待办事项工具：始终默认折叠，因为实时的进度由 SessionTaskList 面板显示
	// 其他工具：状态为 completed 或 failed 时展开
	const [expanded, setExpanded] = useState(() => {
		if (isTodoTool) {
			// 待办事项工具始终默认折叠（作为历史记录）
			return false;
		}
		return part.state.status === "completed" || part.state.status === "failed";
	});

	const { icon: Icon, title } = getToolInfo(part.tool);
	const subtitle = getToolSubtitle(part);
	const status = part.state.status;
	const category = getToolCategory(part.tool);

	// 获取工具执行时间（running/pending 状态下实时更新）
	const elapsedTime = useToolElapsedTime(part);

	// 只有失败状态强制展开
	const shouldForceOpen = status === "failed";
	const shouldExpand = expanded || shouldForceOpen;

	// 计算差异统计（用于 edit 工具）
	const diffStats = useMemo(() => {
		if (part.tool !== "edit") return undefined;
		const oldString = part.state.input?.oldString as string | undefined;
		const newString = part.state.input?.newString as string | undefined;
		if (oldString == null || newString == null) return undefined;
		return computeDiffStats(oldString, newString);
	}, [part.tool, part.state.input?.oldString, part.state.input?.newString]);

	// 构建尾部元素
	const trailingElement = useMemo(() => {
		// 当消息已停止且工具仍在执行时，显示停止图标
		if (messageStatus === 'stopped' && (status === "running" || status === "pending")) {
			return (
				<span className="flex items-center gap-1.5">
					<Square className="w-3 h-3 text-muted-foreground/60" />
				</span>
			);
		}

		if (status === "running" || status === "pending") {
			return (
				<span className="flex items-center gap-1.5 text-xs text-muted-foreground">
					<Loader2 className="w-3 h-3 animate-spin text-muted-foreground/40" />
					{elapsedTime && <span>{elapsedTime}</span>}
				</span>
			);
		}

		// 显示差异统计
		if (diffStats) {
			return (
				<span className="flex items-center gap-1.5 text-[11px]">
					<span className="flex items-center gap-0.5 text-green-500">
						<Plus className="w-2.5 h-2.5" />
						{diffStats.additions}
					</span>
					<span className="flex items-center gap-0.5 text-red-500">
						<Minus className="w-2.5 h-2.5" />
						{diffStats.deletions}
					</span>
				</span>
			);
		}

		return undefined;
	}, [status, diffStats, messageStatus, elapsedTime]);

	// 处理问题回答
	const handleAnswer = useCallback(
		(toolCallId: string, answers: string[][]) => {
			onAnswerQuestion?.(toolCallId, answers);
		},
		[onAnswerQuestion]
	);

	// 判断是否有内容可展开
	const hasContent = useMemo(() => {
		if (part.tool === "write") {
			return !!(part.state.input?.content as string | undefined);
		}
		if (part.tool === "edit") {
			const oldString = part.state.input?.oldString as string | undefined;
			const newString = part.state.input?.newString as string | undefined;
			return oldString != null && newString != null;
		}
		if (part.state.status === "completed" && part.state.output) return true;
		if (part.state.status === "failed") return true;
		if (part.tool === "bash") return true;
		return false;
	}, [part]);


	// 是否可以删除（已完成或失败状态）
	const canDelete = onDelete && (status === "completed" || status === "failed");

	return (
		<div className="group/tool relative">
			<ToolCard
				icon={<Icon className="size-3.5" />}
				title={title}
				subtitle={subtitle}
				trailing={trailingElement}
				category={category}
				defaultOpen={shouldExpand}
				forceOpen={shouldForceOpen}
				hasContent={hasContent}
				status={status}
			>
				{hasContent && getToolContent(part, handleAnswer)}
			</ToolCard>
			{/* 删除按钮 */}
			{canDelete && (
				<button
					onClick={(e) => {
						e.stopPropagation();
						onDelete();
					}}
					className="absolute -right-1 -top-1 z-10 flex size-5 items-center justify-center rounded-full bg-muted text-muted-foreground opacity-0 shadow-sm transition-opacity hover:bg-destructive hover:text-destructive-foreground group-hover/tool:opacity-100"
					title="删除此工具调用"
				>
					<Trash2 className="size-2.5" />
				</button>
			)}
		</div>
	);
};

/**
 * 使用 memo 包装的 ToolPart 组件
 * 自定义比较函数避免不必要的重新渲染
 */
export const ToolPart = memo(ToolPartComponent, areToolPartsEqual);

export default ToolPart;
