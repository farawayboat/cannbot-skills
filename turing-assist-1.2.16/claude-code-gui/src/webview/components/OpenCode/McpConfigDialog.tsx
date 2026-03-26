/**
 * OpenCode MCP Configuration Dialog
 *
 * OpenCode 模式专用的 MCP 配置对话框
 * 使用独立的 `useOpenCodeMCPStore`，与 Claude Code 模式完全隔离
 * 支持从 OpenCode 配置文件 (opencode.json) 读取和保存配置
 *
 * 服务器类型：
 * - local: 本地进程 (stdio)
 * - remote: 远程服务器 (HTTP/SSE)
 *
 * @module components/OpenCode/McpConfigDialog
 */

import {
    FolderOpen,
    Globe,
    Info,
    Plus,
    Server,
    Settings,
    Terminal
} from "lucide-react";
import { memo, useCallback, useEffect, useState } from "react";
import { cn } from "../../../shared/utils/cn";
import {
    isBuiltInMCPName,
    useOpenCodeMCPStore,
    type OpenCodeMCPServerType,
    type OpenCodeMCPServerUIConfig,
} from "../../stores/opencodeMcpStore";
import { Button } from "../../ui/button";
import {
    Dialog,
    DialogClose,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "../../ui/dialog";

// ============================================================================
// Types
// ============================================================================

interface McpConfigDialogProps {
    /** 是否打开 */
    open: boolean;
    /** 关闭回调 */
    onClose: () => void;
    /** 编辑的服务器 ID（可选，不传则为新增模式） */
    serverId?: string;
}

/** 保存位置类型 */
type ConfigTarget = "global" | "project";

interface FormData {
    name: string;
    type: OpenCodeMCPServerType;
    command: string;
    args: string;
    env: string;
    cwd: string;
    url: string;
    headers: string;
    enabled: boolean;
    description: string;
    icon: string;
    target: ConfigTarget;
}

const initialFormData: FormData = {
    name: "",
    type: "local",
    command: "",
    args: "",
    env: "",
    cwd: "",
    url: "",
    headers: "",
    enabled: true,
    description: "",
    icon: "",
    target: "global",
};

// ============================================================================
// Helpers
// ============================================================================

/**
 * 解析环境变量字符串为对象
 */
function parseEnvString(envStr: string): Record<string, string> | undefined {
    if (!envStr.trim()) return undefined;
    const env: Record<string, string> = {};
    const lines = envStr.split("\n");
    for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith("#")) continue;
        const eqIndex = trimmed.indexOf("=");
        if (eqIndex > 0) {
            const key = trimmed.slice(0, eqIndex).trim();
            const value = trimmed.slice(eqIndex + 1).trim();
            if (key) {
                env[key] = value;
            }
        }
    }
    return Object.keys(env).length > 0 ? env : undefined;
}

/**
 * 解析 headers 字符串为对象
 */
function parseHeadersString(headersStr: string): Record<string, string> | undefined {
    if (!headersStr.trim()) return undefined;
    try {
        const parsed = JSON.parse(headersStr);
        if (typeof parsed === "object" && parsed !== null) {
            return parsed;
        }
    } catch {
        // 如果不是 JSON，尝试按行解析
        return parseEnvString(headersStr);
    }
    return undefined;
}

/**
 * 解析参数字符串为数组
 */
function parseArgsString(argsStr: string): string[] | undefined {
    if (!argsStr.trim()) return undefined;
    // 简单按空格分割，支持引号
    const args: string[] = [];
    let current = "";
    let inQuote = false;
    let quoteChar = "";

    for (let i = 0; i < argsStr.length; i++) {
        const char = argsStr[i];
        if ((char === '"' || char === "'") && !inQuote) {
            inQuote = true;
            quoteChar = char;
        } else if (char === quoteChar && inQuote) {
            inQuote = false;
            quoteChar = "";
        } else if (char === " " && !inQuote) {
            if (current) {
                args.push(current);
                current = "";
            }
        } else {
            current += char;
        }
    }
    if (current) {
        args.push(current);
    }

    return args.length > 0 ? args : undefined;
}

/**
 * 将对象转换为环境变量字符串
 */
function envToString(env?: Record<string, string>): string {
    if (!env) return "";
    return Object.entries(env)
        .map(([k, v]) => `${k}=${v}`)
        .join("\n");
}

