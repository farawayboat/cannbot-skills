/**
 * OpenCode Prompt Input
 *
 * 输入框组件 - 与 Chat 模式样式完全一致
 * 支持 @ 文件提及功能
 * 支持文件附件上传（图片、PDF、文档、代码文件）
 * 自动调整高度，超过最大高度显示滚动条
 *
 * @module components/OpenCode/PromptInput
 */

import { CornerDownLeft, Loader2, Square } from "lucide-react";
import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState, type ChangeEvent, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import type { OpenCodeFileAttachment, OpenCodeInputAttachment } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";
import { useFileMention } from "../../hooks/useFileMention";
import { getVSCode } from "../../hooks/useVSCode";
import { FileMentionDropdown } from "../Chat/FileMentionDropdown";
import { SlashCommandPopover, type ServerCommand, type SlashCommandPopoverHandle } from "./SlashCommandPopover";

// ============================================================================
// Types
// ============================================================================

/**
 * PromptInput 暴露的方法
 */
export interface PromptInputHandle {
    /** 聚焦到输入框 */
    focus: () => void;
    /** 从外部设置输入文本（用于 skill 选择等，非受控模式下使用） */
    setValue: (text: string) => void;
}

export interface PromptInputProps {
    /** 是否禁用 */
    disabled?: boolean;
    /** 是否禁用发送按钮（但不禁用输入框） */
    sendDisabled?: boolean;
    /** 发送消息回调 - originalContent 是用户输入的原始内容，processedContent 是处理后的内容，files 是附件 */
    onSend: (originalContent: string, processedContent: string, files?: OpenCodeFileAttachment[]) => void | Promise<void>;
    /** AI 是否正在生成回复 */
    isGenerating?: boolean;
    /** 停止生成回调 */
    onStop?: () => void;
    /** 占位符文本 */
    placeholder?: string;
    /** 输入框值（受控模式） */
    value?: string;
    /** 非受控模式下的初始值，仅在首次挂载时生效（配合 key 重新挂载使用） */
    initialValue?: string;
    /** 输入框值变化回调 */
    onValueChange?: (value: string) => void;
    /** 工具栏插槽（模型选择器等） */
    tools?: ReactNode;
    /** 容器类名 */
    className?: string;
    /** 当前模型是否支持图片 */
    supportsImages?: boolean;
    /** 当前模型是否支持 PDF */
    supportsPdf?: boolean;
    /** 当前模型是否支持文档文件 (md, txt, json 等) */
    supportsDocuments?: boolean;
    /** 当前模型是否支持代码文件 */
    supportsCode?: boolean;
    /** 打开skills选择器回调 */
    onSkillsOpen?: () => void;
    /** 打开connect对话框回调 */
    onConnectOpen?: () => void;
    /** 打开team选择器回调 */
    onTeamOpen?: () => void;
    /** 服务器命令列表 */
    serverCommands?: ServerCommand[];
    /** 当前会话 ID（用于输入历史记录） */
    sessionId?: string | null;
    /** 添加输入历史记录回调 */
    onAddInputHistory?: (input: string) => void;
    /** 获取输入历史记录回调 */
    getInputHistory?: () => string[];
}

// ============================================================================
// Constants
// ============================================================================

const KEYCODES = {
    ENTER: "Enter",
    SHIFT: "Shift",
} as const;

// 支持的文件类型
// 图片
const IMAGE_TYPES = "image/png,image/jpeg,image/gif,image/webp";
// PDF 文档
const PDF_TYPE = "application/pdf";
// 文本文档（md, txt, json, yaml, xml 等）
const TEXT_TYPES = [
    "text/markdown",
    "text/plain",
    "text/csv",
    "application/json",
    "text/yaml",
    "text/xml",
    "application/xml",
    "text/toml",
].join(",");
// 代码文件 - 使用通配符匹配扩展名
const CODE_EXTENSIONS = [".ts", ".tsx", ".js", ".jsx", ".py", ".rb", ".go", ".rs", ".java", ".c", ".cpp", ".h", ".hpp", ".cs", ".swift", ".kt", ".scala", ".php", ".sh", ".bash", ".zsh", ".sql"];

