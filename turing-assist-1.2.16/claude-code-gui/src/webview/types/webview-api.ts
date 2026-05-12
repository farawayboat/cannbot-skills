/**
 * VSCode Webview API Message Types
 *
 * These types define the message protocol between the VSCode extension
 * and the webview. Messages flow bidirectionally:
 * - ExtensionToWebview: Messages from the extension to the webview
 * - WebviewToExtension: Messages from the webview to the extension
 *
 * @module webview-api
 */

import { OpenCodeConnectionStatus } from "../../shared/types/session";
import type {
    AccountInfo,
    MCPServerInfo,
    PermissionDecision,
    PermissionSuggestion,
    TokenUsage,
    ToolDefinition,
    ToolInput,
} from "./claude-events";
import type { SessionInitOptions, SettingsState } from "./state";

// ============================================================================
// Extension to Webview Messages
// ============================================================================

/**
 * All message types sent from extension to webview
 */
export type ExtensionToWebviewMessageType =
    | "sessionInfo"
    | "accountInfo"
    | "output"
    | "thinking"
    | "toolUse"
    | "toolResult"
    | "updateTokens"
    | "updateTotals"
    | "compacting"
    | "compactBoundary"
    | "permissionRequest"
    | "setProcessing"
    | "loading"
    | "clearLoading"
    | "error"
    | "showInstallModal"
    | "showLoginModal"
    | "settingsUpdate"
    | "themeUpdate"
    | "restoreState"
    | "conversationList"
    | "conversationDeleted"
    | "mcpServers"
    | "usageData"
    // OpenCode messages
    | "opencode.sessionCreated"
    | "opencode.sessionStopped"
    | "opencode.connected"
    | "opencode.error"
    | "opencode.sessionStatuses"
    | "opencode.sessionMessages"
    | "opencode.sessionDeleted"
    | "opencode.sessionRenamed"
    | "opencode.sessionInfo"
    | "opencode.sessionDiff"
    | "opencode.mcpConfigLoaded"
    | "opencode.mcpStatus"
    | "opencode.mcpAdded"
    | "opencode.mcpServerDeleted"
    | "opencode.mcpBrowserOpenFailed"
    | "opencode.projectUpdated"
    | "opencode.globalDisposed"
    | "opencode.serverInstanceDisposed"
    | "opencode.filesFound"
    | "opencode.instanceDisposed"
    | "opencode.allInstancesDisposed"
    | "sessionModeChanged"
    | "claudeCliSkills"
    | "claudeCliStatus"
    // Marketplace messages
    | "marketplaceLoaded"
    | "teamDetailLoaded"
    | "skillFormLoaded"
    | "skillMeta"
    | "directoryPicked"
    | "marketplaceInvalidated"
    | "agentRestored";

/**
 * Union type of all extension to webview messages
 */
export type ExtensionToWebviewMessage =
    | SessionInfoMessage
    | AccountInfoMessage
    | OutputMessage
    | ThinkingMessage
    | ToolUseMessage
    | ToolResultMessage
    | UpdateTokensMessage
    | UpdateTotalsMessage
    | CompactingMessage
    | CompactBoundaryMessage
    | PermissionRequestMessage
    | SetProcessingMessage
    | LoadingMessage
    | ClearLoadingMessage
    | ErrorMessage
    | ShowInstallModalMessage
    | ShowLoginModalMessage
    | SettingsUpdateMessage
    | ThemeUpdateMessage
    | RestoreStateMessage
    | ConversationListMessage
    | ConversationDeletedMessage
    // OpenCode messages
    | OpenCodeSessionCreatedMessage
    | OpenCodeSessionStoppedMessage
    | OpenCodeConnectedMessage
    | OpenCodeErrorMessage
    | OpenCodeSessionStatusesMessage
    | OpenCodeSessionMessagesMessage
    | OpenCodeSessionDeletedMessage
    | OpenCodeSessionRenamedMessage
    | OpenCodeSessionInfoMessage
    | OpenCodeSessionDiffMessage
    | OpenCodeMcpConfigLoadedMessage
    | OpenCodeMcpStatusMessage
    | OpenCodeMcpAddedMessage
    | OpenCodeMcpServerDeletedMessage
    | OpenCodeFilesFoundMessage
    | OpenCodeInstanceDisposedMessage
    | OpenCodeAllInstancesDisposedMessage
    | SessionModeChangedMessage
    | ClaudeCliSkillsMessage
    | ClaudeCliStatusMessage
    // Marketplace messages
    | MarketplaceLoadedMessage
    | TeamDetailLoadedMessage
    | SkillFormLoadedMessage
    | SkillMetaMessage
    | DirectoryPickedMessage
    | MarketplaceInvalidatedMessage
    | AgentRestoredResponse;

/**
 * Base interface for extension to webview messages
 */
interface BaseExtensionMessage {
    type: ExtensionToWebviewMessageType;
}

/**
 * Session info message - sent on session init and result
 */
export interface SessionInfoMessage extends BaseExtensionMessage {
    type: "sessionInfo";
    /** Session ID */
    sessionId: string;
    /** Available tools */
    tools: ToolDefinition[];
    /** Connected MCP servers */
    mcpServers: MCPServerInfo[];
}

/**
 * Account info message - sent from control response
 */
export interface AccountInfoMessage extends BaseExtensionMessage {
    type: "accountInfo";
    /** Account information */
    account: AccountInfo;
}

/**
 * Output message - assistant text content
 */
export interface OutputMessage extends BaseExtensionMessage {
    type: "output";
    /** Text content to display */
    text: string;
    /** Whether this is the final output chunk */
    isFinal?: boolean;
}

/**
 * Thinking message - Claude's reasoning process
 */
