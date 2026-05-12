/**
 * OpenCode Message Handlers
 *
 * 消息处理器实现，专门用于处理 OpenCode 相关的消息
 *
 * @module webview/handlers/opencodeHandlers
 */

import * as vscode from "vscode";
import type { OpenCodeConfig } from "../../services/OpenCodeConfigService";
import { WorkspaceManager } from "../../services/workspace-manager";
import type { MessageHandlerContext, WebviewMessage } from "./types";
import { requireLogin } from "./types";

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 带重试的异步函数执行器
 * 用于服务器重启后配置加载未完成时的 transient 失败
 */
async function withRetry<T>(fn: () => Promise<T>, retries = 2, delayMs = 500): Promise<T> {
    for (let i = 0; i <= retries; i++) {
        try {
            return await fn();
        } catch (error) {
            const isRetryable = error instanceof Error && (
                error.message.includes("fetch failed") ||
                error.message.includes("ECONNREFUSED") ||
                error.message.includes("未连接")
            );
            if (i === retries || !isRetryable) {
                throw error;
            }
            console.log(`[OpenCodeHandler] 请求失败，${delayMs}ms 后重试 (${i + 1}/${retries})...`);
            await new Promise(r => setTimeout(r, delayMs));
        }
    }
    throw new Error("unreachable");
}

/**
 * Phase 2: 确保 OpenCodeService 有工作目录设置。
 *
 * 从 sessionId 派生 workspace，不再硬编码 workspaceFolders[0]。
 * 安全约束（H-01）: 找不到 binding 必须 throw。
 *
 * @param context handler 上下文
 * @param sessionId 会话 ID（用于路由到正确的 workspace）
 * @returns workspace directory（realpath 归一后）
 */
async function ensureCwdForSession(
    context: MessageHandlerContext,
    sessionId: string,
): Promise<string> {
    const entry = context.workspaceManager.getEntryForSessionOrThrow(sessionId);
    if (!context.openCodeService.cwd) {
        context.openCodeService.setCwd(entry.directory);
    }
    return entry.directory;
}

/**
 * Phase 2: 兼容路径 — 无 sessionId 时使用默认 workspace。
 *
 * 仅用于 connect / createSession 等不依赖 sessionId 的场景。
 * 多 workspace 场景下应传入 sessionId 而非走此路径。
 */
function getDefaultCwd(): string {
    const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
    const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();
    return directory;
}

/**
 * Workspace-aware 默认工作目录。
 * 优先使用 WorkspaceManager 的第一个 entry（多 workspace 场景），
 * 否则回退到 getDefaultCwd()（单 workspace / 兼容路径）。
 */
function _ensureWorkDir(context: MessageHandlerContext): string {
    const entries = context.workspaceManager.getAllEntries();
    if (entries.length >= 1) {
        return entries[0].directory;
    }
    const fallback = getDefaultCwd();
    return fallback;
}

// ============================================================================
// OpenCode Message Handlers
// ============================================================================

/**
 * 处理 OpenCode 发送消息
 */
const handleOpenCodeSendMessage = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
) => {
    console.log("[OpenCodeHandler] opencode.sendMessage 到达 handler (entry)");
    const { sessionId, content, files, model, agent, variant } = message as unknown as {
        sessionId: string;
        content?: string;
        files?: Array<{ type: "file"; url: string; mediaType?: string; filename?: string }>;
        model?: { providerID: string; modelID: string };
        agent?: string;
        variant?: string;
    };
    console.log("[OpenCodeHandler] opencode.sendMessage 到达 handler, sessionId:",
        sessionId?.slice(0, 16), "content:", content?.slice(0, 50));

    // 验证：必须有 sessionId，且至少有 content 或 files
    if (!sessionId) {
        console.error("[OpenCodeHandler] Missing sessionId:", message);
        return;
    }

    const hasContent = content && content.trim().length > 0;
    const hasFiles = files && files.length > 0;

    if (!hasContent && !hasFiles) {
        console.error("[OpenCodeHandler] Missing content and files:", message);
        return;
    }

    const promptMode: "build" | "plan" = (agent || "").toLowerCase().includes("plan") ? "plan" : "build";

    // 带 exponential backoff 的重试（最多 2 次重试，应对 server 短暂不可用）
    const MAX_RETRIES = 2;
    const BASE_DELAY_MS = 500;
    let lastError: unknown;

    for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
        try {
            await context.openCodeService.sendMessage(sessionId, content || "", model, agent, variant, files, promptMode);
            return; // 成功，直接返回
        } catch (error) {
            lastError = error;
            if (attempt < MAX_RETRIES) {
                const delayMs = BASE_DELAY_MS * Math.pow(2, attempt);
                console.warn(
                    `sendMessage 第 ${attempt + 1} 次失败，${delayMs}ms 后重试: ${error instanceof Error ? error.message : String(error)}`,
                );
                await new Promise<void>((resolve) => setTimeout(resolve, delayMs));
            }
        }
    }

    console.error(`sendMessage 全部重试失败`);
    context.postMessage({
        type: "opencode.error",
        error: lastError instanceof Error ? lastError.message : String(lastError),
    });
};

/**
 * 处理创建 OpenCode 会话
 */
const handleOpenCodeCreateSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    // Phase 2: 创建新 session，使用 workspace-aware directory
    const directory = _ensureWorkDir(context);

    try {
        // 【关键修复】先设置项目路径，确保配置文件能被正确读取
        if (context.openCodeConfigService) {
            context.openCodeConfigService.setProjectRoot(directory);
            console.log("[OpenCodeHandler] 已设置项目路径:", directory);
        }

        // 初始化 .opencode 目录结构
        if (context.openCodeConfigService) {
            await context.openCodeConfigService.initializeProjectConfig();
            console.log("[OpenCodeHandler] .opencode 目录初始化完成");
        }

        // 获取权限规则集
        let permissionRuleset;
        if (context.openCodeConfigService) {
            permissionRuleset = await context.openCodeConfigService.buildPermissionRuleset();
            console.log("[OpenCodeHandler] 应用权限规则集:", permissionRuleset);
        }

        const sessionId = await context.openCodeService.createSession(directory, permissionRuleset);
        context.openCodeService.setSessionId(sessionId);

        context.postMessage({
            type: "opencode.sessionCreated",
            sessionId,
            directory,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to create session:", error);
        context.postMessage({
            type: "opencode.error",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理停止 OpenCode 会话
 */
const handleOpenCodeStopSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as { sessionId?: string };
    const currentSessionId = sessionId || context.openCodeService.sessionId;


    if (!currentSessionId) {
        return;
    }

    try {
        await context.openCodeService.stopSession(currentSessionId);
        context.postMessage({
            type: "opencode.sessionStopped",
            sessionId: currentSessionId,
        });
    } catch (error) {
    }
};

/**
 * 处理立即发送排队消息：abort 当前 session + 重新发送
 * webview 端点击排队消息的「立即发送」按钮触发
 */
const handleOpenCodeSendNow = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, content, files } = message as unknown as {
        sessionId?: string;
        content?: string;
        files?: Array<{ type: "file"; url: string; mediaType?: string; filename?: string }>;
    };
    const sid = sessionId || context.openCodeService.sessionId;

    if (!sid) {
        console.warn("[DEBUG] queue-refactor: sendNow 缺少 sessionId");
        return;
    }
    if (!content || !content.trim()) {
        console.warn("[DEBUG] queue-refactor: sendNow 缺少 content");
        return;
    }

    console.log("[DEBUG] queue-refactor: sendNow 开始, sessionId:", sid, "content:", content.substring(0, 50));

    try {
        // 1. Abort 当前生成
        await context.openCodeService.stopSession(sid);
        console.log("[DEBUG] queue-refactor: sendNow abort 完成, sessionId:", sid);

        // 2. 重新发送消息（服务端立即处理）
        await context.openCodeService.sendMessage(sid, content);
        console.log("[DEBUG] queue-refactor: sendNow 重新发送完成, sessionId:", sid);
    } catch (error) {
        console.error("[DEBUG] queue-refactor: sendNow 失败:", error);
    }
};

/**
 * 处理响应权限请求
 */
const handleOpenCodeRespondPermission = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, permissionId, decision, toolName, pattern } = message as unknown as {
        sessionId: string;
        permissionId: string;
        decision: "once" | "always" | "reject";
        toolName?: string; // 工具名称，用于持久化权限
        pattern?: string; // 权限模式（如文件路径或命令），用于会话级缓存
    };

    if (!sessionId || !permissionId || !decision) {
        console.error("[OpenCodeHandler] Invalid permission response:", message);
        return;
    }

    // 前端直接发送 SDK 期望的类型: "once" | "always" | "reject"
    try {
        // 如果是"始终允许"决策，保存到配置文件
        // 注意：根据用户要求，"始终拒绝"不持久化
        if (decision === "always" && toolName && context.openCodeConfigService) {
            await context.openCodeConfigService.updatePermissionSimple(toolName, "allow");
            console.log(`[OpenCodeHandler] 已保存始终允许权限: ${toolName}`);
        }

        await context.openCodeService.respondToPermission(
            sessionId,
            permissionId,
            decision,
            undefined, // message
            toolName, // permissionName 用于缓存
            pattern, // pattern 用于缓存
        );
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to respond to permission:", error);
    }
};

/**
 * 处理响应问题询问
 */
const handleOpenCodeRespondQuestion = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, questionId, answers } = message as unknown as {
        sessionId: string;
        questionId: string;
        answers: Array<{ question: string; answer: string }>;
    };

    if (!sessionId || !questionId || !answers) {
        console.error("[OpenCodeHandler] Invalid question response:", message);
        return;
    }

    try {
        // 将 { question, answer } 格式转换为 string[][] 格式
        const formattedAnswers = answers.map((a) => [a.answer]);
        await context.openCodeService.respondToQuestion(sessionId, questionId, formattedAnswers);
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to respond to question:", error);
    }
};

/**
 * 处理工具中的问题回答
 * 用于 question 工具类型的交互式问题
 */
const handleOpenCodeAnswerToolQuestion = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, requestId, answers } = message as unknown as {
        sessionId: string;
        requestId: string;
        answers: string[][];
    };

    if (!sessionId || !requestId || !answers) {
        console.error("[OpenCodeHandler] Invalid tool question answer:", message);
        return;
    }

    console.log("[OpenCodeHandler] Answering tool question:", { sessionId, requestId, answers });

    try {
        // 使用 respondToQuestion 方法回答问题
        // requestId 是 QuestionRequest 的 id
        // answers 格式：string[][]，每个元素是一个问题的答案列表
        await context.openCodeService.respondToQuestion(sessionId, requestId, answers);
        console.log("[OpenCodeHandler] Tool question answered successfully");
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to answer tool question:", error);
    }
};

/**
 * 处理连接到 OpenCode 服务器
 */