// 用于 input accept 属性的完整类型列表
const ACCEPTED_FILE_TYPES = `${IMAGE_TYPES},${PDF_TYPE},${TEXT_TYPES},.md,.txt,.json,.yaml,.yml,.toml,.xml,.ts,.tsx,.js,.jsx,.py,.rb,.go,.rs,.java,.c,.cpp,.h,.hpp,.cs,.swift,.kt,.scala,.php,.sh,.bash,.zsh,.sql,.html,.css,.scss,.less,.svg`;

// 文件类型分类
type FileCategory = "image" | "pdf" | "document" | "code" | "unknown";

/**
 * 获取文件分类
 */
function getFileCategory(file: File): FileCategory {
    // 检查图片
    if (file.type.startsWith("image/")) {
        return "image";
    }
    // 检查 PDF
    if (file.type === "application/pdf") {
        return "pdf";
    }
    // 检查文本文档
    if (["text/markdown", "text/plain", "text/csv", "application/json", "text/yaml", "text/xml", "application/xml", "text/toml"].includes(file.type)) {
        return "document";
    }
    // 通过扩展名检查代码文件
    const ext = "." + file.name.split(".").pop()?.toLowerCase();
    if (CODE_EXTENSIONS.includes(ext)) {
        return "code";
    }
    // 通过扩展名检查文档文件
    const docExtensions = [".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".xml", ".html", ".css", ".scss", ".less", ".svg"];
    if (docExtensions.includes(ext)) {
        return "document";
    }
    return "unknown";
}

// 最大文件大小 (10MB)
const MAX_FILE_SIZE = 10 * 1024 * 1024;

// 最大文件数量
const MAX_FILES = 10;

// 匹配 @ 文件路径的正则表达式
const FILE_PATH_REGEX = /@([^\s]+)/g;

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 生成唯一 ID
 */
function generateId(): string {
    return `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
}

/**
 * 从文本中提取所有 @ 文件路径
 */
function extractFilePaths(text: string): string[] {
    const paths: string[] = [];
    let match;
    while ((match = FILE_PATH_REGEX.exec(text)) !== null) {
        paths.push(match[1]);
    }
    // 重置正则表达式的 lastIndex
    FILE_PATH_REGEX.lastIndex = 0;
    return paths;
}

/**
 * 根据文件路径获取语言标识符
 */
function getLanguageFromPath(filePath: string): string {
    const ext = filePath.split('.').pop()?.toLowerCase() || '';
    const languageMap: Record<string, string> = {
        'ts': 'typescript',
        'tsx': 'tsx',
        'js': 'javascript',
        'jsx': 'jsx',
        'py': 'python',
        'rs': 'rust',
        'go': 'go',
        'java': 'java',
        'c': 'c',
        'cpp': 'cpp',
        'h': 'c',
        'hpp': 'cpp',
        'cs': 'csharp',
        'rb': 'ruby',
        'php': 'php',
        'swift': 'swift',
        'kt': 'kotlin',
        'scala': 'scala',
        'json': 'json',
        'yaml': 'yaml',
        'yml': 'yaml',
        'md': 'markdown',
        'html': 'html',
        'css': 'css',
        'scss': 'scss',
        'less': 'less',
        'sql': 'sql',
        'sh': 'bash',
        'bash': 'bash',
        'zsh': 'bash',
        'xml': 'xml',
        'toml': 'toml',
        'ini': 'ini',
        'env': 'dotenv',
    };
    return languageMap[ext] || ext;
}

/**
 * 将 File 转换为 Data URL (base64)
 */
function fileToDataUrl(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result as string);
        reader.onerror = () => reject(new Error(`读取文件失败: ${file.name}`));
        reader.readAsDataURL(file);
    });
}

/**
 * 验证文件
 */
function validateFile(file: File): { valid: boolean; error?: string; category?: FileCategory } {
    // 获取文件分类
    const category = getFileCategory(file);

    // 检查文件类型是否支持
    if (category === "unknown") {
        // 检查是否为已知扩展名
        const ext = file.name.split(".").pop()?.toLowerCase();
        const allSupportedExts = [
            "png", "jpg", "jpeg", "gif", "webp", "svg",
            "pdf",
            "md", "txt", "json", "yaml", "yml", "toml", "xml", "csv",
            "ts", "tsx", "js", "jsx", "py", "rb", "go", "rs", "java", "c", "cpp", "h", "hpp", "cs", "swift", "kt", "scala", "php", "sh", "bash", "zsh", "sql", "html", "css", "scss", "less"
        ];

        if (!ext || !allSupportedExts.includes(ext)) {
            return { valid: false, error: `不支持的文件类型: ${file.type || ext || "未知"}` };
        }
        // 通过扩展名识别为文档类型
        return { valid: true, category: "document" };
    }

    // 检查文件大小
    if (file.size > MAX_FILE_SIZE) {
        return { valid: false, error: `文件过大: ${file.name} (最大 10MB)` };
    }

    return { valid: true, category };
}

// ============================================================================
// Main Component
// ============================================================================

export const PromptInput = forwardRef<PromptInputHandle, PromptInputProps>(({
    disabled = false,
    sendDisabled = false,
    onSend,
    isGenerating = false,
    onStop,
    placeholder = "输入消息...",
    value: controlledValue,
    initialValue,
    onValueChange,
    tools,
    className,
    supportsImages = true,
    supportsPdf = true,
    supportsDocuments = true,
    supportsCode = true,
    onSkillsOpen,
    onConnectOpen,
    onTeamOpen,
    serverCommands = [],
    sessionId,
    onAddInputHistory,
    getInputHistory,
}, ref) => {
    const textareaRef = useRef<HTMLTextAreaElement>(null);
    const containerRef = useRef<HTMLDivElement>(null);
    const fileInputRef = useRef<HTMLInputElement>(null);
    const slashPopoverRef = useRef<SlashCommandPopoverHandle>(null);
    const [internalValue, setInternalValue] = useState(initialValue ?? "");
    const [isComposing, setIsComposing] = useState(false);
    const [isSending, setIsSending] = useState(false);
    const [isReadingFiles, setIsReadingFiles] = useState(false);
    const [attachments, setAttachments] = useState<OpenCodeInputAttachment[]>([]);
    const [isDraggingOver, setIsDraggingOver] = useState(false);
    const [slashOpen, setSlashOpen] = useState(false);
    const [slashQuery, setSlashQuery] = useState("");
    const vscodeApi = getVSCode();

    // 输入历史记录导航状态
    const [historyIndex, setHistoryIndex] = useState<number>(-1); // -1 表示不在导航历史
    const [savedInputBeforeNav, setSavedInputBeforeNav] = useState<string>(""); // 保存导航前的输入

    // 暴露方法给父组件
    useImperativeHandle(ref, () => ({
        focus: () => {
            textareaRef.current?.focus();
        },
        setValue: (text: string) => {
            setInternalValue(text);
            onValueChange?.(text);
        },
    }), [onValueChange]);

    // 受控/非受控模式
    const value = controlledValue !== undefined ? controlledValue : internalValue;
    const setValue = useCallback((newValue: string) => {
        if (controlledValue === undefined) {
            setInternalValue(newValue);
        }
        onValueChange?.(newValue);
    }, [controlledValue, onValueChange]);

    // 处理文本插入（用于 @ 文件提及选择后）
    const handleInsertText = useCallback((newText: string) => {
        setValue(newText);
        setTimeout(() => {
            if (textareaRef.current) {
                textareaRef.current.focus();
                textareaRef.current.setSelectionRange(newText.length, newText.length);
            }
        }, 0);
    }, [setValue]);

    // @ 文件提及功能
    const {
        isActive: isMentionActive,
        files: mentionFiles,
        isLoading: isMentionLoading,
        selectedIndex: mentionSelectedIndex,
        setSelectedIndex: setMentionSelectedIndex,
        close: closeMention,
        selectFile: selectMentionFile,
        handleFocus: handleMentionFocus,
        handleBlur: handleMentionBlur,
    } = useFileMention(value, handleInsertText);

    // 自动调整高度 - 与 Chat 模式完全一致
    useEffect(() => {
        const textarea = textareaRef.current;
        if (textarea) {
            textarea.style.height = "auto";
            textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
        }
    }, [value]);

    // 发送后重置高度
    const resetHeight = useCallback(() => {
        if (textareaRef.current) {
            textareaRef.current.style.height = "auto";
        }
    }, []);

    // ========== 附件管理 ==========

    /**
     * 添加文件到附件列表
     * 注意：在 VSCode webview 中，由于 CSP 限制，不能使用 Blob URL
     * 所以我们直接将文件转换为 Data URL (base64)
     */
    const addFiles = useCallback(async (files: FileList | File[]) => {
        const fileArray = Array.from(files);

        // 检查文件数量限制
        if (attachments.length + fileArray.length > MAX_FILES) {
            console.warn(`最多只能添加 ${MAX_FILES} 个文件`);
            fileArray.splice(MAX_FILES - attachments.length);
        }

        const newAttachments: OpenCodeInputAttachment[] = [];

        for (const file of fileArray) {
            const validation = validateFile(file);

            if (!validation.valid) {
                console.warn(validation.error);
                continue;
            }

            try {
                // 直接转换为 Data URL (base64)，避免 CSP 问题
                const dataUrl = await fileToDataUrl(file);

                newAttachments.push({
                    id: generateId(),
                    type: "file",
                    url: dataUrl, // 使用 Data URL 而不是 Blob URL
                    mediaType: file.type,
                    filename: file.name,
                    size: file.size,
                    category: validation.category,
                });
            } catch (error) {
                console.error(`转换文件失败: ${file.name}`, error);
            }
        }

        if (newAttachments.length > 0) {
            setAttachments((prev) => [...prev, ...newAttachments]);
        }
    }, [attachments.length]);

    /**
     * 删除附件
     */
    const removeAttachment = useCallback((id: string) => {
        setAttachments((prev) => prev.filter((a) => a.id !== id));
    }, []);

    /**
     * 清空所有附件
     */
    const clearAttachments = useCallback(() => {
        setAttachments([]);
    }, []);

    /**
     * 打开文件选择对话框
     */
    const openFileDialog = useCallback(() => {
        fileInputRef.current?.click();
    }, []);

    /**
     * 处理文件选择
     */
    const handleFileChange = useCallback((e: ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files.length > 0) {
            void addFiles(e.target.files);
            // 重置 input 以便可以重复选择同一文件
            e.target.value = '';
        }
    }, [addFiles]);

    // ========== 拖放处理 ==========

    const handleDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        e.stopPropagation();
        if (!disabled && !isGenerating) {
            setIsDraggingOver(true);
        }
    }, [disabled, isGenerating]);

    const handleDragLeave = useCallback((e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDraggingOver(false);
    }, []);

    const handleDrop = useCallback((e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDraggingOver(false);

        if (disabled || isGenerating) return;

        if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            void addFiles(e.dataTransfer.files);
        }
    }, [disabled, isGenerating, addFiles]);

    // ========== 粘贴处理 ==========

    const handlePaste = useCallback((e: ClipboardEvent<HTMLTextAreaElement>) => {
        const items = e.clipboardData?.items;
        if (!items) return;

        const files: File[] = [];
        for (const item of Array.from(items)) {
            if (item.kind === 'file') {
                const file = item.getAsFile();
                if (file) {
                    files.push(file);
                }
            }
        }

        if (files.length > 0) {
            e.preventDefault();
            void addFiles(files);
        }
    }, [addFiles]);

    // ========== 发送处理 ==========

    /**
     * 读取文件内容并格式化（@ 文件提及）
     */
    const readFileContents = useCallback(async (filePaths: string[]): Promise<string> => {
        return new Promise((resolve, reject) => {
            if (!vscodeApi) {
                reject(new Error("VSCode API 不可用"));
                return;
            }

            // 设置超时
            const timeout = setTimeout(() => {
                reject(new Error("读取文件超时"));
            }, 10000);

            // 监听响应
            const handleResponse = (event: MessageEvent) => {
                const message = event.data;
                if (message.type === "fileContentResponse") {
                    clearTimeout(timeout);
                    window.removeEventListener("message", handleResponse);

                    if (message.error) {
                        reject(new Error(message.error));
                        return;
                    }

                    // 格式化文件内容
                    const formattedParts: string[] = [];
                    for (const result of message.results) {
                        if (result.error) {
                            formattedParts.push(`@${result.path}\n[错误: ${result.error}]\n`);
                        } else {
                            const lang = getLanguageFromPath(result.path);
                            formattedParts.push(`@${result.path}\n\`\`\`${lang}\n${result.content}\n\`\`\`\n`);
                        }
                    }
                    resolve(formattedParts.join("\n"));
                }
            };

            window.addEventListener("message", handleResponse);

            // 发送请求
            vscodeApi.postMessage({
                type: "fileContentRequest",
                filePaths,
            });
        });
    }, [vscodeApi]);

    /**
     * 处理消息内容，解析 @ 文件路径并读取内容
     */
    const processMessageContent = useCallback(async (content: string): Promise<string> => {
        const filePaths = extractFilePaths(content);
        if (filePaths.length === 0) {
            return content;
        }

        setIsReadingFiles(true);
        try {
            const fileContents = await readFileContents(filePaths);
            // 替换消息中的 @ 文件路径为带内容的格式
            let processedContent = content;
            for (let i = 0; i < filePaths.length; i++) {
                const path = filePaths[i];
                // 只替换第一个匹配项（保持顺序）
                processedContent = processedContent.replace(
                    `@${path}`,
                    `@${path}\n\`\`\`${getLanguageFromPath(path)}\n[文件内容已附加]\n\`\`\``
                );
            }
            // 在消息末尾添加所有文件内容
            return processedContent + "\n\n---\n**文件内容:**\n\n" + fileContents;
        } catch (error) {
            console.error("读取文件失败:", error);
            // 读取失败时返回原始内容
            return content;
        } finally {
            setIsReadingFiles(false);
        }
    }, [readFileContents]);

    /**
     * 准备发送用的附件数据
     * 附件已经是 Data URL 格式，直接转换为发送格式
     */
    const prepareAttachmentsForSend = useCallback((): OpenCodeFileAttachment[] => {
        return attachments.map((attachment) => ({
            type: "file" as const,
            url: attachment.url, // 已经是 Data URL
            mediaType: attachment.mediaType,
            filename: attachment.filename,
        }));
    }, [attachments]);

    // 处理发送
    const handleSend = useCallback(async () => {
        const trimmed = value.trim();
        // 允许只发送附件不发送文本
        if ((!trimmed && attachments.length === 0) || disabled || isSending || isComposing || isReadingFiles) {
            return;
        }

        setIsSending(true);

        try {
            // 处理消息内容，读取 @ 文件
            const processedContent = await processMessageContent(trimmed || "");

            // 准备附件数据（已经是 Data URL，无需异步转换）
            const files = prepareAttachmentsForSend();

            // 传递原始内容、处理后的内容和附件
            await onSend(trimmed, processedContent, files.length > 0 ? files : undefined);

            // 保存输入到历史记录（如果有文本内容且有回调）
            if (trimmed && onAddInputHistory) {
                onAddInputHistory(trimmed);
            }

            setValue("");
            resetHeight();
            clearAttachments();

            // 重置历史导航索引
            setHistoryIndex(-1);
            setSavedInputBeforeNav("");
        } finally {
            setIsSending(false);
            // 重新聚焦
            setTimeout(() => {
                textareaRef.current?.focus();
            }, 100);
        }
    }, [value, attachments.length, disabled, isSending, isComposing, isReadingFiles, processMessageContent, prepareAttachmentsForSend, onSend, setValue, resetHeight, clearAttachments]);

    // 处理键盘事件
    const handleKeyDown = useCallback(
        (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
            // 优先处理 slash 命令选择器
            if (slashPopoverRef.current?.handleKeyDown(e)) {
                return;
            }

            // 如果 @ 文件提及下拉框打开，拦截键盘事件
            if (isMentionActive) {
                if (e.key === KEYCODES.ENTER || e.key === "Escape") {
                    e.preventDefault();
                    e.stopPropagation();
                    return;
                }
            }

            // 处理上下键导航历史记录
            if (e.key === "ArrowUp" || e.key === "ArrowDown") {
                // 只有在光标在第一行（上键）或最后一行（下键）时才触发历史导航
                const textarea = textareaRef.current;
                if (textarea) {
                    const { selectionStart, selectionEnd, value } = textarea;
                    const isAtStart = selectionStart === 0 && selectionEnd === 0;
                    const isAtEnd = selectionStart === value.length && selectionEnd === value.length;

                    // 检查光标是否在第一行或最后一行
                    const lines = value.split("\n");
                    const currentLineIndex = value.substring(0, selectionStart).split("\n").length - 1;
                    const isFirstLine = currentLineIndex === 0;
                    const isLastLine = currentLineIndex === lines.length - 1;

                    if (e.key === "ArrowUp" && isFirstLine && getInputHistory) {
                        const history = getInputHistory();
                        if (history.length > 0) {
                            e.preventDefault();
                            // 如果刚开始导航，保存当前输入
                            if (historyIndex === -1) {
                                setSavedInputBeforeNav(value);
                            }
                            // 向上导航（更早的历史）
                            const newIndex = Math.min(historyIndex + 1, history.length - 1);
                            setHistoryIndex(newIndex);
                            setValue(history[history.length - 1 - newIndex] || "");
                            return;
                        }
                    }

                    if (e.key === "ArrowDown" && isLastLine && historyIndex !== -1 && getInputHistory) {
                        e.preventDefault();
                        const history = getInputHistory();
                        // 向下导航（更新的历史）
                        const newIndex = historyIndex - 1;
                        if (newIndex === -1) {
                            // 回到当前输入
                            setHistoryIndex(-1);
                            setValue(savedInputBeforeNav);
                        } else {
                            setHistoryIndex(newIndex);
                            setValue(history[history.length - 1 - newIndex] || "");
                        }
                        return;
                    }
                }
            }

            // Enter 发送，Shift+Enter 换行
            if (e.key === KEYCODES.ENTER && !e.shiftKey && !isComposing) {
                e.preventDefault();
                void handleSend();
            }
        },
        [handleSend, isComposing, isMentionActive, historyIndex, savedInputBeforeNav, getInputHistory, setValue],
    );

    // 处理 slash 命令选择
    // 选择命令后，将命令文本插入到输入框，让用户可以添加参数
    // 命令将在按 Enter 时通过 handleSend -> handleSlashCommand 执行
    const handleSlashSelect = useCallback((command: string) => {
        setSlashOpen(false);
        // 将命令插入到输入框，添加空格让用户输入参数
        setValue(command + " ");
        // 聚焦输入框并将光标移到末尾
        setTimeout(() => {
            textareaRef.current?.focus();
            textareaRef.current?.setSelectionRange(
                textareaRef.current.value.length,
                textareaRef.current.value.length
            );
        }, 0);
    }, [setValue]);

    // 处理输入变化
    const handleChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
        const newValue = e.target.value;
        setValue(newValue);

        // 检测 slash 命令触发
        const slashMatch = newValue.match(/^\/(\S*)$/);
        if (slashMatch) {
            setSlashQuery(slashMatch[1]);
            setSlashOpen(true);
        } else {
            setSlashOpen(false);
        }
    }, [setValue]);

    // 处理组合输入（中文输入法等）
    const handleCompositionStart = useCallback(() => {
        setIsComposing(true);
    }, []);

    const handleCompositionEnd = useCallback(() => {
        setIsComposing(false);
    }, []);

    // 允许发送的条件：有文本或有附件
    const hasContent = value.trim().length > 0 || attachments.length > 0;
    const canSend = hasContent && !disabled && !sendDisabled && !isSending && !isReadingFiles;
    const showStopButton = isGenerating;

    return (
        <div
            ref={containerRef}
            className={cn(
                // 与 Chat 模式完全一致的样式
                "relative glass rounded-2xl shadow-2xl overflow-visible transition-all duration-300",
                "focus-within:shadow-[0_0_15px_rgba(255,255,255,0.1)]",
                "border-white/10 focus-within:border-white/30",
                disabled && "opacity-50 cursor-not-allowed",
                // 暂时隐藏附件功能：isDraggingOver && "ring-2 ring-orange-500/50",
                className
            )}
            // 暂时隐藏附件功能：拖放处理
            // onDragOver={handleDragOver}
            // onDragLeave={handleDragLeave}
            // onDrop={handleDrop}
        >
            {/* 隐藏的文件输入 - 暂时隐藏附件功能 */}
            {/* <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_FILE_TYPES}
                multiple
                onChange={handleFileChange}
                className="hidden"
            /> */}

            {/* 文件提及下拉框 */}
            <FileMentionDropdown
                isOpen={isMentionActive}
                onClose={closeMention}
                onSelect={selectMentionFile}
                files={mentionFiles}
                isLoading={isMentionLoading}
                selectedIndex={mentionSelectedIndex}
                onSelectedIndexChange={setMentionSelectedIndex}
            />

            {/* Slash 命令选择器 */}
            <SlashCommandPopover
                ref={slashPopoverRef}
                query={slashQuery}
                open={slashOpen}
                enabled={!disabled && !isGenerating}
                directory={null}
                serverCommands={serverCommands}
                onSelect={handleSlashSelect}
                onSkillsOpen={onSkillsOpen}
                onConnectOpen={onConnectOpen}
                onTeamOpen={onTeamOpen}
                onClose={() => setSlashOpen(false)}
            />

            {/* 附件预览区域 - 暂时隐藏附件功能 */}
            {/* {attachments.length > 0 && (
                <PromptAttachmentPreview
                    attachments={attachments}
                    onRemove={removeAttachment}
                    supportsImages={supportsImages}
                    supportsPdf={supportsPdf}
                    supportsDocuments={supportsDocuments}
                    supportsCode={supportsCode}
                    className="border-b border-white/5"
                />
            )} */}

            {/* 拖放提示 - 暂时隐藏附件功能 */}
            {/* {isDraggingOver && (
                <div className="absolute inset-0 z-10 flex items-center justify-center bg-black/50 rounded-2xl pointer-events-none">
                    <span className="text-white/80 text-sm">释放文件以添加附件</span>
                </div>
            )} */}

            {/* 输入区域 */}
            <div className="p-3">
                <textarea
                    ref={textareaRef}
                    value={value}
                    onChange={handleChange}
                    onKeyDown={handleKeyDown}
                    // 暂时隐藏附件功能：onPaste={handlePaste}
                    onCompositionStart={handleCompositionStart}
                    onCompositionEnd={handleCompositionEnd}
                    onFocus={handleMentionFocus}
                    onBlur={handleMentionBlur}
                    disabled={disabled || isSending || isReadingFiles}
                    placeholder={isReadingFiles ? "正在读取文件内容..." : placeholder}
                    className={cn(
                        // 与 Chat 模式完全一致的样式
                        "w-full bg-transparent border-none",
                        "!outline-none !focus:ring-0 !focus:outline-none",
                        "resize-none",
                        "text-white text-base placeholder-white/30",
                        "leading-relaxed",
                        "min-h-[50px] max-h-[200px]",
                        "selection:bg-orange-500/30 selection:text-white",
                        // 超过最大高度时显示滚动条
                        "overflow-y-auto",
                        "disabled:opacity-50 disabled:cursor-not-allowed",
                    )}
                    rows={1}
                />
            </div>

            {/* 工具栏 - 与 Chat 模式完全一致 */}
            <div className="flex items-start justify-between gap-1 px-2 py-1.5 bg-black/10 border-t border-white/5 rounded-b-2xl backdrop-blur-sm">
                {/* 左侧工具栏 */}
                <div className="flex flex-1 min-w-0 flex-wrap items-center gap-0.5">
                    {/* 附件按钮 - 暂时隐藏附件功能 */}
                    {/* <button
                        type="button"
                        className={cn(
                            "btn-icon",
                            (disabled || sendDisabled || isReadingFiles) && "opacity-50 cursor-not-allowed"
                        )}
                        disabled={disabled || sendDisabled || isReadingFiles}
                        title="添加附件"
                        onClick={openFileDialog}
                    >
                        {isReadingFiles ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                            <Paperclip className="w-4 h-4" />
                        )}
                    </button> */}

                    {/* 分隔符 - 仅在有 tools 时显示 */}
                    {/* {tools && (
                        <div className="w-px h-4 bg-white/10 mx-0.5" />
                    )} */}

                    {/* 工具栏插槽（模型选择器等） */}
                    {tools}
                </div>

                {/* 右侧发送/停止按钮 */}
                {showStopButton ? (
                    <button
                        type="button"
                        onClick={onStop}
                        aria-label="停止处理"
                        className="flex items-center justify-center p-2 rounded-lg transition-all duration-300 bg-red-500/20 hover:bg-red-500/30 text-red-400 border border-red-500/30 hover:scale-105 active:scale-95"
                        title="停止处理 (Escape)"
                    >
                        <Square className="w-4 h-4 fill-current" />
                    </button>
                ) : (
                    <button
                        type="button"
                        onClick={() => void handleSend()}
                        disabled={!canSend}
                        aria-label="发送消息"
                        className={cn(
                            "flex items-center justify-center p-2 rounded-lg transition-all duration-300",
                            canSend
                                ? "bg-gradient-to-br from-orange-500 to-red-600 text-white shadow-lg shadow-orange-500/30 hover:scale-110 active:scale-95 hover:shadow-orange-500/50"
                                : "opacity-50 cursor-not-allowed bg-white/5 text-white/30"
                        )}
                        title="发送 (Enter)"
                    >
                        {isSending || isReadingFiles ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                            <CornerDownLeft className="w-4 h-4" />
                        )}
                    </button>
                )}
            </div>
        </div>
    );
});

export default PromptInput;