export interface ThinkingMessage extends BaseExtensionMessage {
    type: "thinking";
    /** Thinking content */
    thinking: string;
}

/**
 * Tool use message - tool invocation by assistant
 */
export interface ToolUseMessage extends BaseExtensionMessage {
    type: "toolUse";
    /** Unique tool use ID */
    toolUseId: string;
    /** Tool name */
    toolName: string;
    /** Raw input passed to the tool */
    rawInput: ToolInput;
    /** Formatted human-readable tool info */
    toolInfo: string;
    /** File content before operation (for diff) */
    fileContentBefore?: string;
    /** Starting line number for diff context */
    startLine?: number;
    /** Array of starting lines (for MultiEdit) */
    startLines?: number[];
    /** Duration in milliseconds */
    duration?: number;
    /** Token count for this tool use */
    tokens?: number;
    /** Cache read tokens for this tool use */
    cacheReadTokens?: number;
    /** Cache creation tokens for this tool use */
    cacheCreationTokens?: number;
}

/**
 * Tool result message - result of tool execution
 */
export interface ToolResultMessage extends BaseExtensionMessage {
    type: "toolResult";
    /** ID of the tool_use this is a result for */
    toolUseId: string;
    /** Tool name (for display) */
    toolName?: string;
    /** Result content (stringified if originally object) */
    content: string;
    /** Whether the tool execution resulted in an error */
    isError: boolean;
    /** Whether this result should be hidden in UI */
    hidden: boolean;
    /** File content after operation (for diff) */
    fileContentAfter?: string;
    /** Starting line number for diff context */
    startLine?: number;
    /** Array of starting lines (for MultiEdit) */
    startLines?: number[];
    /** Duration in milliseconds */
    duration?: number;
    /** Token count for this tool result */
    tokens?: number;
    /** Cache read tokens for this tool result */
    cacheReadTokens?: number;
    /** Cache creation tokens for this tool result */
    cacheCreationTokens?: number;
}

/**
 * Update tokens message - per-message token counts
 */
export interface UpdateTokensMessage extends BaseExtensionMessage {
    type: "updateTokens";
    /** Current message token usage */
    current: TokenUsage;
    /** Cumulative token totals */
    total: {
        inputTokens: number;
        outputTokens: number;
        cacheReadTokens: number;
        cacheCreationTokens: number;
    };
}

/**
 * Update totals message - end-of-request summary
 */
export interface UpdateTotalsMessage extends BaseExtensionMessage {
    type: "updateTotals";
    /** Total cost in USD */
    totalCostUsd: number;
    /** Duration in milliseconds */
    durationMs: number;
    /** Number of conversation turns */
    numTurns: number;
    /** Session total cost in USD */
    totalCost?: number;
    /** Session total input tokens */
    totalTokensInput?: number;
    /** Session total output tokens */
    totalTokensOutput?: number;
    /** Number of requests in session */
    requestCount?: number;
}

/**
 * Compacting message - indicates compaction status
 */
export interface CompactingMessage extends BaseExtensionMessage {
    type: "compacting";
    /** Whether compaction is in progress */
    isCompacting: boolean;
}

/**
 * Compact boundary message - marks compaction event
 */
export interface CompactBoundaryMessage extends BaseExtensionMessage {
    type: "compactBoundary";
    /** What triggered the compaction */
    trigger: "auto" | "manual" | "limit";
    /** Tokens before compaction */
    preTokens: number;
}

/**
 * Permission request message - tool permission request
 */
export interface PermissionRequestMessage extends BaseExtensionMessage {
    type: "permissionRequest";
    /** Unique request ID */
    requestId: string;
    /** ID of the tool_use content block */
    toolUseId: string;
    /** Name of the tool requesting permission */
    toolName: string;
    /** Input that would be passed to the tool */
    input: ToolInput;
    /** Formatted human-readable description */
    description: string;
    /** Suggested permission actions */
    suggestions: PermissionSuggestion[];
    /** Reason for the permission decision (if auto-decided) */
    decisionReason?: string;
    /** Path that was blocked (for file operations) */
    blockedPath?: string;
}

/**
 * Set processing message - controls processing state
 */
export interface SetProcessingMessage extends BaseExtensionMessage {
    type: "setProcessing";
    /** Whether processing is in progress */
    isProcessing: boolean;
}

/**
 * Loading message - shows loading indicator
 */
export interface LoadingMessage extends BaseExtensionMessage {
    type: "loading";
    /** Loading message to display */
    message?: string;
}

/**
 * Clear loading message - hides loading indicator
 */
export interface ClearLoadingMessage extends BaseExtensionMessage {
    type: "clearLoading";
}

/**
 * Error message - displays error to user
 */
export interface ErrorMessage extends BaseExtensionMessage {
    type: "error";
    /** Error message */
    message: string;
    /** Error code */
    code?: string;
    /** Whether the error is recoverable */
    recoverable?: boolean;
}

/**
 * Show install modal message - prompts Claude installation
 */
export interface ShowInstallModalMessage extends BaseExtensionMessage {
    type: "showInstallModal";
    /** Installation instructions */
    instructions?: string;
}

/**
 * Show login modal message - prompts authentication
 */
export interface ShowLoginModalMessage extends BaseExtensionMessage {
    type: "showLoginModal";
    /** Login URL */
    loginUrl?: string;
}

/**
 * Settings update message - pushes settings to webview
 */
export interface SettingsUpdateMessage extends BaseExtensionMessage {
    type: "settingsUpdate";
    /** Updated settings */
    settings: Partial<SettingsState>;
}

/**
 * Theme update message - notifies of theme change
 */
