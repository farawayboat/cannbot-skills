/**
 * Slash 命令类型定义
 * 用于 OpenCode 模式的命令选择器功能
 */

// ============================================================================
// 命令类型
// ============================================================================

/**
 * Slash 命令来源类型
 */
export type SlashCommandSource = "client" | "server";

/**
 * 服务器命令来源类型
 */
export type ServerCommandSource = "command" | "mcp" | "skill";

/**
 * 特殊命令操作类型
 */
export type SlashCommandAction = "skills" | "fork" | "clear" | "connect" | "team";

/**
 * Slash 命令定义
 */
export interface SlashCommand {
    /** 命令名称（不含 / 前缀） */
    name: string;
    /** 命令描述 */
    description: string;
    /** 命令来源 */
    source: SlashCommandSource;
    /** 服务器命令来源（仅 server 命令） */
    serverSource?: ServerCommandSource;
    /** 键盘快捷键 */
    shortcut?: string;
    /** 特殊操作（如打开skills选择器） */
    action?: SlashCommandAction;
}

/**
 * skills定义
 */
export interface Skill {
    /** skills名称 */
    name: string;
    /** skills描述 */
    description: string;
    /** skills位置（文件路径） */
    location?: string;
    /** 是否为符号链接 */
    isSymlink?: boolean;
    /** 符号链接目标路径 */
    symlinkTarget?: string;
    /** 是否为内置 skill（从 OBS 下载，不允许编辑删除） */
    isBuiltIn?: boolean;
}

/**
 * 服务器命令定义（从 SDK 获取）
 */
export interface ServerCommand {
    /** 命令名称 */
    name: string;
    /** 命令描述 */
    description?: string;
    /** 命令来源 */
    source: "command" | "mcp" | "skill";
}

// ============================================================================
// 内置客户端命令
// ============================================================================

/**
 * 内置客户端命令列表
 * 这些命令在客户端本地处理，不需要发送到服务器
 */
export const CLIENT_COMMANDS: SlashCommand[] = [
    // 隐藏 undo 和 redo 命令入口
    // {
    //     name: "undo",
    //     description: "撤销上一个操作",
    //     source: "client",
    //     shortcut: "Ctrl+Z",
    // },
    // {
    //     name: "redo",
    //     description: "重做之前撤销的操作",
    //     source: "client",
    //     shortcut: "Ctrl+Shift+Z",
    // },
    {
        name: "compact",
        description: "压缩会话以节省上下文",
        source: "client",
    },
    {
        name: "fork",
        description: "从此处创建会话副本",
        source: "client",
        action: "fork",
    },
    {
        name: "skills",
        description: "浏览并使用skills",
        source: "client",
        action: "skills",
    },
    {
        name: "clear",
        description: "清空当前会话消息",
        source: "client",
        action: "clear",
    },
    {
        name: "connect",
        description: "连接 AI Provider 并配置认证",
        source: "client",
        action: "connect",
    },
    {
        name: "team",
        description: "选择并切换 Team",
        source: "client",
        action: "team",
    },
];

// ============================================================================
// 命令图标映射
// ============================================================================

/**
 * 获取命令图标名称
 * 用于在 UI 中显示对应的图标
 */
export function getCommandIconName(name: string): string {
    switch (name) {
        case "undo":
            return "undo-2";
        case "redo":
            return "redo-2";
        case "compact":
        case "summarize":
            return "sparkles";
        case "fork":
            return "git-fork";
        case "skills":
            return "book-open";
        case "clear":
            return "trash-2";
        case "init":
            return "settings";
        case "review":
            return "code";
        case "feedback":
            return "message-square";
        case "mcp":
            return "wrench";
        case "connect":
            return "cloud";
        case "team":
            return "users";
        default:
            return "terminal";
    }
}

// ============================================================================
// 命令解析工具
// ============================================================================

/**
 * 解析命令文本
 * @param text 输入文本（如 "/undo" 或 "/test arg1 arg2"）
 * @returns 解析结果，包含命令名称和参数
 */
export function parseCommandText(text: string): { name: string; args: string } | null {
    const trimmed = text.trim();
    if (!trimmed.startsWith("/")) {
        return null;
    }

    const spaceIndex = trimmed.indexOf(" ");
    if (spaceIndex === -1) {
        return {
            name: trimmed.slice(1),
            args: "",
        };
    }

    return {
        name: trimmed.slice(1, spaceIndex),
        args: trimmed.slice(spaceIndex + 1).trim(),
    };
}

/**
 * 检查文本是否为 slash 命令
 */
export function isSlashCommand(text: string): boolean {
    return text.trim().startsWith("/");
}

/**
 * 检查命令是否为客户端内置命令
 */
export function isClientCommand(name: string): boolean {
    return CLIENT_COMMANDS.some((cmd) => cmd.name === name.toLowerCase());
}

/**
 * 获取客户端命令定义
 */
export function getClientCommand(name: string): SlashCommand | undefined {
    return CLIENT_COMMANDS.find((cmd) => cmd.name === name.toLowerCase());
}