/**
 * 将对象转换为 headers 字符串
 */
function headersToString(headers?: Record<string, string>): string {
    if (!headers) return "";
    return JSON.stringify(headers, null, 2);
}

/**
 * 将数组转换为参数字符串
 */
function argsToString(args?: string[]): string {
    if (!args || args.length === 0) return "";
    return args.map((a) => (a.includes(" ") ? `"${a}"` : a)).join(" ");
}

// ============================================================================
// McpConfigDialog Component
// ============================================================================

export const McpConfigDialog = memo(function McpConfigDialog({
    open,
    onClose,
    serverId,
}: McpConfigDialogProps) {
    const servers = useOpenCodeMCPStore((state) => state.servers);
    const addServer = useOpenCodeMCPStore((state) => state.addServer);
    const updateServer = useOpenCodeMCPStore((state) => state.updateServer);

    const isEditing = !!serverId;
    const existingServer = servers.find((s) => s.config.id === serverId)?.config;

    // 检测是否为内置 MCP（编辑模式下）
    const isBuiltIn = isEditing && (existingServer?.isBuiltIn || isBuiltInMCPName(serverId || ""));

    const [formData, setFormData] = useState<FormData>(initialFormData);
    const [errors, setErrors] = useState<Record<string, string>>({});

    // 当编辑现有服务器时，填充表单
    useEffect(() => {
        if (open) {
            if (existingServer) {
                setFormData({
                    name: existingServer.name || "",
                    type: existingServer.type || "local",
                    command: existingServer.command || "",
                    args: argsToString(existingServer.args),
                    env: envToString(existingServer.env),
                    cwd: existingServer.cwd || "",
                    url: existingServer.url || "",
                    headers: headersToString(existingServer.headers),
                    enabled: existingServer.enabled ?? true,
                    description: existingServer.description || "",
                    icon: existingServer.icon || "",
                    target: (existingServer.source as ConfigTarget) || "global",
                });
            } else {
                setFormData(initialFormData);
            }
            setErrors({});
        }
    }, [open, existingServer]);

    const updateField = useCallback(<K extends keyof FormData>(
        field: K,
        value: FormData[K]
    ) => {
        setFormData((prev) => ({ ...prev, [field]: value }));
        // 清除该字段的错误
        setErrors((prev) => {
            const next = { ...prev };
            delete next[field];
            return next;
        });
    }, []);

    const validate = useCallback((): boolean => {
        const newErrors: Record<string, string> = {};

        if (!formData.name.trim()) {
            newErrors.name = "名称不能为空";
        }

        if (formData.type === "local") {
            if (!formData.command.trim()) {
                newErrors.command = "命令不能为空";
            }
        } else {
            if (!formData.url.trim()) {
                newErrors.url = "URL 不能为空";
            }
            try {
                new URL(formData.url);
            } catch {
                newErrors.url = "URL 格式无效";
            }
        }

        setErrors(newErrors);
        return Object.keys(newErrors).length === 0;
    }, [formData]);

    const handleSave = useCallback(() => {
        // 对于内置 MCP，只需要更新 enabled 状态
        if (isBuiltIn) {
            // 更新本地 store
            if (serverId) {
                updateServer(serverId, { enabled: formData.enabled });
            }

            // 同步到后端 - 只发送 enabled 状态
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.updateMcpServer",
                    name: serverId,
                    config: {
                        type: formData.type,
                        enabled: formData.enabled,
                    },
                    target: "global",  // 内置 MCP 的状态保存到全局
                });
            }

            onClose();
            return;
        }

        if (!validate()) return;

        // 使用服务器名作为 ID，确保与后端配置一致
        // 这样 importFromConfig 可以正确更新现有服务器，而不是创建重复
        const serverName = formData.name.trim();
        const config: OpenCodeMCPServerUIConfig = {
            id: serverId || serverName,  // 使用服务器名作为 ID
            name: serverName,
            type: formData.type,
            enabled: formData.enabled,
            description: formData.description.trim() || undefined,
            icon: formData.icon.trim() || undefined,
            source: isEditing ? existingServer?.source : formData.target,
        };

        if (formData.type === "local") {
            config.command = formData.command.trim();
            config.args = parseArgsString(formData.args);
            config.env = parseEnvString(formData.env);
            config.cwd = formData.cwd.trim() || undefined;
        } else {
            config.url = formData.url.trim();
            config.headers = parseHeadersString(formData.headers);
        }

        // 保存到本地 store
        if (isEditing) {
            updateServer(serverId!, config);
        } else {
            addServer(config);
        }

        // 同步到后端
        if (typeof window !== "undefined" && (window as any).vscode) {
            // 构建后端期望的配置格式
            // 注意：后端期望 command 是数组格式，包含可执行文件和所有参数
            const backendConfig = formData.type === "local"
                ? {
                      type: "local" as const,
                      // 将 command 和 args 合并为一个数组
                      command: [
                          formData.command.trim(),
                          ...(parseArgsString(formData.args) || [])
                      ].filter(Boolean),
                      environment: parseEnvString(formData.env),
                      enabled: formData.enabled,
                  }
                : {
                      type: "remote" as const,
                      url: formData.url.trim(),
                      headers: parseHeadersString(formData.headers),
                      enabled: formData.enabled,
                  };

            // 在编辑模式下，使用现有服务器的 source 作为 target
            // 在添加模式下，使用用户选择的 target
            const target = isEditing
                ? (existingServer?.source || "global") as "global" | "project"
                : formData.target;

            // 编辑模式使用 updateMcpServer，添加模式使用 addMcp
            const messageType = isEditing ? "opencode.updateMcpServer" : "opencode.addMcp";

            (window as any).vscode.postMessage({
                type: messageType,
                name: formData.name.trim(),
                config: backendConfig,
                target,
            });
        }

        onClose();
    }, [formData, serverId, isEditing, isBuiltIn, validate, updateServer, addServer, onClose, existingServer]);

    const renderTypeFields = () => {
        if (formData.type === "local") {
            return (
                <>
                    {/* 命令 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">
                            命令 <span className="text-red-400">*</span>
                        </label>
                        <input
                            type="text"
                            value={formData.command}
                            onChange={(e) => updateField("command", e.target.value)}
                            placeholder="例如：npx"
                            disabled={isBuiltIn}
                            className={cn(
                                "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors",
                                "placeholder:text-white/30",
                                isBuiltIn && "opacity-60 cursor-not-allowed",
                                errors.command
                                    ? "border-red-500/50 focus:border-red-500"
                                    : "border-white/10 focus:border-orange-500/50"
                            )}
                        />
                        {errors.command && (
                            <p className="text-xs text-red-400">{errors.command}</p>
                        )}
                    </div>

                    {/* 参数 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">参数</label>
                        <input
                            type="text"
                            value={formData.args}
                            onChange={(e) => updateField("args", e.target.value)}
                            placeholder="例如：-y @modelcontextprotocol/server-everything"
                            disabled={isBuiltIn}
                            className={cn(
                                "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30",
                                isBuiltIn && "opacity-60 cursor-not-allowed border-white/10"
                            )}
                        />
                        <p className="text-xs text-white/40">空格分隔，支持引号包裹</p>
                    </div>

                    {/* 环境变量 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">环境变量</label>
                        <textarea
                            value={formData.env}
                            onChange={(e) => updateField("env", e.target.value)}
                            placeholder={"KEY=value\nANOTHER_KEY=value"}
                            rows={3}
                            disabled={isBuiltIn}
                            className={cn(
                                "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30 font-mono",
                                isBuiltIn && "opacity-60 cursor-not-allowed border-white/10"
                            )}
                        />
                    </div>

                    {/* 工作目录 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">工作目录</label>
                        <input
                            type="text"
                            value={formData.cwd}
                            onChange={(e) => updateField("cwd", e.target.value)}
                            placeholder="可选"
                            disabled={isBuiltIn}
                            className={cn(
                                "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30",
                                isBuiltIn && "opacity-60 cursor-not-allowed border-white/10"
                            )}
                        />
                    </div>
                </>
            );
        }

        // HTTP / SSE 类型
        return (
            <>
                {/* URL */}
                <div className="space-y-1.5">
                    <label className="text-xs font-medium text-white/70">
                        URL <span className="text-red-400">*</span>
                    </label>
                    <input
                        type="text"
                        value={formData.url}
                        onChange={(e) => updateField("url", e.target.value)}
                        placeholder="https://mcp.example.com/sse"
                        disabled={isBuiltIn}
                        className={cn(
                            "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors",
                            "placeholder:text-white/30",
                            isBuiltIn && "opacity-60 cursor-not-allowed",
                            errors.url
                                ? "border-red-500/50 focus:border-red-500"
                                : "border-white/10 focus:border-orange-500/50"
                        )}
                    />
                    {errors.url && <p className="text-xs text-red-400">{errors.url}</p>}
                </div>

                {/* Headers */}
                <div className="space-y-1.5">
                    <label className="text-xs font-medium text-white/70">请求头</label>
                    <textarea
                        value={formData.headers}
                        onChange={(e) => updateField("headers", e.target.value)}
                        placeholder={'{"Authorization": "Bearer token"}'}
                        rows={3}
                        disabled={isBuiltIn}
                        className={cn(
                            "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30 font-mono",
                            isBuiltIn && "opacity-60 cursor-not-allowed border-white/10"
                        )}
                    />
                    <p className="text-xs text-white/40">JSON 格式或 KEY=value 格式</p>
                </div>
            </>
        );
    };

    return (
        <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="flex items-center gap-2">
                        <Server className="size-4 text-purple-400" />
                        {isBuiltIn ? "查看内置 MCP 服务器" : isEditing ? "编辑 MCP 服务器" : "添加 MCP 服务器"}
                    </DialogTitle>
                    <DialogDescription>
                        {isBuiltIn
                            ? "内置 MCP 服务器不可修改核心配置，只能启用/禁用"
                            : "配置 MCP (Model Context Protocol) 服务器以扩展 AI 能力"}
                    </DialogDescription>
                </DialogHeader>

                <div className="space-y-4 py-4">
                    {/* 名称 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">
                            名称 <span className="text-red-400">*</span>
                        </label>
                        <div className="flex items-center gap-2">
                            <input
                                type="text"
                                value={formData.name}
                                onChange={(e) => updateField("name", e.target.value)}
                                placeholder="我的 MCP 服务器"
                                disabled={isBuiltIn}
                                className={cn(
                                    "w-full rounded-md border bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors",
                                    "placeholder:text-white/30",
                                    isBuiltIn && "opacity-60 cursor-not-allowed",
                                    errors.name
                                        ? "border-red-500/50 focus:border-red-500"
                                        : "border-white/10 focus:border-orange-500/50"
                                )}
                            />
                            {isBuiltIn && (
                                <span className="text-xs bg-blue-500/20 text-blue-400 px-2 py-1 rounded whitespace-nowrap">
                                    内置
                                </span>
                            )}
                        </div>
                        {errors.name && <p className="text-xs text-red-400">{errors.name}</p>}
                    </div>

                    {/* 服务器类型 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">服务器类型</label>
                        <div className="flex gap-2">
                            {[
                                { value: "local", label: "本地", icon: Terminal },
                                { value: "remote", label: "远程", icon: Globe },
                            ].map(({ value, label, icon: Icon }) => (
                                <button
                                    key={value}
                                    type="button"
                                    onClick={() => !isBuiltIn && updateField("type", value as OpenCodeMCPServerType)}
                                    disabled={isBuiltIn}
                                    className={cn(
                                        "flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-md border text-sm transition-colors",
                                        formData.type === value
                                            ? "border-orange-500/50 bg-orange-500/10 text-orange-400"
                                            : "border-white/10 bg-white/5 text-white/70 hover:bg-white/10",
                                        isBuiltIn && "opacity-60 cursor-not-allowed"
                                    )}
                                >
                                    <Icon className="size-3.5" />
                                    {label}
                                </button>
                            ))}
                        </div>
                    </div>

                    {/* 类型特定字段 */}
                    {renderTypeFields()}

                    {/* 描述 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">描述</label>
                        <input
                            type="text"
                            value={formData.description}
                            onChange={(e) => updateField("description", e.target.value)}
                            placeholder="可选的服务器描述"
                            className="w-full rounded-md border border-white/10 bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30 focus:border-orange-500/50"
                        />
                    </div>

                    {/* 图标 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">图标</label>
                        <div className="flex gap-2">
                            <input
                                type="text"
                                value={formData.icon}
                                onChange={(e) => updateField("icon", e.target.value)}
                                placeholder="emoji 或 URL"
                                className="flex-1 rounded-md border border-white/10 bg-white/5 px-3 py-2 text-sm text-white/90 outline-none transition-colors placeholder:text-white/30 focus:border-orange-500/50"
                            />
                            {formData.icon && (
                                <div className="flex items-center justify-center size-9 rounded-md bg-white/5 text-lg">
                                    {formData.icon.length <= 2 ? (
                                        formData.icon
                                    ) : (
                                        <img
                                            src={formData.icon}
                                            alt="icon"
                                            className="size-5 rounded"
                                        />
                                    )}
                                </div>
                            )}
                        </div>
                    </div>

                    {/* 配置来源 / 保存位置 */}
                    <div className="space-y-1.5">
                        <label className="text-xs font-medium text-white/70">
                            {isEditing ? "配置来源" : "保存位置"}
                        </label>
                        {isEditing ? (
                            // 编辑模式：显示当前配置来源（只读）
                            <div className="flex gap-2">
                                {[
                                    {
                                        value: "global" as ConfigTarget,
                                        label: "全局配置",
                                        icon: Settings,
                                        desc: "所有项目可用",
                                    },
                                    {
                                        value: "project" as ConfigTarget,
                                        label: "项目配置",
                                        icon: FolderOpen,
                                        desc: "仅当前项目",
                                    },
                                ].map(({ value, label, icon: Icon, desc }) => (
                                    <div
                                        key={value}
                                        className={cn(
                                            "flex-1 flex flex-col items-center gap-1 px-3 py-2 rounded-md border text-sm",
                                            formData.target === value
                                                ? "border-orange-500/50 bg-orange-500/10 text-orange-400"
                                                : "border-white/10 bg-white/5 text-white/30"
                                        )}
                                    >
                                        <div className="flex items-center gap-1.5">
                                            <Icon className="size-3.5" />
                                            {label}
                                        </div>
                                        <span className="text-xs text-white/50">{desc}</span>
                                    </div>
                                ))}
                            </div>
                        ) : (
                            // 新增模式：可选择保存位置
                            <div className="flex gap-2">
                                {[
                                    {
                                        value: "global" as ConfigTarget,
                                        label: "全局配置",
                                        icon: Settings,
                                        desc: "所有项目可用",
                                    },
                                    {
                                        value: "project" as ConfigTarget,
                                        label: "项目配置",
                                        icon: FolderOpen,
                                        desc: "仅当前项目",
                                    },
                                ].map(({ value, label, icon: Icon, desc }) => (
                                    <button
                                        key={value}
                                        type="button"
                                        onClick={() => updateField("target", value)}
                                        className={cn(
                                            "flex-1 flex flex-col items-center gap-1 px-3 py-2 rounded-md border text-sm transition-colors",
                                            formData.target === value
                                                ? "border-orange-500/50 bg-orange-500/10 text-orange-400"
                                                : "border-white/10 bg-white/5 text-white/70 hover:bg-white/10"
                                        )}
                                    >
                                        <div className="flex items-center gap-1.5">
                                            <Icon className="size-3.5" />
                                            {label}
                                        </div>
                                        <span className="text-xs text-white/50">{desc}</span>
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>

                    {/* 启用状态 */}
                    <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                            <Info className="size-3.5 text-white/50" />
                            <span className="text-xs text-white/70">启用此服务器</span>
                        </div>
                        <button
                            type="button"
                            onClick={() => updateField("enabled", !formData.enabled)}
                            className={cn(
                                "relative w-10 h-5 rounded-full transition-colors",
                                formData.enabled ? "bg-green-500" : "bg-white/20"
                            )}
                        >
                            <span
                                className={cn(
                                    "absolute top-0.5 left-0.5 size-4 rounded-full bg-white transition-transform",
                                    formData.enabled && "translate-x-5"
                                )}
                            />
                        </button>
                    </div>
                </div>

                <DialogFooter>
                    <div className="flex gap-2">
                        <DialogClose render={<Button variant="outline" size="sm" />}>
                            取消
                        </DialogClose>
                        <Button size="sm" onClick={handleSave}>
                            <Plus className="size-3.5 mr-1" />
                            {isEditing ? "保存" : "添加"}
                        </Button>
                    </div>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
});

export default McpConfigDialog;