export interface ThemeUpdateMessage extends BaseExtensionMessage {
    type: "themeUpdate";
    /** New theme mode */
    theme: "light" | "dark";
}

/**
 * Restore state message - restores webview state
 */
export interface RestoreStateMessage extends BaseExtensionMessage {
    type: "restoreState";
    /** Serialized state to restore */
    state: unknown;
}

/**
 * Conversation summary from the extension
 */
export type ConversationListItem = {
    filename: string;
    title: string;
    preview: string;
    messageCount: number;
    updatedAt: number;
    sessionId?: string;
    totalCost?: number;
    tags?: string[];
};

/**
 * Conversation list message - sends conversation summaries
 */
export interface ConversationListMessage extends BaseExtensionMessage {
    type: "conversationList";
    conversations: ConversationListItem[];
    data?: ConversationListItem[];
}

/**
 * Conversation deleted message
 */
export interface ConversationDeletedMessage extends BaseExtensionMessage {
    type: "conversationDeleted";
    filename: string;
}

// ============================================================================
// OpenCode Messages
// ============================================================================

/**
 * OpenCode session created message
 */
export interface OpenCodeSessionCreatedMessage extends BaseExtensionMessage {
    type: "opencode.sessionCreated";
    /** Session ID if successful, null if failed */
    sessionId: string | null;
    /** Working directory */
    directory: string;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session stopped message
 */
export interface OpenCodeSessionStoppedMessage extends BaseExtensionMessage {
    type: "opencode.sessionStopped";
    /** Session ID */
    sessionId: string;
}

/**
 * OpenCode connected message
 */
export interface OpenCodeConnectedMessage extends BaseExtensionMessage {
    type: "opencode.connected";
    /** Server URL */
    url: string;
}

/**
 * OpenCode error message
 */
export interface OpenCodeErrorMessage extends BaseExtensionMessage {
    type: "opencode.error";
    /** Error message */
    error: string;
}

/**
 * OpenCode session statuses message - contains status for all sessions
 */
export interface OpenCodeSessionStatusesMessage extends BaseExtensionMessage {
    type: "opencode.sessionStatuses";
    /** Status map: sessionId -> status (running/idle/retry) */
    statuses: Record<string, string>;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session messages message - contains messages for a session
 */
export interface OpenCodeSessionMessagesMessage extends BaseExtensionMessage {
    type: "opencode.sessionMessages";
    /** Session ID */
    sessionId: string;
    /** Messages array */
    messages: any[];
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session deleted message - confirmation of session deletion
 */
export interface OpenCodeSessionDeletedMessage extends BaseExtensionMessage {
    type: "opencode.sessionDeleted";
    /** Session ID that was deleted */
    sessionId: string;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session renamed message - confirmation of session rename
 */
export interface OpenCodeSessionRenamedMessage extends BaseExtensionMessage {
    type: "opencode.sessionRenamed";
    /** Session ID that was renamed */
    sessionId: string;
    /** New title */
    title: string;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session info message - contains session details
 */
export interface OpenCodeSessionInfoMessage extends BaseExtensionMessage {
    type: "opencode.sessionInfo";
    /** Session ID */
    sessionId: string;
    /** Session data */
    session?: any;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode session diff message - contains file diffs for a session
 */
export interface OpenCodeSessionDiffMessage extends BaseExtensionMessage {
    type: "opencode.sessionDiff";
    /** Session ID */
    sessionId: string;
    /** File diffs */
    diffs?: any[];
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode MCP config loaded message - sent when MCP configuration is loaded from config files
 */
export interface OpenCodeMcpConfigLoadedMessage extends BaseExtensionMessage {
    type: "opencode.mcpConfigLoaded";
    /** Config result */
    config?: {
        global?: { config: { mcp?: Record<string, any> }; path: string };
        project?: { config: { mcp?: Record<string, any> }; path: string };
        merged?: { mcp?: Record<string, any> };
    };
    /** Error message if loading failed */
    error?: string;
    /** Source of the config change */
    source?: "global" | "project";
}

/**
 * OpenCode MCP status message - sent when MCP server connection status changes
 */
export interface OpenCodeMcpStatusMessage extends BaseExtensionMessage {
    type: "opencode.mcpStatus";
    /** MCP server status by name */
    status?: Record<
        string,
        {
            status:
                | "connected"
                | "disconnected"
                | "connecting"
                | "error"
                | "disabled"
                | "ready"
                | "starting"
                | "failed";
            error?: string;
            tools?: string[];
        }
    >;
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode MCP added message - sent when MCP server is added successfully
 */
export interface OpenCodeMcpAddedMessage extends BaseExtensionMessage {
    type: "opencode.mcpAdded";
    /** Server name */
    name: string;
    /** Target config file (global or project) */
    target?: "global" | "project";
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode MCP server deleted message - sent when MCP server is deleted
 */
export interface OpenCodeMcpServerDeletedMessage extends BaseExtensionMessage {
    type: "opencode.mcpServerDeleted";
    /** Server name */
    name: string;
    /** Target config file (global or project) */
    target?: "global" | "project";
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode files found message - sent when file search completes
 */
export interface OpenCodeFilesFoundMessage extends BaseExtensionMessage {
    type: "opencode.filesFound";
    /** Search query */
    query: string;
    /** Found file paths */
    files: string[];
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode instance disposed message - sent when project instance is disposed
 */
export interface OpenCodeInstanceDisposedMessage extends BaseExtensionMessage {
    type: "opencode.instanceDisposed";
    /** Error message if failed */
    error?: string;
}

/**
 * OpenCode all instances disposed message - sent when all instances are disposed
 */
export interface OpenCodeAllInstancesDisposedMessage extends BaseExtensionMessage {
    type: "opencode.allInstancesDisposed";
    /** Error message if failed */
    error?: string;
}

/**
 * Session mode changed message
 */
export interface SessionModeChangedMessage extends BaseExtensionMessage {
    type: "sessionModeChanged";
    /** New mode */
    mode: "claude-code" | "opencode";
    /** OpenCode connection status (only present when mode is 'opencode') */
    connectionStatus?: OpenCodeConnectionStatus;
}

/**
 * Claude CLI skills message - response with available skills from Claude CLI
 */
export interface ClaudeCliSkillsMessage extends BaseExtensionMessage {
    type: "claudeCliSkills";
    /** Skills list */
    skills: Array<{ name: string; description: string }>;
    /** Error message if any */
    error?: string;
}

/**
 * Claude CLI status message - response to checkClaudeCli request
 */
export interface ClaudeCliStatusMessage extends BaseExtensionMessage {
    type: "claudeCliStatus";
    /** Whether Claude CLI is installed */
    installed: boolean;
    /** Version string if installed */
    version?: string;
    /** Error message if not installed */
    error?: string;
}

// ============================================================================
// Webview to Extension Messages
// ============================================================================

/**
 * All message types sent from webview to extension
 */
export type WebviewToExtensionMessageType =
    | "sendMessage"
    | "stopGeneration"
    | "permissionResponse"
    | "openFile"
    | "openDiff"
    | "openMarkdownPreview"
    | "openFolder"
    | "copyToClipboard"
    | "saveSettings"
    | "getSettings"
    | "startSession"
    | "endSession"
    | "clearConversation"
    | "exportConversation"
    | "login"
    | "logout"
    | "installClaude"
    | "saveState"
    | "requestState"
    | "openExternal"
    | "showInfo"
    | "showError"
    | "telemetry"
    | "getConversationList"
    | "loadConversation"
    | "deleteConversation"
    | "refreshUsage"
    | "loadMCPServers"
    | "saveMCPServer"
    | "deleteMCPServer"
    | "revertFile"
    | "questionResponse"
    | "fileMentionRequest"
    | "fileListRequest"
    | "fileContentRequest"
    | "opencode.saveConfig"
    | "opencode.testConnection"
    | "opencode.getSessionStatuses"
    | "opencode.getSessionMessages"
    | "opencode.translate"
    | "opencode.connectAndCreateSession"
    | "opencode.loadMcpConfig"
    | "opencode.addMcp"
    | "opencode.deleteMcpServer"
    | "opencode.connectMcp"
    | "opencode.disconnectMcp"
    | "opencode.findFiles"
    | "opencode.disposeInstance"
    | "opencode.disposeAllInstances"
    | "opencode.updateMcpServer"
    | "opencode.deleteMcpServer"
    | "toggleMCPServer"
    | "switchToCannbot"
    | "switchToClaudeGui"
    | "switchToOpenCode"
    | "updateProcessingContext"
    | "fetchClaudeCliSkills"
    | "checkClaudeCli"
    // Marketplace requests
    | "getMarketplace"
    | "getTeamDetail"
    | "getSkillForm"
    | "getSkillMeta"
    | "pickDirectory"
    | "validatePath"
    | "startTeam"
    | "invokeSkill"
    | "getActiveMode"
    | "getLastSession"
    | "clearLastSession"
    | "stopActiveTask"
    | "retryMarketplace"
    // V2: Agent edit/restore/open folder
    | "openTeamFolder"
    | "editAgent"
    | "restoreAgent"
    // R4.5 M3-6：切 tab / HMAC 握手
    | "getSessionHmacKey"
    | "getOpenTabsBindings"
    | "switchSession"
    | "abortSwitchSession"
    // R4.5 M4：user-allowlist 管理 + audit log
    | "listUserAllowlist"
    | "addUserAllowlistEntry"
    | "removeUserAllowlistEntry"
    | "getAuditLogs"
    | "getPinCount";

/**
 * Union type of all webview to extension messages
 */
export type WebviewToExtensionMessage =
    | SendMessageRequest
    | StopGenerationRequest
    | PermissionResponseRequest
    | QuestionResponseRequest
    | OpenFileRequest
    | OpenDiffRequest
    | OpenMarkdownPreviewRequest
    | OpenFolderRequest
    | CopyToClipboardRequest
    | SaveSettingsRequest
    | GetSettingsRequest
    | StartSessionRequest
    | EndSessionRequest
    | ClearConversationRequest
    | ExportConversationRequest
    | LoginRequest
    | LogoutRequest
    | InstallClaudeRequest
    | SaveStateRequest
    | RequestStateRequest
    | OpenExternalRequest
    | ShowInfoRequest
    | ShowErrorRequest
    | TelemetryRequest
    | GetConversationListRequest
    | LoadConversationRequest
    | DeleteConversationRequest
    | RefreshUsageRequest
    | LoadMCPServersRequest
    | SaveMCPServerRequest
    | DeleteMCPServerRequest
    | OpenCodeSaveConfigRequest
    | OpenCodeTestConnectionRequest
    | OpenCodeGetSessionStatusesRequest
    | OpenCodeGetSessionMessagesRequest
    | OpenCodeTranslateRequest
    | OpenCodeLoadMcpConfigRequest
    | OpenCodeFindFilesRequest
    | OpenCodeDisposeInstanceRequest
    | OpenCodeDisposeAllInstancesRequest
    | OpenCodeUpdateMcpServerRequest
    | OpenCodeDeleteMcpServerRequest
    | OpenCodeConnectMcpRequest
    | OpenCodeDisconnectMcpRequest
    | ToggleMCPServerRequest
    | RevertFileRequest
    | FileListRequest
    | FileMentionRequest
    | FileContentRequest
    | SwitchToCannbotRequest
    | SwitchToClaudeGuiRequest
    | SwitchToOpenCodeRequest
    | UpdateProcessingContextRequest
    | FetchClaudeCliSkillsRequest
    | CheckClaudeCliRequest
    // Marketplace messages
    | GetMarketplaceRequest
    | GetTeamDetailRequest
    | GetSkillFormRequest
    | GetSkillMetaRequest
    | PickDirectoryRequest
    | ValidatePathRequest
    | StartTeamRequestMessage
    | InvokeSkillRequestMessage
    // V2: Agent edit/restore/open folder
    | OpenTeamFolderRequestMessage
    | EditAgentRequestMessage
    | RestoreAgentRequestMessage
    | GetActiveModeRequest
    | GetLastSessionRequest
    | ClearLastSessionRequest
    | StopActiveTaskRequest
    | RetryMarketplaceRequest
    // R4.5 M3-6：切 tab / HMAC 握手
    | GetSessionHmacKeyRequest
    | GetOpenTabsBindingsRequest
    | SwitchSessionRequest
    | AbortSwitchSessionRequest
    // R4.5 M4
    | ListUserAllowlistRequest
    | AddUserAllowlistEntryRequest
    | RemoveUserAllowlistEntryRequest
    | GetAuditLogsRequest
    | GetPinCountRequest;

/**
 * Base interface for webview to extension messages
 */
interface BaseWebviewMessage {
    type: WebviewToExtensionMessageType;
}

/**
 * Send message request - sends user message to Claude
 */
export interface SendMessageRequest extends BaseWebviewMessage {
    type: "sendMessage";
    /** Message content */
    message: string;
    /** Optional plan mode toggle */
    planMode?: boolean;
    /** Optional YOLO mode toggle */
    yoloMode?: boolean;
    /** Optional thinking mode toggle */
    thinkingMode?: boolean;
    /** Optional file attachments */
    attachments?: Array<{
        type: "file" | "image";
        path: string;
        name: string;
    }>;
}

/**
 * Stop generation request - stops current Claude response
 */
export interface StopGenerationRequest extends BaseWebviewMessage {
    type: "stopGeneration";
}

/**
 * Permission response request - responds to permission request
 */
export interface PermissionResponseRequest extends BaseWebviewMessage {
    type: "permissionResponse";
    /** Request ID being responded to */
    requestId: string;
    /** Permission decision */
    decision: PermissionDecision;
    /** Whether this is an 'Always Allow' decision that should be persisted */
    alwaysAllow?: boolean;
    /** Custom pattern for always allow (e.g., "npm *") */
    pattern?: string;
    /** Tool name (for permission persistence) */
    toolName?: string;
    /** Tool input (for permission persistence) */
    input?: unknown;
}

/**
 * Question response request - responds to AskUserQuestion tool
 */
export interface QuestionResponseRequest extends BaseWebviewMessage {
    type: "questionResponse";
    /** Request ID being responded to */
    requestId: string;
    /** Whether the user denied the question */
    denied?: boolean;
    /** Selected options from the question */
    selectedOptions?: string[];
}

/**
 * Open file request - opens file in editor
 */
export interface OpenFileRequest extends BaseWebviewMessage {
    type: "openFile";
    /** File path to open */
    filePath: string;
    /** Line number to jump to */
    line?: number;
    /** Column number */
    column?: number;
    /** Whether to preview only */
    preview?: boolean;
}

/**
 * Open diff request - opens a diff view
 */
export interface OpenDiffRequest extends BaseWebviewMessage {
    type: "openDiff";
    /** Original file content */
    oldContent: string;
    /** Updated file content */
    newContent: string;
    /** File path for the diff title */
    filePath: string;
}

/**
 * Open markdown preview request - opens a markdown preview for content
 */
export interface OpenMarkdownPreviewRequest extends BaseWebviewMessage {
    type: "openMarkdownPreview";
    /** Markdown content to preview */
    content: string;
    /** Optional preview title */
    title?: string;
}

/**
 * Open folder request - opens folder in explorer
 */
export interface OpenFolderRequest extends BaseWebviewMessage {
    type: "openFolder";
    /** Folder path to open */
    folderPath: string;
}

/**
 * Copy to clipboard request - copies text to clipboard
 */
export interface CopyToClipboardRequest extends BaseWebviewMessage {
    type: "copyToClipboard";
    /** Text to copy */
    text: string;
}

/**
 * Save settings request - saves settings to storage
 */
export interface SaveSettingsRequest extends BaseWebviewMessage {
    type: "saveSettings";
    /** Settings to save */
    settings: Partial<SettingsState>;
}

/**
 * Get settings request - retrieves current settings
 */
export interface GetSettingsRequest extends BaseWebviewMessage {
    type: "getSettings";
}

/**
 * Start session request - starts new Claude session
 */
export interface StartSessionRequest extends BaseWebviewMessage {
    type: "startSession";
    /** Session initialization options */
    options?: SessionInitOptions;
}

/**
 * End session request - ends current session
 */
export interface EndSessionRequest extends BaseWebviewMessage {
    type: "endSession";
}

/**
 * Clear conversation request - clears message history
 */
export interface ClearConversationRequest extends BaseWebviewMessage {
    type: "clearConversation";
}

/**
 * Export conversation request - exports conversation to file
 */
export interface ExportConversationRequest extends BaseWebviewMessage {
    type: "exportConversation";
    /** Export format */
    format: "json" | "markdown" | "html";
}

/**
 * Conversation list request - retrieves saved conversations
 */
export interface GetConversationListRequest extends BaseWebviewMessage {
    type: "getConversationList";
}

/**
 * Load conversation request - loads a saved conversation
 */
export interface LoadConversationRequest extends BaseWebviewMessage {
    type: "loadConversation";
    filename: string;
}

/**
 * Delete conversation request - deletes a saved conversation
 */
export interface DeleteConversationRequest extends BaseWebviewMessage {
    type: "deleteConversation";
    filename: string;
}

/**
 * Refresh usage request - requests updated usage data
 */
export interface RefreshUsageRequest extends BaseWebviewMessage {
    type: "refreshUsage";
}

/**
 * Load MCP servers request - loads configured MCP servers
 */
export interface LoadMCPServersRequest extends BaseWebviewMessage {
    type: "loadMCPServers";
}

/**
 * Save MCP server request - saves an MCP server configuration
 */
export interface SaveMCPServerRequest extends BaseWebviewMessage {
    type: "saveMCPServer";
    /** Server name */
    name: string;
    /** Server configuration */
    config: {
        type?: "http" | "sse" | "stdio";
        command?: string;
        args?: string[];
        env?: Record<string, string>;
        cwd?: string;
        url?: string;
        headers?: Record<string, string>;
    };
}

/**
 * Delete MCP server request - deletes an MCP server configuration
 */
export interface DeleteMCPServerRequest extends BaseWebviewMessage {
    type: "deleteMCPServer";
    /** Server name to delete */
    name: string;
}

/**
 * Login request - initiates authentication
 */
export interface LoginRequest extends BaseWebviewMessage {
    type: "login";
}

/**
 * Logout request - logs out current user
 */
export interface LogoutRequest extends BaseWebviewMessage {
    type: "logout";
}

/**
 * Install Claude request - opens installation flow
 */
export interface InstallClaudeRequest extends BaseWebviewMessage {
    type: "installClaude";
}

/**
 * Save state request - saves webview state for restoration
 */
export interface SaveStateRequest extends BaseWebviewMessage {
    type: "saveState";
    /** State to save */
    state: unknown;
}

/**
 * Request state - requests saved state from extension
 */
export interface RequestStateRequest extends BaseWebviewMessage {
    type: "requestState";
}

/**
 * Open external request - opens URL in external browser
 */
export interface OpenExternalRequest extends BaseWebviewMessage {
    type: "openExternal";
    /** URL to open */
    url: string;
}

/**
 * Show info request - shows info notification
 */
export interface ShowInfoRequest extends BaseWebviewMessage {
    type: "showInfo";
    /** Message to show */
    message: string;
}

/**
 * Show error request - shows error notification
 */
export interface ShowErrorRequest extends BaseWebviewMessage {
    type: "showError";
    /** Error message to show */
    message: string;
}

/**
 * Telemetry request - sends telemetry event
 */
export interface TelemetryRequest extends BaseWebviewMessage {
    type: "telemetry";
    /** Event name */
    event: string;
    /** Event properties */
    properties?: Record<string, unknown>;
}

/**
 * Revert file request - reverts a file to its original content
 */
export interface RevertFileRequest extends BaseWebviewMessage {
    type: "revertFile";
    /** File path to revert */
    filePath: string;
    /** Original content to restore */
    oldContent: string;
}

// ============================================================================
// VSCode API Types
// ============================================================================

/**
 * VSCode webview API interface
 * This is provided by VSCode in the webview context
 */
export interface VSCodeApi {
    /**
     * Post a message to the extension
     * @param message The message to send
     */
    postMessage(message: WebviewToExtensionMessage): void;

