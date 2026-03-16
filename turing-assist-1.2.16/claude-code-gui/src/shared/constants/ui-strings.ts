/**
 * UI String Constants
 *
 * Centralized location for all UI strings including labels, placeholders,
 * tooltips, modal titles, and error messages. This improves maintainability
 * and enables potential future internationalization.
 *
 * @module shared/constants/ui-strings
 */

// ============================================================================
// Modal Titles
// ============================================================================

export const MODAL_TITLES = {
    SETTINGS: "设置",
    SELECT_FILE: "选择文件",
    ENFORCE_MODEL: "强制模型",
    PERMISSION_REQUEST: "权限请求",
    MCP_SERVERS: "MCP 服务器",
    THINKING_INTENSITY: "思考模式强度",
    SLASH_COMMANDS: "命令和提示词片段",
    INSTALL_CLAUDE: "安装CANNBot",
    CONFIRM_ACTION: "确认操作",
    ERROR: "错误",
    ABOUT: "关于",
} as const;

// ============================================================================
// Placeholder Text
// ============================================================================

export const PLACEHOLDERS = {
    // WSL Settings
    WSL_DISTRO: "Ubuntu",
    NODE_PATH: "/usr/bin/node",
    CLAUDE_PATH: "/usr/local/bin/claude",

    // Search
    SEARCH_FILES: "搜索文件...",
    SEARCH_COMMANDS: "搜索命令和片段...",
    SEARCH_CONVERSATIONS: "搜索对话...",

    // Permissions
    DENY_REASON: "解释您拒绝此请求的原因...",
    PERMISSION_PATTERN: "例如：npm i * 或 git. status",
    COMMAND_PATTERN: "命令模式（例如：npm i *）",

    // Commands
    COMMAND_NAME: "例如：fix-bug",
    COMMAND_PROMPT: "例如：帮我修复代码中的这个 bug...",

    // MCP
    MCP_SERVER_NAME: "my-server",
    SERVER_PATH: "/path/to/server",

    // Chat
    MESSAGE_INPUT: "向CANNBot提问...",
    NEW_CONVERSATION: "新建对话",
} as const;

// ============================================================================
// UI Labels
// ============================================================================

export const UI_LABELS = {
    // Actions
    COPY: "复制",
    COPIED: "已复制",
    STOP: "停止",
    CANCEL: "取消",
    CONFIRM: "确认",
    SAVE: "保存",
    DELETE: "删除",
    CLOSE: "关闭",
    CLEAR: "清除",
    RESET: "重置",
    APPLY: "应用",
    DONE: "完成",

    // Status
    RUNNING: "运行中",
    LOADING: "加载中",
    PROCESSING: "处理中",
    CONNECTING: "连接中",
    CONNECTED: "已连接",
    DISCONNECTED: "已断开",

    // Navigation
    CHAT_HISTORY: "聊天历史",
    NO_CONVERSATIONS: "未找到对话",
    NO_RESULTS: "未找到结果",

    // Settings
    ENABLE_YOLO: "启用自动模式",
    PLAN: "计划",
    YOLO: "自动",

    // Commands
    ADD_CUSTOM_COMMAND: "添加自定义命令",
    QUICK_COMMAND: "快速命令",

    // Modals
    ALLOW: "允许",
    DENY: "拒绝",
    ALLOW_ALWAYS: "始终允许",
    DENY_ALWAYS: "始终拒绝",
} as const;

// ============================================================================
// Tooltips
// ============================================================================