const handleOpenCodeConnect = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { url, authRequired, username, password } = message as unknown as {
        url: string;
        authRequired?: boolean;
        username?: string;
        password?: string;
    };

    if (!url) {
        console.error("[OpenCodeHandler] Invalid connect request:", message);
        return;
    }

    try {
        // 并行执行：初始化配置目录 + 连接服务器
        console.log("[OpenCodeHandler] 并行执行初始化和连接...");

        const initPromise = context.openCodeConfigService
            ? (async () => {
                  console.log("[OpenCodeHandler] openCodeConfigService 存在: true");
                  const projectRoot = context.openCodeConfigService!.getProjectRoot();
                  console.log("[OpenCodeHandler] 项目根目录:", projectRoot);
                  await context.openCodeConfigService!.initializeProjectConfig();
                  console.log("[OpenCodeHandler] .opencode 目录初始化完成");
              })()
            : (async () => {
                  console.warn("[OpenCodeHandler] openCodeConfigService 未定义，跳过 .opencode 目录初始化");
              })();

        await Promise.all([
            initPromise,
            context.openCodeService.connect(url).then(() => {
                  console.log("[OpenCodeHandler] 服务器连接成功");
              }),
        ]);

        context.postMessage({
            type: "opencode.connected",
            url,
        });

        // Phase 3: 连接成功后推送 workspace 列表到前端
        context.postMessage({
            type: "opencode.workspaceListUpdated",
            workspaces: vscode.workspace.workspaceFolders?.map((f) => ({
                uri: f.uri.toString(),
                name: f.name,
                fsPath: f.uri.fsPath,
            })) ?? [],
        });
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to connect:", error);
        context.postMessage({
            type: "opencode.error",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理会话模式切换
 */
const handleSessionModeChanged = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { mode } = message as unknown as { mode: string };

    console.log("[OpenCodeHandler] Session mode changed to:", mode);

    // 当切换到 opencode 模式时，初始化 .opencode 目录结构
    if (mode === "opencode" && context.openCodeConfigService) {
        console.log("[OpenCodeHandler] 开始初始化 .opencode 目录...");
        console.log("[OpenCodeHandler] openCodeConfigService 存在:", !!context.openCodeConfigService);
        const projectRoot = context.openCodeConfigService.getProjectRoot();
        console.log("[OpenCodeHandler] 项目根目录:", projectRoot);
        try {
            await context.openCodeConfigService.initializeProjectConfig();
            console.log("[OpenCodeHandler] .opencode 目录初始化完成");
        } catch (error) {
            console.error("[OpenCodeHandler] .opencode 目录初始化失败:", error);
        }
    }

    // 不再自动创建会话，由前端 ChatView 组件挂载时主动请求
    // 这确保前端组件已准备好接收消息

    // 通知前端模式已切换（同时包含 OpenCode 连接状态，解决竞态条件）
    const openCodeStatus = mode === "opencode" ? context.openCodeService.connectionStatus : undefined;
    context.postMessage({
        type: "sessionModeChanged",
        mode,
        // 包含连接状态，避免前端消息监听器注册前的竞态条件
        connectionStatus: openCodeStatus,
    });
};

// ============================================================================
// Team 模式相关处理器
// ============================================================================

/**
 * 处理获取可用 teams 列表
 */
const handleOpenCodeGetAvailableTeams = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] ====== getAvailableTeams START ======");

    try {
        // Phase 4+6: 通过 PackageManager.getAvailablePackages(type="team") 获取
        console.log("[OpenCodeHandler] calling cannbot.package.getAvailablePackages command...");
        const result = await vscode.commands.executeCommand<Array<{
            name: string;
            displayName: string;
            description?: string;
            icon?: string;
            category?: string;
            featured?: boolean;
        }>>("cannbot.package.getAvailablePackages", "team");

        console.log("[OpenCodeHandler] command result:", JSON.stringify(result));

        if (!result || result.length === 0) {
            console.log("[OpenCodeHandler] no teams found");
            context.postMessage({
                type: "availableTeams",
                teams: [],
            });
            return;
        }

        console.log("[OpenCodeHandler] teams count:", result.length);

        context.postMessage({
            type: "availableTeams",
            teams: result,
        });
        console.log("[OpenCodeHandler] ====== getAvailableTeams END ======");
    } catch (error) {
        console.error("[OpenCodeHandler] 获取可用 teams 失败:", error);
        context.postMessage({
            type: "availableTeams",
            teams: [],
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理进入 Team 模式
 */
const handleOpenCodeEnterTeam = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { teamName } = message as unknown as { teamName: string };

    if (!teamName) {
        console.error("[OpenCodeHandler] Invalid enterTeam request: missing teamName");
        context.postMessage({
            type: "teamEntered",
            error: "缺少 teamName",
        });
        return;
    }

    console.log("[OpenCodeHandler] 进入 Team 模式:", teamName);

    try {
        // Phase 2: 团队模式 handler，使用 workspace-aware directory
        const workDir = _ensureWorkDir(context);

        // 调用 enterTeamMode（内部已调用 cannbot.package.ensurePackage）
        await context.openCodeService.enterTeamMode(teamName, workDir);

        // 获取 team 目录（使用 PackageManager.ensurePackage 获取缓存路径）
        const teamDir = await vscode.commands.executeCommand<string>("cannbot.package.ensure", teamName);

        if (!teamDir) {
            throw new Error("获取 Team 目录失败");
        }

        context.postMessage({
            type: "teamEntered",
            teamName,
            teamDir,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 进入 Team 模式失败:", error);
        context.postMessage({
            type: "teamEntered",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理退出 Team 模式
 */
const handleOpenCodeExitTeam = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {

    try {
        await context.openCodeService.exitTeamMode();

        context.postMessage({
            type: "teamExited",
        });
    } catch (error) {
        context.postMessage({
            type: "teamExited",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

// ============================================================================
// R4.5 M3-6：切 tab / HMAC 握手 / openTabs 恢复 bridge
// ----------------------------------------------------------------------------
// 架构文档：plan/会话并行/R4.5-架构设计.md §4.1 / §4.3
// UX 文档：plan/会话并行/R4.5-切会话UX设计.md §2
//
// 所有 handler 仅**新增**，不改动 M0-M2 已有 handler 的逻辑；使用
// OpenCodeService 已暴露的 API：
//   - getSessionHmacKeyBase64()
//   - verifySessionSwitchSignature()
//   - sessionBindings (SessionBindingStore)
//   - switchDirectory / enterTeamMode（跨 team 场景）
// ============================================================================

/**
 * 同步 activeTabId 进度事件的序列号追踪（可选用于取消过期切换通知）。
 * 前端每次 switchSession 自增 seq；扩展侧仅将最后一个 seq 的结果回推。
 */
let _lastSwitchSeq = 0;
let _activeSwitchAbort: AbortController | null = null;

/**
 * Switch debounce timer —— 快速连点时只执行最后一次切换。
 * 与 _lastSwitchSeq 配合：seq 过滤过期请求，debounce 延迟实际执行。
 */
let _switchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

/**
 * 前端启动握手：返回 HMAC key（base64）。
 * 前端缓存在内存（不持久化），每次 switchSession 用它算签名。
 */
const handleGetSessionHmacKey = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        const keyBase64 = context.openCodeService.getSessionHmacKeyBase64();
        context.postMessage({ type: "sessionHmacKey", keyBase64 });
    } catch (err) {
        console.error("[OpenCodeHandler:getSessionHmacKey] 获取 HMAC key 失败:", err);
        context.postMessage({
            type: "sessionHmacKey",
            error: err instanceof Error ? err.message : String(err),
        });
    }
};

/**
 * 前端启动握手：返回 SessionBinding 列表（配合 partialize 的 openTabs 做 intersect）。
 * 前端收到后：
 *   1. 把每个 binding 的 teamName/versionChannel/sessionDirectory 写入 sessions Map
 *   2. 剔除 openTabs 中 binding 不存在的条目（已 GC 的 session）
 */
const handleGetOpenTabsBindings = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        const store = context.openCodeService.sessionBindings;
        // 保证已加载（幂等）
        if (!store.loaded) store.loadFromGlobalState();

        // Phase 4 修复：如果 store 为空，尝试从 server 端 session metadata 恢复 binding
        const existingBindings = store.listBindings();
        if (existingBindings.length === 0) {
            try {
                const serverSessions = await context.openCodeService.listSessions({ limit: 100 });
                if (serverSessions.length > 0) {
                    console.log("[OpenCodeHandler:getOpenTabsBindings] store 为空，尝试 L2 恢复", serverSessions.length, "个 session");
                    const l2Sessions = serverSessions.map((s: any) => ({
                        id: s.id,
                        createdAt: s.time?.created,
                        metadata: s.metadata,
                    }));
                    const workDir = _ensureWorkDir(context);
                    const restored = await store.rebuildFromL2(l2Sessions, workDir);
                    console.log("[OpenCodeHandler:getOpenTabsBindings] L2 恢复了", restored.length, "个 binding");
                }
            } catch (recoveryErr) {
                console.warn("[OpenCodeHandler:getOpenTabsBindings] L2 恢复失败:", recoveryErr);
            }
        }

        const bindings = store.listBindings().map((b) => ({
            sessionId: b.sessionId,
            teamName: b.teamName,
            teamDir: b.teamDir,
            sessionDirectory: b.sessionDirectory,
            versionChannel: b.versionChannel ?? "stable",
            createdAt: b.createdAt,
            // Phase 2: 补全 workspaceUri（通过 sessionDirectory 最长前缀匹配）
            workspaceUri: b.workspaceUri ?? (() => {
                const folders = vscode.workspace.workspaceFolders ?? [];
                const matched = WorkspaceManager.matchWorkspace(b.sessionDirectory, folders);
                return matched?.uri.toString();
            })(),
        }));
        // V2: 启动时不恢复 activeSessionId，避免自动进入上次的 team
        // 用户需手动选择 team 或继续上次会话
        const workspaceUris = context.workspaceManager.getRegisteredUris();
        context.postMessage({
            type: "openTabsRestored",
            bindings,
            activeSessionId: null,
            workspaceUris,
        });
    } catch (err) {
        console.error("[OpenCodeHandler:getOpenTabsBindings] 失败:", err);
        context.postMessage({
            type: "openTabsRestored",
            bindings: [],
            activeSessionId: null,
            workspaceUris: [],
            error: err instanceof Error ? err.message : String(err),
        });
    }
};

/**
 * 前端关闭 tab 时同步删除 binding，防止重启后已关闭的 tab 复活
 */
const handleRemoveSessionBinding = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const sessionId = message.sessionId as string | undefined;
    if (!sessionId) return;
    try {
        await context.openCodeService.sessionBindings.removeBinding(sessionId);
    } catch (err) {
        console.warn("[OpenCodeHandler:removeSessionBinding] 失败:", err);
    }
};

/**
 * 切 tab 主 handler：
 *   1. HMAC 验签（防 webview XSS 伪造）
 *   2. 读 SessionBindingStore 的 target / current binding
 *   3. 同 team：仅切 activeSessionId → 回推 sessionBindingChanged（几十毫秒）
 *   4. 跨 team：enterTeamMode(newTeam, workDir, {channel}) → 回推 sessionBindingChanged
 *   5. 失败 → 回推 teamSwitchFailed（activeSessionId 不变，保留原 team 环境）
 *
 * 连点保护：extension 侧记录 _lastSwitchSeq，如果收到的 seq 比当前小则忽略
 * （前端的 _switchSeq 单调递增；只有最后一次 seq 的结果会回推）。
 */
const handleSwitchSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const sessionId = message.sessionId as string | undefined;
    const timestamp = typeof message.timestamp === "number" ? message.timestamp : NaN;
    const hmac = typeof message.hmac === "string" ? message.hmac : "";
    const seq = typeof message.seq === "number" ? message.seq : 0;

    // 1. HMAC 验签（允许 hmac 为空时降级为 dev-mode：key 未握手完成时的首次调用）
    //    架构稿 §3.7 明确要求强制验签；此处若前端未附 hmac 直接 fail。
    if (hmac) {
        try {
            context.openCodeService.verifySessionSwitchSignature(
                sessionId ?? "",
                timestamp,
                hmac,
            );
        } catch (err) {
            console.warn(
                "[OpenCodeHandler:switchSession] HMAC 验签失败:",
                err instanceof Error ? err.message : err,
            );
            context.postMessage({
                type: "teamSwitchFailed",
                sessionId,
                seq,
                reason: "HMAC verify failed",
            });
            return;
        }
    } else {
        // 无 hmac 字段：记录 warn，但允许切换（M3 灰度期兼容）。
        // M5 drift-check 会升级为硬失败。
        console.warn(
            "[OpenCodeHandler:switchSession] 未附 hmac（M3 灰度兼容），继续切换",
        );
    }

    if (!sessionId) {
        context.postMessage({
            type: "teamSwitchFailed",
            sessionId,
            seq,
            reason: "missing sessionId",
        });
        return;
    }

    // 2. 连点保护：过期 seq 的请求直接丢弃
    if (seq > 0 && seq <= _lastSwitchSeq) {
        console.log(
            `[OpenCodeHandler:switchSession] 过期 seq=${seq}（当前=${_lastSwitchSeq}），忽略`,
        );
        return;
    }
    _lastSwitchSeq = Math.max(_lastSwitchSeq, seq);

    // 3. debounce：清除上一次待执行的切换定时器，只保留最新一次
    if (_switchDebounceTimer) {
        clearTimeout(_switchDebounceTimer);
    }

    // 4. 中止上一次进行中的切换
    _activeSwitchAbort?.abort();
    _activeSwitchAbort = new AbortController();

    // 5. 延迟执行实际切换（50ms debounce 窗口）
    _switchDebounceTimer = setTimeout(async () => {
        _switchDebounceTimer = null;
        await doSwitchSession(sessionId, context, seq);
    }, 50);
};

/**
 * 实际执行 session 切换（从 debounce 定时器调用）。
 */
async function doSwitchSession(
    sessionId: string,
    context: MessageHandlerContext,
    seq: number,
): Promise<void> {
    const store = context.openCodeService.sessionBindings;
    if (!store.loaded) store.loadFromGlobalState();

    const targetBinding = store.getBinding(sessionId);
    const currentActiveId = store.getActiveSessionId();
    const currentBinding = currentActiveId ? store.getBinding(currentActiveId) : undefined;

    // 非 team 模式 session（无 binding）：直接切换 active session，不走 team 逻辑
    if (!targetBinding) {
        console.log("[OpenCodeHandler:switchSession] 无 binding 的非 team session，直接切换:", sessionId);
        try {
            await store.setActiveSessionId(sessionId);
            context.postMessage({
                type: "sessionBindingChanged",
                sessionId,
                seq,
                teamName: null,
                versionChannel: null,
                sessionDirectory: null,
            });
        } catch (err) {
            console.error("[OpenCodeHandler:switchSession] 非 team session 切换失败:", err);
            context.postMessage({
                type: "teamSwitchFailed",
                sessionId,
                seq,
                reason: err instanceof Error ? err.message : String(err),
            });
        }
        return;
    }

    const sameTeam =
        currentBinding?.teamName === targetBinding.teamName &&
        (currentBinding?.versionChannel ?? "stable") ===
            (targetBinding.versionChannel ?? "stable");

    try {
        if (sameTeam) {
            // 同 team：纯 state 切换，几十毫秒
            await store.setActiveSessionId(sessionId);
            context.postMessage({
                type: "sessionBindingChanged",
                sessionId,
                seq,
                teamName: targetBinding.teamName,
                versionChannel: targetBinding.versionChannel ?? "stable",
                sessionDirectory: targetBinding.sessionDirectory,
            });
            return;
        }

        // 跨 team：走 enterTeamMode（内部使用 switchDirectory 做 symlink 切换 + dispose）
        context.postMessage({
            type: "teamSwitchProgress",
            sessionId,
            seq,
            step: 1,
            total: 2,
            label: `切换到 ${targetBinding.teamName}…`,
        });

        const workDir = _ensureWorkDir(context);
        await context.openCodeService.enterTeamMode(targetBinding.teamName, workDir, {
            channel: targetBinding.versionChannel ?? "stable",
        });

        await store.setActiveSessionId(sessionId);
        context.postMessage({
            type: "sessionBindingChanged",
            sessionId,
            seq,
            teamName: targetBinding.teamName,
            versionChannel: targetBinding.versionChannel ?? "stable",
            sessionDirectory: targetBinding.sessionDirectory,
        });
    } catch (err) {
        console.error("[OpenCodeHandler:switchSession] 切换失败:", err);
        context.postMessage({
            type: "teamSwitchFailed",
            sessionId,
            seq,
            reason: err instanceof Error ? err.message : String(err),
        });
        // 失败路径：activeSessionId 保持不变（用户仍在原 team 环境）
    }
};

/**
 * 取消进行中的 switchSession（UX §2.3 的"取消切换"按钮）。
 * 由于 enterTeamMode 本身不接受 signal，此 handler 目前只：
 *   1. 递增 _lastSwitchSeq，让后续可能到达的该 seq 进度事件被丢弃
 *   2. abort 内部 controller（为未来支持 signal 留钩子）
 *   3. 回推 teamSwitchFailed（reason: user-cancelled），前端 reset 状态
 *
 * 即使底层切换继续完成，前端的 SwitchingStatusBar 会进入 idle；
 * 后续 activeSessionId 保持在 cancellation 触发前的值。
 */
const handleAbortSwitchSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const sessionId = message.sessionId as string | undefined;
    const seq = typeof message.seq === "number" ? message.seq : 0;

    _activeSwitchAbort?.abort();
    _lastSwitchSeq = Math.max(_lastSwitchSeq, seq + 1);

    context.postMessage({
        type: "teamSwitchFailed",
        sessionId,
        seq,
        reason: "user-cancelled",
    });
};

/**
 * 处理重连请求（只连接，不创建会话）
 * 用于连接断开后的自动重连
 */
const handleOpenCodeReconnect = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 处理重连请求...");

    try {
        // 只连接，不创建会话
        await context.openCodeService.connect();
        console.log("[OpenCodeHandler] 重连成功");

        // 通知前端重连成功
        context.postMessage({
            type: "opencode.reconnected",
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 重连失败:", error);
        context.postMessage({
            type: "opencode.error",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理停止 OpenCode 生成
 * 停止当前 AI 回复，保留已显示的内容
 */
const handleOpenCodeStopGeneration = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, childSessionIds } = message as unknown as { sessionId?: string; childSessionIds?: string[] };
    const currentSessionId = sessionId || context.openCodeService.sessionId;


    if (!currentSessionId) {
        return;
    }

    // Abort child sessions first, then parent
    if (childSessionIds && childSessionIds.length > 0) {
        for (const childId of childSessionIds) {
            try {
                await context.openCodeService.stopSession(childId);
            } catch (err) {
            }
        }
    }

    try {
        await context.openCodeService.stopSession(currentSessionId);
        context.postMessage({
            type: "opencode.generationStopped",
            sessionId: currentSessionId,
        });
    } catch (error) {
    }
};

/**
 * 处理连接并创建 OpenCode 会话
 * 自动启动 OpenCode 服务器（如果需要），然后创建会话
 */
const handleOpenCodeConnectAndCreateSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    // 优先使用前端传来的 workspaceUri 路由到正确的 workspace
    const claimedWs = (message as any).workspaceUri as string | undefined;
    const directory = claimedWs
        ? (context.workspaceManager.getEntryForWorkspace(claimedWs)?.directory ?? _ensureWorkDir(context))
        : _ensureWorkDir(context);

    console.log("[OpenCodeHandler] === 开始处理 connectAndCreateSession ===");

    try {
        // 先设置工作目录，确保服务器启动时能正确读取配置文件
        context.openCodeService.setCwd(directory);
        console.log("[OpenCodeHandler] 已设置 OpenCodeService.cwd:", directory);

        // 同时更新 OpenCodeConfigService 的项目路径
        if (context.openCodeConfigService) {
            context.openCodeConfigService.setProjectRoot(directory);
            console.log("[OpenCodeHandler] 已更新 OpenCodeConfigService 项目路径:", directory);
        }

        // 并行执行：连接服务器 + 构建权限规则集
        console.log("[OpenCodeHandler] 步骤 1: 并行执行连接和权限规则构建...");
        const [, permissionRuleset] = await Promise.all([
            // 连接到 OpenCode 服务器
            context.openCodeService.connect().then(() => {
                console.log("[OpenCodeHandler] 服务器连接成功");
            }),
            // 同时构建权限规则集（不依赖连接状态）
            context.openCodeConfigService
                ? context.openCodeConfigService.buildPermissionRuleset().then((ruleset) => {
                      console.log("[OpenCodeHandler] 权限规则集构建完成:", ruleset?.length || 0, "条规则");
                      return ruleset;
                  })
                : Promise.resolve(undefined),
        ]);
        console.log("[OpenCodeHandler] 步骤 1 完成: 并行任务全部完成");

        // 连接成功后创建会话
        console.log("[OpenCodeHandler] 步骤 2: 创建会话...");
        const sessionId = await context.openCodeService.createSession(directory, permissionRuleset);
        context.openCodeService.setSessionId(sessionId);
        console.log("[OpenCodeHandler] 步骤 2 完成: 会话 ID =", sessionId);

        // 发送消息到前端
        console.log("[OpenCodeHandler] 步骤 3: 准备发送消息到前端...");
        const message = {
            type: "opencode.sessionCreated",
            sessionId,
            directory,
        };
        console.log("[OpenCodeHandler] 消息内容:", JSON.stringify(message));

        try {
            context.postMessage(message);
            console.log("[OpenCodeHandler] 步骤 3 完成: 消息已发送到前端");
        } catch (postError) {
            console.error("[OpenCodeHandler] 发送消息失败:", postError);
            throw postError;
        }

        // Phase 3: 连接成功后推送 workspace 列表到前端
        context.postMessage({
            type: "opencode.workspaceListUpdated",
            workspaces: vscode.workspace.workspaceFolders?.map((f) => ({
                uri: f.uri.toString(),
                name: f.name,
                fsPath: f.uri.fsPath,
            })) ?? [],
        });

        // 发送用户标签到前端
        await sendUserLabel(context);

        console.log("[OpenCodeHandler] === connectAndCreateSession 完成 ===");
    } catch (error) {
        console.error("[OpenCodeHandler] === connectAndCreateSession 失败 ===");
        console.error("[OpenCodeHandler] 错误详情:", error);

        // 发送错误信息到前端显示
        const errorMsg = error instanceof Error ? error.message : String(error);

        const errorMessage = {
            type: "opencode.sessionCreated",
            sessionId: null,
            directory,
            error: errorMsg,
        };
        console.log("[OpenCodeHandler] 发送错误消息到前端:", JSON.stringify(errorMessage));

        try {
            context.postMessage(errorMessage);
            console.log("[OpenCodeHandler] 错误消息已发送");
        } catch (postError) {
            console.error("[OpenCodeHandler] 发送错误消息失败:", postError);
        }
    }
};

// ============================================================================
// Export Handlers Map
// ============================================================================

/**
 * 处理获取 providers 列表
 */
const handleOpenCodeGetProviders = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取 providers 列表");

    try {
        const result = await withRetry(() => context.openCodeService.getProviders());
        console.log("[OpenCodeHandler] providers 列表:", result);

        // 从 globalState 恢复 selectedModel
        const savedSelectedModel = context.extensionContext.globalState.get<{
            providerID: string;
            modelID: string;
            variant?: string;
        }>("opencode.selectedModel");

        console.log("[OpenCodeHandler] globalState.get('opencode.selectedModel') 结果:", savedSelectedModel);

        const messageToSend = {
            type: "opencode.providers",
            providers: result.providers,
            defaults: result.defaults,
            // 包含保存的 selectedModel，前端可以用来恢复状态
            savedSelectedModel: savedSelectedModel || null,
        };
        console.log("[OpenCodeHandler] 准备发送消息，savedSelectedModel:", messageToSend.savedSelectedModel);

        context.postMessage(messageToSend);
        console.log("[OpenCodeHandler] 消息已发送");
    } catch (error) {
        console.error("[OpenCodeHandler] 获取 providers 失败:", error);
        context.postMessage({
            type: "opencode.providers",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理刷新 providers 列表（手动刷新按钮触发）
 * 重启 OpenCode 服务器以重新加载配置文件
 */
const handleOpenCodeRefreshProviders = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 刷新 providers 列表");

    try {
        // 重启服务器以强制重新加载配置文件
        // 注意：provider 配置在服务器启动时从配置文件读取，需要重启服务器
        console.log("[OpenCodeHandler] 正在重启 OpenCode 服务器...");
        await context.openCodeService.restartServer();

        // 重新获取 providers
        const result = await context.openCodeService.getProviders();

        console.log("[OpenCodeHandler] 刷新完成，providers 数量:", result.providers.length);

        // 从 globalState 恢复 selectedModel
        const savedSelectedModel = context.extensionContext.globalState.get<{
            providerID: string;
            modelID: string;
            variant?: string;
        }>("opencode.selectedModel");

        context.postMessage({
            type: "opencode.providers",
            providers: result.providers,
            defaults: result.defaults,
            savedSelectedModel: savedSelectedModel || null,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 刷新 providers 失败:", error);
        context.postMessage({
            type: "opencode.providers",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取配置数据
 */
const handleOpenCodeGetConfig = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取配置数据");

    try {
        // R4.5 M3-7：传 active sessionId → session mode 获取对应 team 目录的配置
        const sessionId = context.openCodeService.sessionId;
        const result = await withRetry(() => context.openCodeService.getConfig(sessionId ?? undefined));
        context.postMessage({
            type: "opencode.config",
            config: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取配置失败:", error);
        context.postMessage({
            type: "opencode.config",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取 VCS 信息
 */
const handleOpenCodeGetVcsInfo = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取 VCS 信息");

    try {
        // R4.5 M3-7：传 active sessionId → session mode 获取对应 team 目录的 VCS
        const sessionId = context.openCodeService.sessionId;
        const result = await withRetry(() => context.openCodeService.getVcsInfo(sessionId ?? undefined));
        context.postMessage({
            type: "opencode.vcsInfo",
            vcs: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取 VCS 信息失败:", error);
        context.postMessage({
            type: "opencode.vcsInfo",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取 Agent 列表
 */
const handleOpenCodeGetAgents = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取 Agent 列表");

    try {
        const result = await withRetry(() => context.openCodeService.getAgents());
        context.postMessage({
            type: "opencode.agents",
            agents: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取 Agent 列表失败:", error);
        context.postMessage({
            type: "opencode.agents",
            error: error instanceof Error ? error.message : String(error),
        });
    }
}

/**
 * 处理获取项目列表
 */
const handleOpenCodeListProjects = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取项目列表");

    try {
        const result = await context.openCodeService.listProjects();
        context.postMessage({
            type: "opencode.projects",
            projects: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取项目列表失败:", error);
        context.postMessage({
            type: "opencode.projects",
            error: error instanceof Error ? error.message : String(error),
        });
    }
}

/**
 * 处理获取会话列表
 */
const handleOpenCodeListSessions = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { limit, roots, search, forStartup, append, isLoadMore } = message as unknown as {
        limit?: number;
        roots?: boolean;
        search?: string;
        forStartup?: boolean;
        append?: boolean;  // 是否为追加模式（旧逻辑，保留兼容性）
        isLoadMore?: boolean;  // 是否为加载更多（新逻辑，参考 palot）
    };

    console.log("[OpenCodeHandler] 获取会话列表:", { limit, roots, search, forStartup, append, isLoadMore });

    try {
        // Phase 2: 跨 session 列举场景，使用 workspace-aware directory
        if (!context.openCodeService.cwd) {
            const directory = _ensureWorkDir(context);
            console.log("[OpenCodeHandler] 设置工作目录:", directory);
            context.openCodeService.setCwd(directory);
        }

        const result = await context.openCodeService.listSessions({ limit, roots, search });
        context.postMessage({
            type: "opencode.sessions",
            sessions: result,
            forStartup,  // 传递 forStartup 标记，前端用于判断是否是启动时的请求
            append,  // 传递 append 标记，前端用于判断是否是追加模式（旧逻辑）
            isLoadMore,  // 传递 isLoadMore 标记，前端用于判断是否是加载更多（新逻辑）
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取会话列表失败:", error);
        context.postMessage({
            type: "opencode.sessions",
            error: error instanceof Error ? error.message : String(error),
            forStartup,
            append,
            isLoadMore,
        });
    }
}

/**
 * 处理获取会话状态
 */
const handleOpenCodeGetSessionStatuses = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取会话状态");

    try {
        const result = await withRetry(() => context.openCodeService.getSessionStatuses());
        context.postMessage({
            type: "opencode.sessionStatuses",
            statuses: result,
        });
    } catch (error) {
        // 服务器重启/切换期间 fetch 失败是正常的，不作为严重错误处理
        console.warn("[OpenCodeHandler] 获取会话状态失败（服务器可能正在重启）:", error);
        context.postMessage({
            type: "opencode.sessionStatuses",
            statuses: {},
        });
    }
}

/**
 * 处理获取会话消息
 */
const handleOpenCodeGetSessionMessages = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, limit, prepend } = message as unknown as {
        sessionId: string;
        limit?: number;  // 限制返回的消息数量
        prepend?: boolean;  // 是否为加载更早消息（追加到前面）
    };

    if (!sessionId) {
        console.error("[OpenCodeHandler] 获取会话消息失败: 缺少 sessionId");
        return;
    }

    console.log("[OpenCodeHandler] 获取会话消息:", sessionId, "limit:", limit, "prepend:", prepend);

    try {
        const result = await context.openCodeService.getSessionMessages(sessionId, limit);
        context.postMessage({
            type: "opencode.sessionMessages",
            sessionId,
            messages: result,
            prepend,  // 传递 prepend 标记，前端用于判断是否是加载更早消息
        });
    } catch (error) {
        const errMsg = error instanceof Error ? error.message : String(error);
        // NotFoundError 表示 session 已被 OpenCode server GC（幽灵 session），清理并通知前端
        if (errMsg.includes("NotFoundError") || errMsg.includes("Session not found")) {
            console.warn("[OpenCodeHandler] 会话已被 GC，清理幽灵 session:", sessionId);
            context.postMessage({
                type: "opencode.sessionDeleted",
                sessionId,
            });
            return;
        }
        console.error("[OpenCodeHandler] 获取会话消息失败:", error);
        context.postMessage({
            type: "opencode.sessionMessages",
            sessionId,
            error: errMsg,
            prepend,
        });
    }
};

/**
 * 处理删除会话
 */
const handleOpenCodeDeleteSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as {
        sessionId: string;
    };

    if (!sessionId) {
        console.error("[OpenCodeHandler] 删除会话失败: 缺少 sessionId");
        return;
    }

    console.log("[OpenCodeHandler] 删除会话:", sessionId);

    try {
        await context.openCodeService.deleteSession(sessionId);
        // 同步删除 binding，防止已删除的 session 在重启后复活
        try {
            await context.openCodeService.sessionBindings.removeBinding(sessionId);
        } catch (bindErr) {
            console.warn("[OpenCodeHandler] 删除 binding 失败（不影响主流程）:", bindErr);
        }
        context.postMessage({
            type: "opencode.sessionDeleted",
            sessionId,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 删除会话失败:", error);
        context.postMessage({
            type: "opencode.sessionDeleted",
            sessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理清空会话（删除当前会话并创建新会话）
 * 使用 opencode/sdk 实现
 */
const handleOpenCodeClearSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as {
        sessionId: string;
    };

    if (!sessionId) {
        console.error("[OpenCodeHandler] 清空会话失败: 缺少 sessionId");
        return;
    }

    console.log("[OpenCodeHandler] 清空会话（删除并新建）:", sessionId);

    try {
        // 步骤 1: 静默删除当前会话（不触发 sessionDeleted 事件）
        await context.openCodeService.deleteSessionSilent(sessionId);
        console.log("[OpenCodeHandler] 旧会话已静默删除:", sessionId);

        // 步骤 2: Phase 2 — 通过 sessionId 路由到正确的 workspace
        const directory = await ensureCwdForSession(context, sessionId);

        // 步骤 3: 【关键修复】先设置项目路径，确保配置文件能被正确读取
        if (context.openCodeConfigService) {
            context.openCodeConfigService.setProjectRoot(directory);
            console.log("[OpenCodeHandler] 已设置项目路径:", directory);
        }

        // 步骤 4: 获取权限规则集
        let permissionRuleset;
        if (context.openCodeConfigService) {
            permissionRuleset = await context.openCodeConfigService.buildPermissionRuleset();
            console.log("[OpenCodeHandler] 应用权限规则集:", permissionRuleset);
        }

        // 步骤 5: 创建新会话
        const newSessionId = await context.openCodeService.createSession(directory, permissionRuleset);
        context.openCodeService.setSessionId(newSessionId);
        console.log("[OpenCodeHandler] 新会话已创建:", newSessionId);

        // 步骤 6: 通知前端
        context.postMessage({
            type: "opencode.sessionCleared",
            oldSessionId: sessionId,
            sessionId: newSessionId,
            directory,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 清空会话失败:", error);
        context.postMessage({
            type: "opencode.sessionCleared",
            oldSessionId: sessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理重命名会话
 */
const handleOpenCodeRenameSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, title } = message as unknown as {
        sessionId: string;
        title: string;
    };

    if (!sessionId || !title) {
        console.error("[OpenCodeHandler] 重命名会话失败: 缺少 sessionId 或 title");
        return;
    }

    console.log("[OpenCodeHandler] 重命名会话:", sessionId, "新标题:", title);

    try {
        await context.openCodeService.renameSession(sessionId, title);
        context.postMessage({
            type: "opencode.sessionRenamed",
            sessionId,
            title,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 重命名会话失败:", error);
        context.postMessage({
            type: "opencode.sessionRenamed",
            sessionId,
            title,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取会话详情
 */
const handleOpenCodeGetSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as {
        sessionId: string;
    };

    if (!sessionId) {
        console.error("[OpenCodeHandler] 获取会话详情失败: 缺少 sessionId");
        return;
    }

    console.log("[OpenCodeHandler] 获取会话详情:", sessionId);

    try {
        const session = await context.openCodeService.getSession(sessionId);
        context.postMessage({
            type: "opencode.sessionInfo",
            sessionId,
            session,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取会话详情失败:", error);
        context.postMessage({
            type: "opencode.sessionInfo",
            sessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取会话文件差异
 */
const handleOpenCodeGetSessionDiff = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as {
        sessionId: string;
    };

    if (!sessionId) {
        console.error("[OpenCodeHandler] 获取文件差异失败: 缺少 sessionId");
        return;
    }

    console.log("[OpenCodeHandler] 获取会话文件差异:", sessionId);

    try {
        const diffs = await context.openCodeService.getSessionDiff(sessionId);
        context.postMessage({
            type: "opencode.sessionDiff",
            sessionId,
            diffs,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取文件差异失败:", error);
        context.postMessage({
            type: "opencode.sessionDiff",
            sessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理设置选中的模型
 */
const handleOpenCodeSetSelectedModel = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { model } = message as unknown as {
        model?: { providerID: string; modelID: string; variant?: string };
    };

    if (!model) {
        console.warn("[OpenCodeHandler] setSelectedModel: no model provided");
        return;
    }

    console.log("[OpenCodeHandler] 设置选中模型:", JSON.stringify(model));

    // 保存到 globalState，以便在 webview 重新加载时恢复
    try {
        await context.extensionContext.globalState.update(
            "opencode.selectedModel",
            model
        );
        console.log("[OpenCodeHandler] 已保存 selectedModel 到 globalState");

        // 验证保存是否成功
        const saved = context.extensionContext.globalState.get("opencode.selectedModel");
        console.log("[OpenCodeHandler] 验证保存结果:", JSON.stringify(saved));
    } catch (error) {
        console.error("[OpenCodeHandler] 保存 selectedModel 失败:", error);
    }
};

/**
 * 处理设置选中的 Agent
 */
const handleOpenCodeSetSelectedAgent = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    const { agent } = message as unknown as { agent?: string };

    console.log("[OpenCodeHandler] 设置选中 Agent:", agent);
    // Agent 选择是前端状态，不需要同步到后端
};

/**
 * 处理获取当前连接状态
 */
const handleOpenCodeGetConnectionStatus = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取当前连接状态");
    const status = context.openCodeService.connectionStatus;
    context.postMessage({
        type: "opencode.connectionStatusChanged",
        status,
    });
};

/**
 * 处理获取命令列表
 */
const handleOpenCodeGetCommands = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取命令列表");

    try {
        const result = await context.openCodeService.getCommands();
        console.log("[OpenCodeHandler] 命令列表获取成功:", result?.length || 0, "个命令");
        context.postMessage({
            type: "opencode.commands",
            commands: result || [],
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取命令列表失败:", error);
        // 发送空数组，同时包含错误信息
        context.postMessage({
            type: "opencode.commands",
            commands: [],
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理执行命令
 * 服务器端命令如 /init、/review 或用户定义的 skill 命令
 *
 * @param isSkill - 是否为 skill 命令（skill 命令会添加系统提示词）
 * @param promptMode - 提示词模式（仅当 isSkill 为 true 时有效，可选 "build" | "plan"）
 */
const handleOpenCodeExecuteCommand = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, command, args, isSkill, promptMode } = message as unknown as {
        sessionId: string;
        command: string;
        args?: string;
        isSkill?: boolean;
        promptMode?: "build" | "plan";
    };

    if (!sessionId || !command) {
        console.error("[OpenCodeHandler] Invalid executeCommand request:", message);
        return;
    }

    console.log("[OpenCodeHandler] 执行命令:", { sessionId, command, args, isSkill, promptMode });

    try {
        await context.openCodeService.executeCommand(
            sessionId,
            command,
            args || "",
            isSkill ?? false,
            promptMode,
        );
        context.postMessage({
            type: "opencode.commandExecuted",
            command,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 执行命令失败:", error);
        context.postMessage({
            type: "opencode.commandExecuted",
            command,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理文件搜索
 * 使用 OpenCode 的 find.files API 搜索项目中的文件
 */
const handleOpenCodeFindFiles = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { query } = message as unknown as { query: string };

    if (!query) {
        console.error("[OpenCodeHandler] Invalid findFiles request: missing query");
        context.postMessage({
            type: "opencode.filesFound",
            files: [],
            error: "缺少搜索查询",
        });
        return;
    }

    console.log("[OpenCodeHandler] 搜索文件:", query);

    try {
        const files = await context.openCodeService.findFiles(query);
        context.postMessage({
            type: "opencode.filesFound",
            files,
            query,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 文件搜索失败:", error);
        context.postMessage({
            type: "opencode.filesFound",
            files: [],
            query,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取skills列表
 */
const handleOpenCodeGetSkills = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取skills列表");

    try {
        // 获取 SDK skills（SDK 会自动读取 ~/.config/opencode/skills/ 目录）
        const serverSkills = await context.openCodeService.getSkills();

        // 标记内置 skills（通过检查 .builtin 标记文件）
        const allSkills = serverSkills.map((skill: { name: string; description: string; location?: string }) => {
            const isBuiltIn = context.openCodeBuiltInSkillsService?.isBuiltInSkill(skill.location || "") || false;
            return {
                ...skill,
                isBuiltIn,
            };
        });

        const builtInCount = allSkills.filter((s: { isBuiltIn?: boolean }) => s.isBuiltIn).length;
        console.log("[OpenCodeHandler] 返回 skills 总数:", allSkills.length, "(内置:", builtInCount, ")");

        context.postMessage({
            type: "opencode.skills",
            skills: allSkills,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取skills列表失败:", error);
        context.postMessage({
            type: "opencode.skills",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理刷新内置 skills
 */
const handleOpenCodeRefreshBuiltInSkills = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 刷新内置 skills");

    try {
        if (!context.openCodeBuiltInSkillsService) {
            console.warn("[OpenCodeHandler] OpenCodeBuiltInSkillsService 未初始化");
            context.postMessage({
                type: "opencode.builtInSkillsRefreshed",
                skills: [],
                usedCache: false,
                error: "内置 skills 服务未初始化",
            });
            return;
        }

        const result = await context.openCodeBuiltInSkillsService.syncBuiltInSkills();
        console.log("[OpenCodeHandler] 内置 skills 同步完成:", result.skills.length, "usedCache:", result.usedCache);

        context.postMessage({
            type: "opencode.builtInSkillsRefreshed",
            skills: result.skills,
            usedCache: result.usedCache,
            error: result.error,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 刷新内置 skills 失败:", error);
        context.postMessage({
            type: "opencode.builtInSkillsRefreshed",
            skills: [],
            usedCache: false,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理加载 skill
 */
const handleOpenCodeLoadSkillFromPath = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { skillPath } = message as unknown as { skillPath: string };

    console.log("[OpenCodeHandler] 加载 skill:", skillPath);

    try {
        const result = await context.openCodeService.loadSkillFromPath(skillPath);
        context.postMessage({
            type: "opencode.skillLoaded",
            ...result,
        });
    } catch (error) {
        context.postMessage({
            type: "opencode.skillLoaded",
            success: false,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理选择 skill 文件夹（打开文件夹选择对话框）
 */
const handleOpenCodePickSkillFolder = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 打开 skill 文件夹选择对话框");

    try {
        const result = await vscode.window.showOpenDialog({
            canSelectFiles: false,
            canSelectFolders: true,
            canSelectMany: false,
            openLabel: "选择 Skill 文件夹",
            title: "选择 Skill 文件夹",
        });

        if (result && result.length > 0) {
            const selectedPath = result[0].fsPath;
            console.log("[OpenCodeHandler] 选择的文件夹:", selectedPath);
            context.postMessage({
                type: "opencode.skillPathPicked",
                path: selectedPath,
            });
        } else {
            // 用户取消选择
            context.postMessage({
                type: "opencode.skillPathPicked",
                path: null,
            });
        }
    } catch (error) {
        console.error("[OpenCodeHandler] 选择 skill 文件夹失败:", error);
        context.postMessage({
            type: "opencode.skillPathPicked",
            path: null,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理选择 skill zip 文件（打开文件选择对话框）
 */
const handleOpenCodePickSkillZip = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 打开 skill zip 文件选择对话框");

    try {
        const result = await vscode.window.showOpenDialog({
            canSelectFiles: true,
            canSelectFolders: false,
            canSelectMany: false,
            openLabel: "选择 Zip 包",
            title: "选择 Skill Zip 包",
            filters: {
                "Zip 包": ["zip"],
            },
        });

        if (result && result.length > 0) {
            const selectedPath = result[0].fsPath;
            console.log("[OpenCodeHandler] 选择的 zip 文件:", selectedPath);
            context.postMessage({
                type: "opencode.skillPathPicked",
                path: selectedPath,
            });
        } else {
            // 用户取消选择
            context.postMessage({
                type: "opencode.skillPathPicked",
                path: null,
            });
        }
    } catch (error) {
        console.error("[OpenCodeHandler] 选择 skill zip 文件失败:", error);
        context.postMessage({
            type: "opencode.skillPathPicked",
            path: null,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理删除 skill
 */
const handleOpenCodeDeleteSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { skillName } = message as unknown as { skillName: string };

    console.log("[OpenCodeHandler] 删除 skill:", skillName);

    try {
        const result = await context.openCodeService.deleteSkill(skillName);

        // 删除成功后释放实例，强制 SDK 重新加载 skills 列表
        if (result.success) {
            try {
                await context.openCodeService.disposeInstance();
                console.log("[OpenCodeHandler] 已释放实例，强制刷新 skills 缓存");
            } catch (disposeError) {
                console.warn("[OpenCodeHandler] 释放实例失败（不影响删除结果）:", disposeError);
            }
        }

        context.postMessage({
            type: "opencode.skillDeleted",
            skillName,
            ...result,
        });
    } catch (error) {
        context.postMessage({
            type: "opencode.skillDeleted",
            skillName,
            success: false,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理扫描目录批量加载 skills
 */
const handleOpenCodeScanSkillsDirectory = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { parentPath } = message as unknown as { parentPath: string };

    console.log("[OpenCodeHandler] 扫描目录批量加载 skills:", parentPath);

    try {
        const result = await context.openCodeService.scanAndLoadSkills(parentPath);
        context.postMessage({
            type: "opencode.skillsScanned",
            ...result,
        });
    } catch (error) {
        context.postMessage({
            type: "opencode.skillsScanned",
            success: false,
            loadedSkills: [],
            errors: [error instanceof Error ? error.message : String(error)],
        });
    }
};

/**
 * 处理会话压缩（compact 命令）
 * 参照 palot: 需要传递 providerID 和 modelID
 */
const handleOpenCodeCompactSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, model } = message as unknown as {
        sessionId?: string;
        model?: { providerID: string; modelID: string };
    };
    const currentSessionId = sessionId || context.openCodeService.sessionId;

    if (!currentSessionId) {
        console.warn("[OpenCodeHandler] Compact session requested but no session found");
        return;
    }

    console.log("[OpenCodeHandler] 压缩会话:", currentSessionId, "model:", model);

    try {
        await context.openCodeService.summarizeSession(currentSessionId, model);
        context.postMessage({
            type: "opencode.sessionCompacted",
            sessionId: currentSessionId,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 压缩会话失败:", error);
        context.postMessage({
            type: "opencode.sessionCompacted",
            sessionId: currentSessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理会话撤销（undo 命令）
 */
const handleOpenCodeUndoSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, messageId } = message as unknown as {
        sessionId?: string;
        messageId?: string;
    };
    const currentSessionId = sessionId || context.openCodeService.sessionId;

    if (!currentSessionId) {
        console.warn("[OpenCodeHandler] Undo session requested but no session found");
        return;
    }

    if (!messageId) {
        console.warn("[OpenCodeHandler] Undo session requested but no messageId provided");
        return;
    }

    console.log("[OpenCodeHandler] 撤销会话:", { currentSessionId, messageId });

    try {
        await context.openCodeService.revertSession(currentSessionId, messageId);
        context.postMessage({
            type: "opencode.sessionReverted",
            sessionId: currentSessionId,
            revertToMessageId: messageId,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 撤销会话失败:", error);
        context.postMessage({
            type: "opencode.sessionReverted",
            sessionId: currentSessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理会话重做（redo 命令）
 */
const handleOpenCodeRedoSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId } = message as unknown as { sessionId?: string };
    const currentSessionId = sessionId || context.openCodeService.sessionId;

    if (!currentSessionId) {
        console.warn("[OpenCodeHandler] Redo session requested but no session found");
        return;
    }

    console.log("[OpenCodeHandler] 重做会话:", currentSessionId);

    try {
        await context.openCodeService.unrevertSession(currentSessionId);
        context.postMessage({
            type: "opencode.sessionUnreverted",
            sessionId: currentSessionId,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 重做会话失败:", error);
        context.postMessage({
            type: "opencode.sessionUnreverted",
            sessionId: currentSessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理会话 fork（fork 命令）
 */
const handleOpenCodeForkSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, messageId } = message as unknown as {
        sessionId?: string;
        messageId?: string;
    };
    const currentSessionId = sessionId || context.openCodeService.sessionId;

    if (!currentSessionId) {
        console.warn("[OpenCodeHandler] Fork session requested but no session found");
        return;
    }

    // 获取工作目录
    const directory = context.openCodeService.cwd;
    console.log("[OpenCodeHandler] Fork 会话:", { currentSessionId, messageId, directory });

    try {
        const newSession = await context.openCodeService.forkSession(
            currentSessionId,
            messageId,
            directory || undefined
        );
        console.log("[OpenCodeHandler] Fork 成功，新会话:", newSession);
        context.postMessage({
            type: "opencode.sessionForked",
            sessionId: currentSessionId,
            newSessionId: newSession.id,
            newSession,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] Fork 会话失败:", error);
        context.postMessage({
            type: "opencode.sessionForked",
            sessionId: currentSessionId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理删除消息
 */
const handleOpenCodeDeleteMessage = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, messageId } = message as unknown as {
        sessionId: string;
        messageId: string;
    };

    if (!sessionId || !messageId) {
        console.error("[OpenCodeHandler] 删除消息失败: 缺少 sessionId 或 messageId");
        return;
    }

    console.log("[OpenCodeHandler] 删除消息:", { sessionId, messageId });

    try {
        await context.openCodeService.deleteMessage(sessionId, messageId);
        // 注意：不在这里发送确认消息，由 SSE 的 message.removed 事件触发
    } catch (error) {
        console.error("[OpenCodeHandler] 删除消息失败:", error);
        context.postMessage({
            type: "opencode.messageDeleted",
            sessionId,
            messageId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理删除消息部分
 */
const handleOpenCodeDeleteMessagePart = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { sessionId, messageId, partId } = message as unknown as {
        sessionId: string;
        messageId: string;
        partId: string;
    };

    if (!sessionId || !messageId || !partId) {
        console.error("[OpenCodeHandler] 删除消息部分失败: 缺少 sessionId、messageId 或 partId");
        return;
    }

    console.log("[OpenCodeHandler] 删除消息部分:", { sessionId, messageId, partId });

    try {
        await context.openCodeService.deleteMessagePart(sessionId, messageId, partId);
        // 注意：不在这里发送确认消息，由 SSE 的 message.part.removed 事件触发
    } catch (error) {
        console.error("[OpenCodeHandler] 删除消息部分失败:", error);
        context.postMessage({
            type: "opencode.messagePartDeleted",
            sessionId,
            messageId,
            partId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理释放项目实例（强制重新加载配置）
 * 当 MCP 配置、Skills 等发生变化时调用
 */
const handleOpenCodeDisposeInstance = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 释放项目实例");

    try {
        await context.openCodeService.disposeInstance();
        context.postMessage({
            type: "opencode.instanceDisposed",
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 释放项目实例失败:", error);
        context.postMessage({
            type: "opencode.instanceDisposed",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理释放所有项目实例（全局重新加载）
 */
const handleOpenCodeDisposeAllInstances = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 释放所有项目实例");

    try {
        await context.openCodeService.disposeAllInstances();
        context.postMessage({
            type: "opencode.allInstancesDisposed",
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 释放所有项目实例失败:", error);
        context.postMessage({
            type: "opencode.allInstancesDisposed",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理翻译请求（使用有道翻译 API）
 */
const handleOpenCodeTranslate = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { text } = message as unknown as { text: string };

    if (!text) {
        console.warn("[OpenCodeHandler] 翻译请求缺少文本");
        return;
    }

    console.log("[OpenCodeHandler] 翻译文本:", text.substring(0, 50) + "...");

    try {
        const translated = await context.openCodeService.translate(text);
        context.postMessage({
            type: "opencode.translated",
            original: text,
            translated,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 翻译失败:", error);
        // 翻译失败时返回原文
        context.postMessage({
            type: "opencode.translated",
            original: text,
            translated: text,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理获取 MCP 状态
 */
const handleOpenCodeGetMcpStatus = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取 MCP 状态");

    try {
        const result = await context.openCodeService.getMcpStatus();

        // 详细日志
        const serverNames = Object.keys(result || {});
        console.log("[OpenCodeHandler] MCP 状态结果:");
        console.log("  - 服务器数量:", serverNames.length);
        serverNames.forEach((name) => {
            const serverStatus = result[name];
            console.log(`  - ${name}: ${serverStatus.status}${serverStatus.error ? ` (错误: ${serverStatus.error})` : ""}`);
        });

        context.postMessage({
            type: "opencode.mcpStatus",
            status: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取 MCP 状态失败:", error);
        context.postMessage({
            type: "opencode.mcpStatus",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理连接 MCP 服务器
 */
const handleOpenCodeConnectMcp = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { name } = message as unknown as { name: string };

    if (!name) {
        console.error("[OpenCodeHandler] Invalid MCP connect request:", message);
        return;
    }

    console.log("[OpenCodeHandler] 连接 MCP 服务器:", name);

    try {
        await context.openCodeService.connectMcpServer(name);
        context.postMessage({
            type: "opencode.mcpConnected",
            name,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 连接 MCP 服务器失败:", error);
        context.postMessage({
            type: "opencode.mcpConnected",
            name,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理断开 MCP 服务器
 */
const handleOpenCodeDisconnectMcp = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { name } = message as unknown as { name: string };

    if (!name) {
        console.error("[OpenCodeHandler] Invalid MCP disconnect request:", message);
        return;
    }

    console.log("[OpenCodeHandler] 断开 MCP 服务器:", name);

    try {
        await context.openCodeService.disconnectMcpServer(name);
        context.postMessage({
            type: "opencode.mcpDisconnected",
            name,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 断开 MCP 服务器失败:", error);
        context.postMessage({
            type: "opencode.mcpDisconnected",
            name,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理添加 MCP 服务器
 *
 * 重要：添加MCP配置后，需要调用disposeInstance()来释放OpenCode SDK的项目实例缓存，
 * 这样AI在下次对话时才能获取到最新的MCP列表。
 */
const handleOpenCodeAddMcp = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { name, config, target } = message as unknown as {
        name: string;
        config: {
            type: "local" | "remote";
            command?: string[];
            environment?: Record<string, string>;
            url?: string;
            headers?: Record<string, string>;
            enabled?: boolean;
        };
        target?: "global" | "project";
    };

    if (!name || !config) {
        console.error("[OpenCodeHandler] Invalid MCP add request:", message);
        return;
    }

    // 默认保存到全局配置
    const configTarget = target || "global";
    console.log("[OpenCodeHandler] 添加 MCP 服务器:", name, config, "保存到:", configTarget);

    try {
        // 1. 将配置写入 opencode.json 文件
        const configService = context.openCodeConfigService;
        if (configService) {
            // 转换为配置文件格式
            const fileConfig =
                config.type === "local"
                    ? {
                          type: "local" as const,
                          command: config.command || [],
                          environment: config.environment,
                          enabled: config.enabled,
                      }
                    : {
                          type: "remote" as const,
                          url: config.url || "",
                          headers: config.headers,
                          enabled: config.enabled,
                      };

            await configService.updateMCPServer(name, fileConfig, configTarget);
            console.log("[OpenCodeHandler] MCP 配置已写入配置文件:", configTarget);
        } else {
            console.warn("[OpenCodeHandler] OpenCodeConfigService 未初始化，跳过配置文件写入");
        }

        // 2. 调用 OpenCode API 添加服务器
        await context.openCodeService.addMcpServer(name, config);

        // 3. 如果服务器已启用，尝试连接
        if (config.enabled !== false) {
            try {
                console.log("[OpenCodeHandler] 连接新添加的 MCP 服务器:", name);
                await context.openCodeService.connectMcpServer(name);
                console.log("[OpenCodeHandler] MCP 服务器", name, "连接命令已发送");
            } catch (connectError) {
                console.error("[OpenCodeHandler] 连接 MCP 服务器", name, "失败:", connectError);
            }
        }

        // 4. 【关键修复】释放OpenCode SDK的项目实例缓存
        // 这样AI在下次对话时才能获取到最新的MCP列表
        try {
            await context.openCodeService.disposeInstance();
            console.log("[OpenCodeHandler] 已释放项目实例，MCP配置变更将在下次对话中生效");
        } catch (disposeError) {
            // 释放实例失败不影响整体操作，只记录警告
            console.warn("[OpenCodeHandler] 释放项目实例失败:", disposeError);
        }

        context.postMessage({
            type: "opencode.mcpAdded",
            name,
            target: configTarget,
        });

        // 5. 获取真实的 MCP 连接状态并发送到前端
        try {
            const realStatus = await context.openCodeService.getMcpStatus();
            if (realStatus && realStatus[name]) {
                console.log("[OpenCodeHandler] MCP 服务器", name, "真实状态:", realStatus[name].status);
                context.postMessage({
                    type: "opencode.mcpStatus",
                    status: { [name]: realStatus[name] },
                });
            } else {
                // 如果无法获取状态，发送 connecting 状态
                context.postMessage({
                    type: "opencode.mcpStatus",
                    status: { [name]: { status: config.enabled !== false ? "connecting" : "disabled" } },
                });
            }
        } catch (statusError) {
            console.error("[OpenCodeHandler] 获取 MCP 状态失败:", statusError);
            // 获取状态失败时，发送 connecting 状态
            context.postMessage({
                type: "opencode.mcpStatus",
                status: { [name]: { status: config.enabled !== false ? "connecting" : "disabled" } },
            });
        }
    } catch (error) {
        console.error("[OpenCodeHandler] 添加 MCP 服务器失败:", error);
        context.postMessage({
            type: "opencode.mcpAdded",
            name,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理加载 MCP 配置文件
 */
const handleOpenCodeLoadMcpConfig = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 加载 MCP 配置文件");

    try {
        const configService = context.openCodeConfigService;
        if (!configService) {
            throw new Error("OpenCodeConfigService 未初始化");
        }

        // 先初始化项目配置（清理无效配置，将内置 MCP 写入全局配置）
        console.log("[OpenCodeHandler] 先初始化项目配置...");
        try {
            await configService.initializeProjectConfig();
            console.log("[OpenCodeHandler] 项目配置初始化完成");
        } catch (initError) {
            console.warn("[OpenCodeHandler] 项目配置初始化失败（继续加载）:", initError);
        }

        const result = await configService.loadConfigs();

        // 详细日志
        console.log("[OpenCodeHandler] MCP 配置加载结果:");
        console.log("  - 全局配置路径:", configService.getGlobalConfigPath());
        console.log("  - 项目配置路径:", configService.getProjectConfigPath());
        console.log("  - 是否有全局配置:", !!result.global);
        console.log("  - 是否有项目配置:", !!result.project);
        console.log("  - 合并后 MCP 服务器数量:", Object.keys(result.merged.mcp || {}).length);
        if (result.merged.mcp) {
            console.log("  - MCP 服务器列表:", Object.keys(result.merged.mcp));
        }

        // 自动连接已启用的 MCP 服务器（并行连接）
        if (result.merged.mcp && context.openCodeService.connectionStatus === "connected") {
            console.log("[OpenCodeHandler] 并行连接 MCP 服务器...");

            // 并行连接所有已启用的 MCP 服务器
            const connectionPromises = Object.entries(result.merged.mcp).map(async ([name, serverConfig]) => {
                const config = serverConfig as {
                    type: "local" | "remote";
                    enabled?: boolean;
                    command?: string[];
                    environment?: Record<string, string>;
                    url?: string;
                    headers?: Record<string, string>;
                };

                // 只连接已启用的服务器
                if (config.enabled !== false) {
                    try {
                        console.log(`[OpenCodeHandler] 添加并连接 MCP 服务器: ${name}`);
                        await context.openCodeService.addMcpServer(name, config);
                        await context.openCodeService.connectMcpServer(name);
                        console.log(`[OpenCodeHandler] MCP 服务器 ${name} 连接命令已发送`);
                    } catch (error) {
                        console.error(`[OpenCodeHandler] 连接 MCP 服务器 ${name} 失败:`, error);
                    }
                }
            });

            // 等待所有连接命令完成
            await Promise.all(connectionPromises);

            // 【关键修复】连接命令完成后，调用 getMcpStatus 获取真实的连接状态
            // 而不是假设连接成功就直接设置 "connected"
            console.log("[OpenCodeHandler] 连接命令完成，获取真实 MCP 状态...");
            try {
                const realStatus = await context.openCodeService.getMcpStatus();
                console.log("[OpenCodeHandler] MCP 真实状态:");
                Object.entries(realStatus || {}).forEach(([serverName, statusInfo]) => {
                    console.log(`  - ${serverName}: ${statusInfo.status}${statusInfo.error ? ` (错误: ${statusInfo.error})` : ""}`);
                });

                // 同时获取工具 ID 并按服务器分组
                let toolsByServer: Record<string, string[]> = {};
                try {
                    const toolIds = await context.openCodeService.getMcpToolIds();
                    for (const toolId of toolIds) {
                        const sep = toolId.indexOf("__");
                        if (sep > 0) {
                            const sName = toolId.substring(0, sep);
                            if (!toolsByServer[sName]) toolsByServer[sName] = [];
                            toolsByServer[sName].push(toolId);
                        }
                    }
                    console.log("[OpenCodeHandler] 工具按服务器分组:", toolsByServer);
                } catch (toolError) {
                    console.warn("[OpenCodeHandler] 获取工具 ID 失败:", toolError);
                }

                // 发送真实的 MCP 状态到前端（包含工具信息）
                if (Object.keys(realStatus || {}).length > 0) {
                    context.postMessage({
                        type: "opencode.mcpStatus",
                        status: realStatus,
                        tools: toolsByServer,
                    });
                }
            } catch (statusError) {
                console.error("[OpenCodeHandler] 获取 MCP 真实状态失败:", statusError);
                // 获取状态失败时，发送空状态，让前端保持 "connecting" 状态
            }
        } else if (result.merged.mcp) {
            // OpenCode 服务未连接，记录日志
            console.log("[OpenCodeHandler] OpenCode 服务未连接，跳过 MCP 服务器连接");
            console.log("  - 当前连接状态:", context.openCodeService.connectionStatus);
        }

        context.postMessage({
            type: "opencode.mcpConfigLoaded",
            config: result,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 加载 MCP 配置失败:", error);
        context.postMessage({
            type: "opencode.mcpConfigLoaded",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理保存 MCP 配置文件
 */
const handleOpenCodeSaveMcpConfig = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { config, target } = message as unknown as {
        config: OpenCodeConfig;
        target: "global" | "project";
    };

    console.log("[OpenCodeHandler] 保存 MCP 配置文件:", target);

    try {
        const configService = context.openCodeConfigService;
        if (!configService) {
            throw new Error("OpenCodeConfigService 未初始化");
        }

        if (target === "global") {
            await configService.saveGlobalConfig(config);
        } else {
            await configService.saveProjectConfig(config);
        }

        context.postMessage({
            type: "opencode.mcpConfigSaved",
            target,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 保存 MCP 配置失败:", error);
        context.postMessage({
            type: "opencode.mcpConfigSaved",
            target,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理更新单个 MCP 服务器配置
 *
 * 重要：更新MCP配置后，需要调用disposeInstance()来释放OpenCode SDK的项目实例缓存，
 * 这样AI在下次对话时才能获取到最新的MCP列表。
 */
const handleOpenCodeUpdateMcpServer = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { name, config, target } = message as unknown as {
        name: string;
        config: {
            type: "local";
            command?: string[];
            environment?: Record<string, string>;
            enabled?: boolean;
        } | {
            type: "remote";
            url?: string;
            headers?: Record<string, string>;
            enabled?: boolean;
        } | null;
        target: "global" | "project";
    };

    console.log("[OpenCodeHandler] 更新 MCP 服务器:", name, target);

    try {
        const configService = context.openCodeConfigService;
        if (!configService) {
            throw new Error("OpenCodeConfigService 未初始化");
        }

        // 内置 MCP 功能已禁用，所有 MCP 都保存到配置文件
        if (config) {
            await configService.updateMCPServer(name, config as Parameters<typeof configService.updateMCPServer>[1], target);
        }

        // 同时更新 OpenCode 后端
        // 【修复】无论启用还是禁用，都需要更新 OpenCode API 中的配置
        if (config) {
            // 更新 OpenCode API 中的 MCP 配置（包含 enabled 状态）
            await context.openCodeService.addMcpServer(name, config as Parameters<typeof context.openCodeService.addMcpServer>[1]);

            if (config.enabled !== false) {
                // 启用服务器时，尝试连接
                try {
                    console.log(`[OpenCodeHandler] 连接 MCP 服务器: ${name}`);
                    await context.openCodeService.connectMcpServer(name);
                    console.log(`[OpenCodeHandler] MCP 服务器 ${name} 连接命令已发送`);
                } catch (connectError) {
                    console.error(`[OpenCodeHandler] 连接 MCP 服务器 ${name} 失败:`, connectError);
                }
            } else {
                // 禁用服务器时，断开连接
                try {
                    console.log(`[OpenCodeHandler] 断开 MCP 服务器: ${name}`);
                    await context.openCodeService.disconnectMcpServer(name);
                    console.log(`[OpenCodeHandler] MCP 服务器 ${name} 断开命令已发送`);
                } catch (disconnectError) {
                    console.error(`[OpenCodeHandler] 断开 MCP 服务器 ${name} 失败:`, disconnectError);
                }
            }
        }

        // 【关键修复】释放OpenCode SDK的项目实例缓存
        // 这样AI在下次对话时才能获取到最新的MCP列表
        try {
            await context.openCodeService.disposeInstance();
            console.log("[OpenCodeHandler] 已释放项目实例，MCP配置变更将在下次对话中生效");
        } catch (disposeError) {
            // 释放实例失败不影响整体操作，只记录警告
            console.warn("[OpenCodeHandler] 释放项目实例失败:", disposeError);
        }

        // 发送更新确认消息
        context.postMessage({
            type: "opencode.mcpServerUpdated",
            name,
            target,
        });

        // 获取真实的 MCP 连接状态并发送到前端
        try {
            const realStatus = await context.openCodeService.getMcpStatus();
            if (realStatus && realStatus[name]) {
                console.log(`[OpenCodeHandler] MCP 服务器 ${name} 真实状态:`, realStatus[name].status);
                context.postMessage({
                    type: "opencode.mcpStatus",
                    status: { [name]: realStatus[name] },
                });
            } else {
                // 如果无法获取状态，发送 connecting 或 disabled 状态
                context.postMessage({
                    type: "opencode.mcpStatus",
                    status: { [name]: { status: config && config.enabled !== false ? "connecting" : "disabled" } },
                });
            }
        } catch (statusError) {
            console.error(`[OpenCodeHandler] 获取 MCP 状态失败:`, statusError);
            // 获取状态失败时，发送 connecting 或 disabled 状态
            context.postMessage({
                type: "opencode.mcpStatus",
                status: { [name]: { status: config && config.enabled !== false ? "connecting" : "disabled" } },
            });
        }
    } catch (error) {
        console.error("[OpenCodeHandler] 更新 MCP 服务器失败:", error);
        context.postMessage({
            type: "opencode.mcpServerUpdated",
            name,
            target,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理删除 MCP 服务器配置
 *
 * 重要：删除MCP配置后，需要调用disposeInstance()来释放OpenCode SDK的项目实例缓存，
 * 这样AI在下次对话时才能获取到最新的MCP列表。
 */
const handleOpenCodeDeleteMcpServer = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { name, target } = message as unknown as {
        name: string;
        target: "global" | "project";
    };

    console.log("[OpenCodeHandler] 删除 MCP 服务器:", name, target);

    try {
        // 内置 MCP 功能已禁用，所有 MCP 都可以删除

        // 1. 从配置文件中删除
        const configService = context.openCodeConfigService;
        if (configService) {
            await configService.updateMCPServer(name, null, target);
            console.log("[OpenCodeHandler] 已从配置文件中删除 MCP 服务器:", name);
        } else {
            console.warn("[OpenCodeHandler] OpenCodeConfigService 未初始化，跳过配置文件删除");
        }

        // 2. 从 OpenCode API 中删除（断开连接并移除）
        try {
            await context.openCodeService.disconnectMcpServer(name);
            console.log("[OpenCodeHandler] 已从 OpenCode API 断开 MCP 服务器:", name);
        } catch (apiError) {
            // API 删除失败不影响整体操作，只记录警告
            console.warn("[OpenCodeHandler] 从 OpenCode API 断开 MCP 服务器失败:", apiError);
        }

        // 3. 【关键修复】释放OpenCode SDK的项目实例缓存
        // 这样AI在下次对话时才能获取到最新的MCP列表
        try {
            await context.openCodeService.disposeInstance();
            console.log("[OpenCodeHandler] 已释放项目实例，MCP配置变更将在下次对话中生效");
        } catch (disposeError) {
            // 释放实例失败不影响整体操作，只记录警告
            console.warn("[OpenCodeHandler] 释放项目实例失败:", disposeError);
        }

        // 4. 直接发送删除确认消息，不再重新加载配置
        //    注意：不调用 loadConfigs() 来重新加载配置，
        //    因为配置文件监听器会检测到变更并触发 handleOpenCodeLoadMcpConfig，
        //    随后又会调用 importServers 来更新 store，导致已删除的服务器重新出现

        context.postMessage({
            type: "opencode.mcpServerDeleted",
            name,
            target,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 删除 MCP 服务器失败:", error);
        context.postMessage({
            type: "opencode.mcpServerDeleted",
            name,
            target,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

// ============================================================================
// Provider 认证相关处理器
// ============================================================================

/**
 * 处理获取 provider 认证方法
 */
const handleOpenCodeGetProviderAuthMethods = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[OpenCodeHandler] 获取 provider 认证方法");

    try {
        const authMethods = await context.openCodeService.getProviderAuthMethods();
        context.postMessage({
            type: "opencode.providerAuthMethods",
            authMethods,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 获取 provider 认证方法失败:", error);
        context.postMessage({
            type: "opencode.providerAuthMethods",
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理设置 provider API key
 */
const handleOpenCodeSetProviderApiKey = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { providerId, apiKey } = message as unknown as {
        providerId: string;
        apiKey: string;
    };

    if (!providerId || !apiKey) {
        console.error("[OpenCodeHandler] Invalid setProviderApiKey request:", message);
        context.postMessage({
            type: "opencode.providerAuthSet",
            providerId,
            success: false,
            error: "缺少 providerId 或 apiKey",
        });
        return;
    }

    console.log("[OpenCodeHandler] 设置 provider API key:", providerId);

    try {
        const rawSuccess = await context.openCodeService.setProviderApiKey(providerId, apiKey);
        // SDK 可能返回 undefined，统一转为布尔值
        const success = !!rawSuccess;
        const response = {
            type: "opencode.providerAuthSet",
            providerId,
            success,
        } as const;
        context.postMessage(response);
    } catch (error) {
        console.error("[OpenCodeHandler] 设置 provider API key 失败:", error);
        const response = {
            type: "opencode.providerAuthSet",
            providerId,
            success: false,
            error: error instanceof Error ? error.message : String(error),
        } as const;
        context.postMessage(response);
    }
};

/**
 * 处理启动 provider OAuth 授权流程
 */
const handleOpenCodeStartProviderOAuth = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { providerId, methodIndex } = message as unknown as {
        providerId: string;
        methodIndex?: number;
    };

    if (!providerId) {
        console.error("[OpenCodeHandler] Invalid startProviderOAuth request:", message);
        context.postMessage({
            type: "opencode.providerOAuthStarted",
            providerId,
            error: "缺少 providerId",
        });
        return;
    }

    console.log("[OpenCodeHandler] 启动 provider OAuth:", providerId);

    try {
        const result = await context.openCodeService.startProviderOAuth(providerId, methodIndex ?? 0);

        // 打开浏览器进行授权
        if (result.authorizationUrl) {
            await vscode.env.openExternal(vscode.Uri.parse(result.authorizationUrl));
        }

        context.postMessage({
            type: "opencode.providerOAuthStarted",
            providerId,
            authorizationUrl: result.authorizationUrl,
            instructions: result.instructions,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 启动 provider OAuth 失败:", error);
        context.postMessage({
            type: "opencode.providerOAuthStarted",
            providerId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理完成 provider OAuth 授权流程
 */
const handleOpenCodeCompleteProviderOAuth = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { providerId, methodIndex } = message as unknown as {
        providerId: string;
        methodIndex?: number;
    };

    if (!providerId) {
        console.error("[OpenCodeHandler] Invalid completeProviderOAuth request:", message);
        context.postMessage({
            type: "opencode.providerOAuthCompleted",
            providerId,
            success: false,
            error: "缺少 providerId",
        });
        return;
    }

    console.log("[OpenCodeHandler] 完成 provider OAuth:", providerId);

    try {
        const rawSuccess = await context.openCodeService.completeProviderOAuth(providerId, methodIndex ?? 0);
        context.postMessage({
            type: "opencode.providerOAuthCompleted",
            providerId,
            success: !!rawSuccess,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 完成 provider OAuth 失败:", error);
        context.postMessage({
            type: "opencode.providerOAuthCompleted",
            providerId,
            success: false,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * 处理更新 provider 配置（多字段配置）
 * 支持 Azure、Amazon Bedrock 等需要多个配置字段的 provider
 */
const handleOpenCodeUpdateProviderConfig = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { providerId, config } = message as unknown as {
        providerId: string;
        config: {
            auth?: { type: "api"; key: string };
            options?: Record<string, string>;
        };
    };

    if (!providerId) {
        console.error("[OpenCodeHandler] Invalid updateProviderConfig request:", message);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            success: false,
            error: "缺少 providerId",
        });
        return;
    }

    if (!config || (!config.auth && !config.options)) {
        console.error("[OpenCodeHandler] Invalid updateProviderConfig config:", config);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            success: false,
            error: "缺少配置内容",
        });
        return;
    }

    console.log("[OpenCodeHandler] 更新 provider 配置:", providerId, {
        hasAuth: !!config.auth,
        optionsKeys: config.options ? Object.keys(config.options) : [],
    });

    try {
        const rawSuccess = await context.openCodeService.updateProviderConfig(providerId, config);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            success: !!rawSuccess,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 更新 provider 配置失败:", error);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            success: false,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};


export const opencodeMessageHandlers = {
    // OpenCode 特定处理器
    "opencode.sendMessage": handleOpenCodeSendMessage,
    "opencode.createSession": handleOpenCodeCreateSession,
    "opencode.stopSession": handleOpenCodeStopSession,
    "opencode.sendNow": handleOpenCodeSendNow,
    "opencode.stopGeneration": handleOpenCodeStopGeneration,
    "opencode.respondPermission": handleOpenCodeRespondPermission,
    "opencode.respondQuestion": handleOpenCodeRespondQuestion,
    "opencode.answerToolQuestion": handleOpenCodeAnswerToolQuestion,
    "opencode.connect": handleOpenCodeConnect,
    "opencode.connectAndCreateSession": handleOpenCodeConnectAndCreateSession,
    "opencode.reconnect": handleOpenCodeReconnect,
    "opencode.getConnectionStatus": handleOpenCodeGetConnectionStatus,
    "opencode.getProviders": handleOpenCodeGetProviders,
    "opencode.refreshProviders": handleOpenCodeRefreshProviders,
    "opencode.getConfig": handleOpenCodeGetConfig,
    "opencode.getVcsInfo": handleOpenCodeGetVcsInfo,
    "opencode.getAgents": handleOpenCodeGetAgents,
    "opencode.listProjects": handleOpenCodeListProjects,
    "opencode.listSessions": handleOpenCodeListSessions,
    "opencode.getSessionStatuses": handleOpenCodeGetSessionStatuses,
    "opencode.getSessionMessages": handleOpenCodeGetSessionMessages,
    "opencode.deleteSession": handleOpenCodeDeleteSession,
    "opencode.clearSession": handleOpenCodeClearSession,
    "opencode.renameSession": handleOpenCodeRenameSession,
    "opencode.getSession": handleOpenCodeGetSession,
    "opencode.getSessionDiff": handleOpenCodeGetSessionDiff,
    "opencode.setSelectedModel": handleOpenCodeSetSelectedModel,
    "opencode.setSelectedAgent": handleOpenCodeSetSelectedAgent,

    // 命令和skills相关
    "opencode.getCommands": handleOpenCodeGetCommands,
    "opencode.executeCommand": handleOpenCodeExecuteCommand,
    "opencode.getSkills": handleOpenCodeGetSkills,
    "opencode.refreshBuiltInSkills": handleOpenCodeRefreshBuiltInSkills,
    "opencode.loadSkillFromPath": handleOpenCodeLoadSkillFromPath,
    "opencode.pickSkillFolder": handleOpenCodePickSkillFolder,
    "opencode.pickSkillZip": handleOpenCodePickSkillZip,
    "opencode.deleteSkill": handleOpenCodeDeleteSkill,
    "opencode.scanSkillsDirectory": handleOpenCodeScanSkillsDirectory,
    "opencode.findFiles": handleOpenCodeFindFiles,
    "opencode.compactSession": handleOpenCodeCompactSession,
    "opencode.undoSession": handleOpenCodeUndoSession,
    "opencode.redoSession": handleOpenCodeRedoSession,
    "opencode.forkSession": handleOpenCodeForkSession,
    "opencode.deleteMessage": handleOpenCodeDeleteMessage,
    "opencode.deleteMessagePart": handleOpenCodeDeleteMessagePart,
    "opencode.disposeInstance": handleOpenCodeDisposeInstance,
    "opencode.disposeAllInstances": handleOpenCodeDisposeAllInstances,

    // 翻译服务
    "opencode.translate": handleOpenCodeTranslate,

    // MCP 相关
    "opencode.getMcpStatus": handleOpenCodeGetMcpStatus,
    "opencode.connectMcp": handleOpenCodeConnectMcp,
    "opencode.disconnectMcp": handleOpenCodeDisconnectMcp,
    "opencode.addMcp": handleOpenCodeAddMcp,

    // MCP 配置文件相关
    "opencode.loadMcpConfig": handleOpenCodeLoadMcpConfig,
    "opencode.saveMcpConfig": handleOpenCodeSaveMcpConfig,
    "opencode.updateMcpServer": handleOpenCodeUpdateMcpServer,
    "opencode.deleteMcpServer": handleOpenCodeDeleteMcpServer,

    // Provider 认证相关
    "opencode.getProviderAuthMethods": handleOpenCodeGetProviderAuthMethods,
    "opencode.setProviderApiKey": handleOpenCodeSetProviderApiKey,
    "opencode.startProviderOAuth": handleOpenCodeStartProviderOAuth,
    "opencode.completeProviderOAuth": handleOpenCodeCompleteProviderOAuth,
    "opencode.updateProviderConfig": handleOpenCodeUpdateProviderConfig,

    // 会话模式切换
    "sessionModeChanged": handleSessionModeChanged,

    // Team 模式相关
    "getAvailableTeams": handleOpenCodeGetAvailableTeams,
    "enterTeam": handleOpenCodeEnterTeam,
    "exitTeam": handleOpenCodeExitTeam,

    // R4.5 M3-6：切 tab / HMAC 握手 / openTabs 恢复 bridge
    "getSessionHmacKey": handleGetSessionHmacKey,
    "getOpenTabsBindings": handleGetOpenTabsBindings,
    "removeSessionBinding": handleRemoveSessionBinding,
    "switchSession": handleSwitchSession,
    "abortSwitchSession": handleAbortSwitchSession,

    // R4.5 M4：user-allowlist 管理 + audit log
    "listUserAllowlist": handleListUserAllowlist,
    "addUserAllowlistEntry": handleAddUserAllowlistEntry,
    "removeUserAllowlistEntry": handleRemoveUserAllowlistEntry,
    "getAuditLogs": handleGetAuditLogs,
    "getPinCount": handleGetPinCount,
};

// ============================================================================
// R4.5 M4：user-allowlist 管理 + audit log handlers
// ============================================================================

async function handleListUserAllowlist(
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> {
    const { readUserAllowlist } = await import("../../services/teamAllowlist");
    try {
        const allow = await readUserAllowlist();
        _context.postMessage({
            type: "userAllowlistLoaded",
            allow: allow ? {
                skills: allow.skills ?? [],
                agents: allow.agents ?? [],
            } : { skills: [], agents: [] },
        });
    } catch (err) {
        _context.postMessage({
            type: "userAllowlistLoaded",
            error: err instanceof Error ? err.message : String(err),
            allow: { skills: [], agents: [] },
        });
    }
}

async function handleAddUserAllowlistEntry(
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> {
    const { readUserAllowlist, writeUserAllowlist } = await import("../../services/teamAllowlist");
    const { writeAuditLog } = await import("../../services/auditLog");
    const scope = message.scope as "skill" | "agent";
    const pattern = message.pattern as string;

    if (!scope || !pattern) {
        context.postMessage({
            type: "userAllowlistUpdated",
            error: "缺少 scope 或 pattern",
        });
        return;
    }

    try {
        const allow = await readUserAllowlist() ?? { version: 1, skills: [], agents: [] };
        const key = scope === "skill" ? "skills" : "agents";
        if (!allow[key]) allow[key] = [];
        if (!allow[key].includes(pattern)) {
            allow[key].push(pattern);
            await writeUserAllowlist(allow);
            await writeAuditLog({
                action: "allowlist_add",
                pattern,
                scope,
                triggeredBy: "user",
            });
        }
        context.postMessage({
            type: "userAllowlistUpdated",
            ok: true,
        });
    } catch (err) {
        context.postMessage({
            type: "userAllowlistUpdated",
            error: err instanceof Error ? err.message : String(err),
        });
    }
}

async function handleRemoveUserAllowlistEntry(
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> {
    const { readUserAllowlist, writeUserAllowlist } = await import("../../services/teamAllowlist");
    const { writeAuditLog } = await import("../../services/auditLog");
    const scope = message.scope as "skill" | "agent";
    const pattern = message.pattern as string;

    if (!scope || !pattern) {
        context.postMessage({ type: "userAllowlistUpdated", error: "缺少 scope 或 pattern" });
        return;
    }

    try {
        const allow = await readUserAllowlist() ?? { version: 1, skills: [], agents: [] };
        const key = scope === "skill" ? "skills" : "agents";
        if (allow[key]) {
            allow[key] = allow[key].filter((s: string) => s !== pattern);
            await writeUserAllowlist(allow);
            await writeAuditLog({
                action: "allowlist_remove",
                pattern,
                scope,
                triggeredBy: "user",
            });
        }
        context.postMessage({ type: "userAllowlistUpdated", ok: true });
    } catch (err) {
        context.postMessage({
            type: "userAllowlistUpdated",
            error: err instanceof Error ? err.message : String(err),
        });
    }
}

async function handleGetAuditLogs(
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> {
    const { readRecentAuditLogs } = await import("../../services/auditLog");
    try {
        const limit = typeof message.limit === "number" ? (message.limit as number) : 50;
        const logs = await readRecentAuditLogs(limit);
        context.postMessage({ type: "auditLogsLoaded", logs });
    } catch (err) {
        context.postMessage({
            type: "auditLogsLoaded",
            error: err instanceof Error ? err.message : String(err),
            logs: [],
        });
    }
}

async function handleGetPinCount(
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> {
    const { readUserAllowlist } = await import("../../services/teamAllowlist");
    try {
        const allow = await readUserAllowlist();
        const skillCount = (allow?.skills ?? []).length;
        const agentCount = (allow?.agents ?? []).length;
        _context.postMessage({
            type: "pinCountLoaded",
            count: skillCount + agentCount,
        });
    } catch {
        _context.postMessage({ type: "pinCountLoaded", count: 0 });
    }
}

/**
 * 发送用户标签到前端
 */
async function sendUserLabel(context: MessageHandlerContext): Promise<void> {
    const { fetchAndSendUserLabel } = await import("../utils/userLabelHelper");
    await fetchAndSendUserLabel(context);
}