    /**
     * Get the current state
     * @returns The saved state or undefined
     */
    getState(): unknown;

    /**
     * Set the state (persisted across webview lifecycle)
     * @param state The state to save
     */
    setState(state: unknown): void;
}

/**
 * Acquire the VSCode API
 * This function is provided by VSCode in the webview context
 */
declare function acquireVsCodeApi(): VSCodeApi;

// ============================================================================
// Message Handlers
// ============================================================================

/**
 * Handler function type for extension to webview messages
 */
export type ExtensionMessageHandler<T extends ExtensionToWebviewMessage> = (message: T) => void;

/**
 * Map of message type to handler
 */
export type ExtensionMessageHandlerMap = {
    [K in ExtensionToWebviewMessageType]?: ExtensionMessageHandler<
        Extract<ExtensionToWebviewMessage, { type: K }>
    >;
};

/**
 * Handler function type for webview to extension messages
 */
export type WebviewMessageHandler<T extends WebviewToExtensionMessage> = (
    message: T,
) => void | Promise<void>;

/**
 * Map of message type to handler
 */
export type WebviewMessageHandlerMap = {
    [K in WebviewToExtensionMessageType]?: WebviewMessageHandler<
        Extract<WebviewToExtensionMessage, { type: K }>
    >;
};

// ============================================================================
// Type Guards
// ============================================================================

/**
 * Type guard for extension to webview messages
 */
export function isExtensionMessage(message: unknown): message is ExtensionToWebviewMessage {
    return (
        typeof message === "object" &&
        message !== null &&
        "type" in message &&
        typeof (message as { type: unknown }).type === "string"
    );
}

/**
 * Type guard for webview to extension messages
 */
export function isWebviewMessage(message: unknown): message is WebviewToExtensionMessage {
    return (
        typeof message === "object" &&
        message !== null &&
        "type" in message &&
        typeof (message as { type: unknown }).type === "string"
    );
}

/**
 * Type guard for specific extension message type
 */
export function isExtensionMessageOfType<T extends ExtensionToWebviewMessageType>(
    message: ExtensionToWebviewMessage,
    type: T,
): message is Extract<ExtensionToWebviewMessage, { type: T }> {
    return message.type === type;
}

/**
 * Type guard for specific webview message type
 */
export function isWebviewMessageOfType<T extends WebviewToExtensionMessageType>(
    message: WebviewToExtensionMessage,
    type: T,
): message is Extract<WebviewToExtensionMessage, { type: T }> {
    return message.type === type;
}

/**
 * File list request - get file list for @ mention
 */
export interface FileListRequest extends BaseWebviewMessage {
    type: "fileListRequest";
    query: string;
}

/**
 * * File mention request - get file content for @mention
 */
export interface FileMentionRequest extends BaseWebviewMessage {
    type: "fileMentionRequest";
    /** The file path */
    path?: string;
    /** File name */
    name?: string;
}

/**
 * File content request - read file content for @mention
 */
export interface FileContentRequest extends BaseWebviewMessage {
    type: "fileContentRequest";
    /** File paths to read */
    filePaths: string[];
}

/**
 * Switch to CANNBot request - switches to CANNBot view
 */
export interface SwitchToCannbotRequest extends BaseWebviewMessage {
    type: "switchToCannbot";
}

export interface SwitchToClaudeGuiRequest extends BaseWebviewMessage {
    type: "switchToClaudeGui";
}

export interface SwitchToOpenCodeRequest extends BaseWebviewMessage {
    type: "switchToOpenCode";
}

/**
 * Update processing context request - syncs processing state to extension
 */
export interface UpdateProcessingContextRequest extends BaseWebviewMessage {
    type: "updateProcessingContext";
    /** Whether processing is in progress */
    isProcessing: boolean;
}

/**
 * Fetch Claude CLI skills request - gets available skills from Claude CLI
 */
export interface FetchClaudeCliSkillsRequest extends BaseWebviewMessage {
    type: "fetchClaudeCliSkills";
}

/**
 * Check Claude CLI request - checks if Claude CLI is installed
 */
export interface CheckClaudeCliRequest extends BaseWebviewMessage {
    type: "checkClaudeCli";
}

/**
 * File content response - result of reading files
 */
export interface FileContentResponse {
    type: "fileContentResponse";
    /** Results array */
    results: Array<{
        path: string;
        content: string;
        error?: string;
    }>;
    /** Error message if any */
    error?: string;
}

/**
 * OpenCode save config request - saves OpenCode configuration
 */
export interface OpenCodeSaveConfigRequest extends BaseWebviewMessage {
    type: "opencode.saveConfig";
    /** Server URL */
    serverUrl?: string;
    /** Default model */
    defaultModel?: string;
    /** Auto connect flag */
    autoConnect?: boolean;
    /** Timeout in milliseconds */
    timeout?: number;
}

/**
 * OpenCode test connection request - tests OpenCode server connection
 */
export interface OpenCodeTestConnectionRequest extends BaseWebviewMessage {
    type: "opencode.testConnection";
    /** Server URL to test */
    serverUrl?: string;
    /** Default model */
    defaultModel?: string;
    /** Auto connect flag */
    autoConnect?: boolean;
    /** Timeout in milliseconds */
    timeout?: number;
}

/**
 * OpenCode get session statuses request - get status for all sessions
 */
export interface OpenCodeGetSessionStatusesRequest extends BaseWebviewMessage {
    type: "opencode.getSessionStatuses";
}

/**
 * OpenCode get session messages request - get messages for a specific session
 */
export interface OpenCodeGetSessionMessagesRequest extends BaseWebviewMessage {
    type: "opencode.getSessionMessages";
    /** Session ID to get messages for */
    sessionId: string;
}

/**
 * OpenCode translate request - translate text using Youdao API
 */
export interface OpenCodeTranslateRequest extends BaseWebviewMessage {
    type: "opencode.translate";
    /** Text to translate */
    text: string;
}

/**
 * OpenCode load MCP config request - reload MCP configuration from config files
 */
export interface OpenCodeLoadMcpConfigRequest extends BaseWebviewMessage {
    type: "opencode.loadMcpConfig";
}

/**
 * OpenCode find files request - search for files in the project
 */
export interface OpenCodeFindFilesRequest extends BaseWebviewMessage {
    type: "opencode.findFiles";
    /** Search query string */
    query: string;
}

/**
 * OpenCode dispose instance request - dispose current project instance
 */
export interface OpenCodeDisposeInstanceRequest extends BaseWebviewMessage {
    type: "opencode.disposeInstance";
}

/**
 * OpenCode dispose all instances request - dispose all project instances
 */
export interface OpenCodeDisposeAllInstancesRequest extends BaseWebviewMessage {
    type: "opencode.disposeAllInstances";
}

/**
 * OpenCode update MCP server request - update a single MCP server configuration
 */
export interface OpenCodeUpdateMcpServerRequest extends BaseWebviewMessage {
    type: "opencode.updateMcpServer";
    /** Server name */
    name: string;
    /** Server configuration */
    config: {
        type: "local" | "remote";
        command?: string[];
        environment?: Record<string, string>;
        url?: string;
        headers?: Record<string, string>;
        enabled?: boolean;
    } | null;
    /** Target config file */
    target: "global" | "project";
}

/**
 * OpenCode delete MCP server request - delete an MCP server
 */
export interface OpenCodeDeleteMcpServerRequest extends BaseWebviewMessage {
    type: "opencode.deleteMcpServer";
    /** Server name */
    name: string;
    /** Target config file */
    target: "global" | "project";
}

/**
 * OpenCode connect MCP server request - connect to an MCP server
 */
export interface OpenCodeConnectMcpRequest extends BaseWebviewMessage {
    type: "opencode.connectMcp";
    /** Server name */
    name: string;
}

/**
 * OpenCode disconnect MCP server request - disconnect from an MCP server
 */
export interface OpenCodeDisconnectMcpRequest extends BaseWebviewMessage {
    type: "opencode.disconnectMcp";
    /** Server name */
    name: string;
}

/**
 * Toggle MCP server request - toggle MCP server enabled state
 */
export interface ToggleMCPServerRequest extends BaseWebviewMessage {
    type: "toggleMCPServer";
    /** Server name */
    name: string;
    /** Enabled state */
    enabled: boolean;
}

// ============================================================================
// Marketplace Messages
// ============================================================================

import type {
    MarketplaceIndex,
    PickDirectoryOptions,
    SkillForm,
    SkillMeta,
    TeamDetail,
} from "../../shared/types/marketplace";

export interface GetMarketplaceRequest extends BaseWebviewMessage {
    type: "getMarketplace";
}

export interface GetTeamDetailRequest extends BaseWebviewMessage {
    type: "getTeamDetail";
    teamName: string;
}

export interface GetSkillFormRequest extends BaseWebviewMessage {
    type: "getSkillForm";
    skillName: string;
}

export interface GetSkillMetaRequest extends BaseWebviewMessage {
    type: "getSkillMeta";
    requestId: string;
    skillName: string;
}

export interface PickDirectoryRequest extends BaseWebviewMessage {
    type: "pickDirectory";
    /** Correlation id so concurrent pick calls can be matched to their responses */
    requestId: string;
    options?: PickDirectoryOptions;
}

export interface MarketplaceLoadedMessage extends BaseExtensionMessage {
    type: "marketplaceLoaded";
    index: MarketplaceIndex | null;
    error?: string;
}

export interface TeamDetailLoadedMessage extends BaseExtensionMessage {
    type: "teamDetailLoaded";
    teamName: string | null;
    detail: TeamDetail | null;
    error?: string;
}

export interface SkillFormLoadedMessage extends BaseExtensionMessage {
    type: "skillFormLoaded";
    skillName: string | null;
    form: SkillForm | null;
    error?: string;
}

export interface SkillMetaMessage extends BaseExtensionMessage {
    type: "skillMeta";
    requestId: string;
    skillName: string | null;
    data: SkillMeta | null;
    error?: string;
}

export interface DirectoryPickedMessage extends BaseExtensionMessage {
    type: "directoryPicked";
    requestId: string;
    paths: string[];
    error?: string;
}

export interface MarketplaceInvalidatedMessage extends BaseExtensionMessage {
    type: "marketplaceInvalidated";
}

export interface StartTeamRequestMessage extends BaseWebviewMessage {
    type: "startTeam";
    teamName: string;
    /** Absolute path; extension falls back to workspace root if empty. */
    directory?: string;
    description?: string;
    /** Workspace URI for multi-root routing. */
    workspaceUri?: string;
}

export interface InvokeSkillRequestMessage extends BaseWebviewMessage {
    type: "invokeSkill";
    skillName: string;
    args: Record<string, unknown>;
}

// V2: Agent edit/restore/open folder
export interface OpenTeamFolderRequestMessage extends BaseWebviewMessage {
    type: "openTeamFolder";
    teamName: string;
}

export interface EditAgentRequestMessage extends BaseWebviewMessage {
    type: "editAgent";
    teamName: string;
    agentName: string;
}

export interface RestoreAgentRequestMessage extends BaseWebviewMessage {
    type: "restoreAgent";
    teamName: string;
    agentName: string;
}

export interface AgentRestoredResponse extends BaseExtensionMessage {
    type: "agentRestored";
    agentName: string;
    error?: string;
}

export interface GetActiveModeRequest extends BaseWebviewMessage {
    type: "getActiveMode";
}

export interface GetLastSessionRequest extends BaseWebviewMessage {
    type: "getLastSession";
}

export interface ClearLastSessionRequest extends BaseWebviewMessage {
    type: "clearLastSession";
    scope?: "team" | "skill" | "all";
}

export interface StopActiveTaskRequest extends BaseWebviewMessage {
    type: "stopActiveTask";
}

export interface RetryMarketplaceRequest extends BaseWebviewMessage {
    type: "retryMarketplace";
}

// R4.5 M3-6：切 tab / HMAC 握手
export interface GetSessionHmacKeyRequest extends BaseWebviewMessage {
    type: "getSessionHmacKey";
}

export interface GetOpenTabsBindingsRequest extends BaseWebviewMessage {
    type: "getOpenTabsBindings";
}

export interface SwitchSessionRequest extends BaseWebviewMessage {
    type: "switchSession";
    sessionId: string;
    timestamp: number;
    hmac: string;
    seq?: number;
}

export interface AbortSwitchSessionRequest extends BaseWebviewMessage {
    type: "abortSwitchSession";
    sessionId: string;
    seq?: number;
}

// R4.5 M4：user-allowlist 管理 + audit log
export interface ListUserAllowlistRequest extends BaseWebviewMessage {
    type: "listUserAllowlist";
}

export interface AddUserAllowlistEntryRequest extends BaseWebviewMessage {
    type: "addUserAllowlistEntry";
    scope: "skill" | "agent";
    pattern: string;
}

export interface RemoveUserAllowlistEntryRequest extends BaseWebviewMessage {
    type: "removeUserAllowlistEntry";
    scope: "skill" | "agent";
    pattern: string;
}

export interface GetAuditLogsRequest extends BaseWebviewMessage {
    type: "getAuditLogs";
    limit?: number;
}

export interface GetPinCountRequest extends BaseWebviewMessage {
    type: "getPinCount";
}

export interface ValidatePathRequest extends BaseWebviewMessage {
    type: "validatePath";
    path: string;
    checks: {
        mustExist?: boolean;
        shouldBeDirectory?: boolean;
        shouldContain?: string[];
    };
}
