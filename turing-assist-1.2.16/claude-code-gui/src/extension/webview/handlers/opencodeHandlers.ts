/**
 * OpenCode Message Handlers
 *
 * 消息处理器实现，专门用于处理 OpenCode 相关的消息
 *
 * @module webview/handlers/opencodeHandlers
 */

import * as vscode from "vscode";
import type { OpenCodeConfig } from "../../services/OpenCodeConfigService";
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
 * 确保 OpenCodeService 有工作目录设置
 * 如果没有设置，则从 VS Code 工作区获取
 */
function ensureCwd(context: MessageHandlerContext): void {
    if (!context.openCodeService.cwd) {
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();
        console.log("[OpenCodeHandler] 设置工作目录:", directory);
        context.openCodeService.setCwd(directory);
    }
}

// ============================================================================
// OpenCode Message Handlers
// ============================================================================

/**
 * 处理 OpenCode 发送消息
 */
const handleOpenCodeSendMessage = requireLogin(async (
    message: WebviewMessage,
    context: MessageHandlerContext,
) => {
    const { sessionId, content, files, model, agent, variant } = message as unknown as {
        sessionId: string;
        content?: string;
        files?: Array<{ type: "file"; url: string; mediaType?: string; filename?: string }>;
        model?: { providerID: string; modelID: string };
        agent?: string;
        variant?: string;
    };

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

    console.log("[OpenCodeHandler] 发送消息:", {
        sessionId,
        contentLength: content?.length || 0,
        filesCount: files?.length || 0,
        model,
        agent,
        variant,
        promptMode,
    });

    try {
        await context.openCodeService.sendMessage(sessionId, content || "", model, agent, variant, files, promptMode);
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to send message:", error);
        context.postMessage({
            type: "opencode.error",
            error: error instanceof Error ? error.message : String(error),
        });
    }
});

/**
 * 处理创建 OpenCode 会话
 */
const handleOpenCodeCreateSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
    const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();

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
        console.error("[OpenCodeHandler] Failed to stop session:", error);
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
        // 获取工作目录
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        const workDir = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();
        console.log("[OpenCodeHandler] workDir:", workDir);

        // 调用 VS Code 命令获取 teams
        console.log("[OpenCodeHandler] calling cannbot.getAvailableTeams command...");
        const result = await vscode.commands.executeCommand<{
            success: boolean;
            teams?: Array<{
                name: string;
                displayName: string;
                description: string;
            }>;
            error?: string;
        }>("cannbot.getAvailableTeams", workDir);

        console.log("[OpenCodeHandler] command result:", JSON.stringify(result));

        if (!result?.success) {
            console.log("[OpenCodeHandler] command failed:", result?.error);
            throw new Error(result?.error || "获取 teams 失败");
        }

        console.log("[OpenCodeHandler] teams count:", result.teams?.length);

        context.postMessage({
            type: "availableTeams",
            teams: result.teams,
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
        // 获取工作目录
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        const workDir = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();

        // 调用 enterTeamMode
        await context.openCodeService.enterTeamMode(teamName, workDir);

        // 获取 team 目录
        const teamDirResult = await vscode.commands.executeCommand<{
            success: boolean;
            teamDir?: string;
            error?: string;
        }>("cannbot.getTeamDir", workDir, teamName);

        if (!teamDirResult?.success || !teamDirResult.teamDir) {
            throw new Error(teamDirResult?.error || "获取 Team 目录失败");
        }

        context.postMessage({
            type: "teamEntered",
            teamName,
            teamDir: teamDirResult.teamDir,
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
    console.log("[OpenCodeHandler] 退出 Team 模式");

    try {
        // 调用 exitTeamMode
        await context.openCodeService.exitTeamMode();

        context.postMessage({
            type: "teamExited",
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 退出 Team 模式失败:", error);
        context.postMessage({
            type: "teamExited",
            error: error instanceof Error ? error.message : String(error),
        });
    }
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
    const { sessionId } = message as unknown as { sessionId?: string };
    const currentSessionId = sessionId || context.openCodeService.sessionId;

    if (!currentSessionId) {
        console.warn("[OpenCodeHandler] Stop generation requested but no session found");
        return;
    }

    console.log("[OpenCodeHandler] Stopping generation for session:", currentSessionId);

    try {
        await context.openCodeService.stopSession(currentSessionId);
        context.postMessage({
            type: "opencode.generationStopped",
            sessionId: currentSessionId,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] Failed to stop generation:", error);
    }
};

/**
 * 处理连接并创建 OpenCode 会话
 * 自动启动 OpenCode 服务器（如果需要），然后创建会话
 */
const handleOpenCodeConnectAndCreateSession = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
    const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();

    console.log("[OpenCodeHandler] === 开始处理 connectAndCreateSession ===");
    console.log("[OpenCodeHandler] 工作目录:", directory);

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
        const result = await withRetry(() => context.openCodeService.getConfig());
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
        const result = await withRetry(() => context.openCodeService.getVcsInfo());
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
        // 如果 OpenCodeService 没有设置工作目录，先设置它
        if (!context.openCodeService.cwd) {
            const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
            const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();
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
        ensureCwd(context);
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
        console.error("[OpenCodeHandler] 获取会话消息失败:", error);
        context.postMessage({
            type: "opencode.sessionMessages",
            sessionId,
            error: error instanceof Error ? error.message : String(error),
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

        // 步骤 2: 获取工作目录
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        const directory = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();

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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);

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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);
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
        ensureCwd(context);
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
            error: "缺少 providerId 或 apiKey",
        });
        return;
    }

    console.log("[OpenCodeHandler] 设置 provider API key:", providerId);

    try {
        ensureCwd(context);
        const success = await context.openCodeService.setProviderApiKey(providerId, apiKey);
        context.postMessage({
            type: "opencode.providerAuthSet",
            providerId,
            success,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 设置 provider API key 失败:", error);
        context.postMessage({
            type: "opencode.providerAuthSet",
            providerId,
            error: error instanceof Error ? error.message : String(error),
        });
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
        ensureCwd(context);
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
            error: "缺少 providerId",
        });
        return;
    }

    console.log("[OpenCodeHandler] 完成 provider OAuth:", providerId);

    try {
        ensureCwd(context);
        const success = await context.openCodeService.completeProviderOAuth(providerId, methodIndex ?? 0);
        context.postMessage({
            type: "opencode.providerOAuthCompleted",
            providerId,
            success,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 完成 provider OAuth 失败:", error);
        context.postMessage({
            type: "opencode.providerOAuthCompleted",
            providerId,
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
            error: "缺少 providerId",
        });
        return;
    }

    if (!config || (!config.auth && !config.options)) {
        console.error("[OpenCodeHandler] Invalid updateProviderConfig config:", config);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            error: "缺少配置内容",
        });
        return;
    }

    console.log("[OpenCodeHandler] 更新 provider 配置:", providerId, {
        hasAuth: !!config.auth,
        optionsKeys: config.options ? Object.keys(config.options) : [],
    });

    try {
        ensureCwd(context);
        const success = await context.openCodeService.updateProviderConfig(providerId, config);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            success,
        });
    } catch (error) {
        console.error("[OpenCodeHandler] 更新 provider 配置失败:", error);
        context.postMessage({
            type: "opencode.providerConfigUpdated",
            providerId,
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

export const opencodeMessageHandlers = {
    // OpenCode 特定处理器
    "opencode.sendMessage": handleOpenCodeSendMessage,
    "opencode.createSession": handleOpenCodeCreateSession,
    "opencode.stopSession": handleOpenCodeStopSession,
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
};

/**
 * 发送用户标签到前端
 */
async function sendUserLabel(context: MessageHandlerContext): Promise<void> {
    const { fetchAndSendUserLabel } = await import("../utils/userLabelHelper");
    await fetchAndSendUserLabel(context);
}