export const TOOLTIPS = {
    // Clipboard
    COPY_TO_CLIPBOARD: "复制到剪贴板",
    COPY_CODE: "复制代码",

    // Actions
    CONFIRM_DELETE: "确认删除",
    DELETE_CONVERSATION: "删除对话",
    OPEN_DIFF_VIEW: "打开差异视图",
    OPEN_DIFF: "打开差异",

    // Cache
    CACHE_CREATED: "缓存已创建",
    CACHE_READ: "缓存已读取",

    // Todo
    TODO_UPDATE: "任务更新",

    // Input
    ADD_FILE: "添加文件 (@)",
    MCP_TOOLS: "MCP 工具",
    ADD_IMAGE: "添加图片",
    COMMANDS: "命令 (/)",

    // Status
    TOTAL_TOKENS: "总 Token 数",
    TOTAL_REQUESTS: "总请求数",
    SESSION_COST: "会话成本",
    STOP_PROCESSING: "停止处理 (Escape)",

    // History
    CLEAR_SEARCH: "清除搜索 (Esc)",
    CLOSE_HISTORY: "关闭历史 (Esc)",

    // Header
    NEW_SESSION: "开始新会话",
    OPEN_HISTORY: "打开对话历史",
    OPEN_SETTINGS: "打开设置",
} as const;

// ============================================================================
// Error Messages
// ============================================================================

export const ERROR_MESSAGES = {
    // Clipboard
    COPY_FAILED: "复制失败",
    COPY_COMMAND_FAILED: "复制命令失败",

    // Rendering
    JS_ERROR: "JavaScript 错误",
    RENDER_FAILED: "应用程序渲染失败",

    // File Operations
    BLOB_CONVERT_FAILED: "转换 blob 到 base64 失败",
    FILE_READER_ERROR: "FileReader 错误",
    FILE_NOT_FOUND: "文件未找到",
    FILE_TOO_LARGE: "文件过大",

    // Network
    CONNECTION_FAILED: "连接失败",
    REQUEST_TIMEOUT: "请求超时",
    NETWORK_ERROR: "网络错误",

    // Session
    SESSION_EXPIRED: "会话已过期",
    SESSION_NOT_FOUND: "会话未找到",

    // Authentication
    AUTH_REQUIRED: "需要身份验证",
    AUTH_FAILED: "身份验证失败",

    // Generic
    UNKNOWN_ERROR: "发生未知错误",
    OPERATION_FAILED: "操作失败",
} as const;

// ============================================================================
// ARIA Labels (Accessibility)
// ============================================================================

export const ARIA_LABELS = {
    CLOSE_MODAL: "关闭模态框",
    CLOSE_DIALOG: "关闭对话框",
    TOGGLE_MENU: "切换菜单",
    EXPAND_SECTION: "展开部分",
    COLLAPSE_SECTION: "折叠部分",
    NAVIGATION: "导航",
    MAIN_CONTENT: "主要内容",
    SEARCH_INPUT: "搜索输入",
    MESSAGE_LIST: "消息列表",
    SEND_MESSAGE: "发送消息",
    STOP_GENERATION: "停止生成",
} as const;

// ============================================================================
// Log Prefixes
// ============================================================================

export const LOG_PREFIXES = {
    WEBVIEW: "[Webview]",
    USE_VSCODE: "[useVSCode]",
    USE_MESSAGES: "[useMessages]",
    CHAT_STORE: "[ChatStore]",
    SETTINGS_STORE: "[SettingsStore]",
    MCP_STORE: "[MCPStore]",
    PERMISSION_STORE: "[PermissionStore]",
} as const;

// ============================================================================
// Confirmation Messages
// ============================================================================

export const CONFIRMATION_MESSAGES = {
    DELETE_CONVERSATION: "您确定要删除此对话吗？",
    CLEAR_HISTORY: "您确定要清除所有对话历史吗？",
    RESET_SETTINGS: "您确定要将所有设置重置为默认值吗？",
    DISCONNECT_SERVER: "您确定要断开此服务器吗？",
} as const;

// ============================================================================
// Success Messages
// ============================================================================

export const SUCCESS_MESSAGES = {
    COPIED: "已复制到剪贴板",
    SAVED: "设置已成功保存",
    DELETED: "删除成功",
    CONNECTED: "连接成功",
} as const;
