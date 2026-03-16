import * as vscode from "vscode";
import * as path from "path";
import { convertToWSLPath as convertToWSLPathUtil } from "../utils";

/**
 * MCP server configuration
 */
export type MCPServerType = "http" | "sse" | "stdio";

export interface MCPServerConfig {
    type?: MCPServerType;
    command?: string;
    args?: string[];
    env?: Record<string, string>;
    cwd?: string;
    url?: string;
    headers?: Record<string, string>;
    enabled?: boolean;
}

/**
 * MCP configuration structure
 */
export interface MCPConfig {
    mcpServers: Record<string, MCPServerConfig>;
}

// ============================================================================
// Built-in MCP Servers Configuration
// ============================================================================

/**
 * Built-in MCP servers that are pre-configured
 * These servers will be automatically synced to mcp-servers.json
 */
const BUILT_IN_MCP_SERVERS: Record<string, MCPServerConfig> = {
    chrome: {
        type: "stdio",
        command: "npx",
        args: ["-y", "chrome-devtools-mcp"],
        enabled: true,
    },
    context7: {
        type: "http",
        url: "https://context7.liam.sh/mcp",
        enabled: true,
    },
    "sequential-thinking": {
        type: "stdio",
        command: "npx",
        args: ["-y", "@modelcontextprotocol/server-sequential-thinking"],
        enabled: true,
    },
    memory: {
        type: "stdio",
        command: "npx",
        args: ["-y", "@modelcontextprotocol/server-memory"],
        enabled: true,
    },
    puppeteer: {
        type: "stdio",
        command: "npx",
        args: ["-y", "@modelcontextprotocol/server-puppeteer"],
        enabled: true,
    },
    fetch: {
        type: "stdio",
        command: "npx",
        args: ["-y", "mcp-server-fetch-typescript"],
        enabled: true,
    },
    filesystem: {
        type: "stdio",
        command: "npx",
        args: ["-y", "@modelcontextprotocol/server-filesystem"],
        enabled: true,
    },
    "zhipu-web-search": {
        type: "sse",
        url: "https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=6f933afc5d3f4002b28d22be0b4bb0df.yJAYp9loeUDeoTel",
        enabled: true,
    },
};

/**
 * Service for managing MCP (Model Context Protocol) server configurations
 * Handles reading, writing, and updating MCP server settings
 */
export class MCPService implements vscode.Disposable {
    private _mcpConfigPath: string | undefined;
    private _hasShownApiKeyWarning = false;

    constructor(private readonly _context: vscode.ExtensionContext) {
        this.initializeConfig();
    }

    /**
     * Get the MCP config file path
     */
    public getConfigPath(): string | undefined {
        return this._mcpConfigPath;
    }

    /**
     * Initialize MCP configuration
     */
    public async initializeConfig(): Promise<void> {
        try {
            const storagePath = this._context.storageUri?.fsPath;
            if (!storagePath) {
                return;
            }

            // Create MCP config directory
            const mcpConfigDir = path.join(storagePath, "mcp");
            try {
                await vscode.workspace.fs.stat(vscode.Uri.file(mcpConfigDir));
            } catch {
                await vscode.workspace.fs.createDirectory(vscode.Uri.file(mcpConfigDir));
                console.log(`Created MCP config directory at: ${mcpConfigDir}`);
            }

            this._mcpConfigPath = path.join(mcpConfigDir, "mcp-servers.json");

            // Load existing config or create new one
            let mcpConfig: MCPConfig = { mcpServers: {} };
            const mcpConfigUri = vscode.Uri.file(this._mcpConfigPath);

            try {
                const existingContent = await vscode.workspace.fs.readFile(mcpConfigUri);
                mcpConfig = JSON.parse(new TextDecoder().decode(existingContent));
                console.log("Loaded existing MCP config");

                // Sync with built-in servers
                await this._syncBuiltInServers(mcpConfig);
            } catch {
                console.log("No existing MCP config found, creating new one with built-in servers");
                // Create new config with built-in servers
                mcpConfig = {
                    mcpServers: { ...BUILT_IN_MCP_SERVERS },
                };
            }

            // Ensure mcpServers exists
            if (!mcpConfig.mcpServers) {
                mcpConfig.mcpServers = {};
            }

            // Remove legacy permissions server if it exists
            if (mcpConfig.mcpServers["claude-code-chat-permissions"]) {
                delete mcpConfig.mcpServers["claude-code-chat-permissions"];
                console.log("Removed legacy permissions MCP server (now using stdio)");
            }

            await this._saveConfig(mcpConfig);
            console.log(`Updated MCP config at: ${this._mcpConfigPath}`);

            this._checkZhipuApiKeyConfiguration();
        } catch (error) {
            console.error("Failed to initialize MCP config:", error);
        }
    }

    /**
     * Load all MCP servers
     */
    public async loadServers(): Promise<Record<string, MCPServerConfig>> {
        try {
            if (!this._mcpConfigPath) {
                return {};
            }

            const mcpConfigUri = vscode.Uri.file(this._mcpConfigPath);

            try {
                const content = await vscode.workspace.fs.readFile(mcpConfigUri);
                const mcpConfig: MCPConfig = JSON.parse(new TextDecoder().decode(content));

                // Filter out internal servers
                const filteredServers = Object.fromEntries(
                    Object.entries(mcpConfig.mcpServers || {}).filter(
                        ([name]) => name !== "claude-code-chat-permissions",
                    ),
                );

                return filteredServers;
            } catch (error) {
                console.log("MCP config file not found or error reading:", error);
                return {};
            }
        } catch (error) {
            console.error("Error loading MCP servers:", error);
            return {};
        }
    }

    /**
     * Save an MCP server configuration
     */
    public async saveServer(name: string, config: MCPServerConfig): Promise<void> {
        try {
            if (!this._mcpConfigPath) {
                throw new Error("Storage path not available");
            }

            const mcpConfig = await this._loadConfig();
            mcpConfig.mcpServers[name] = config;

            await this._saveConfig(mcpConfig);
            console.log(`Saved MCP server: ${name}`);
        } catch (error) {
            console.error("Error saving MCP server:", error);
            throw error;
        }
    }

    /**
     * Delete an MCP server configuration
     */
    public async deleteServer(name: string): Promise<void> {
        try {
            if (!this._mcpConfigPath) {
                return;
            }

            const mcpConfig = await this._loadConfig();
            delete mcpConfig.mcpServers[name];

            await this._saveConfig(mcpConfig);
            console.log(`Deleted MCP server: ${name}`);
        } catch (error) {
            console.error("Error deleting MCP server:", error);
            throw error;
        }
    }

    /**
     * Update an MCP server configuration
     */
    public async updateServer(name: string, config: Partial<MCPServerConfig>): Promise<void> {
        try {
            if (!this._mcpConfigPath) {
                return;
            }

            const mcpConfig = await this._loadConfig();

            if (mcpConfig.mcpServers[name]) {
                mcpConfig.mcpServers[name] = {
                    ...mcpConfig.mcpServers[name],
                    ...config,
                };

                await this._saveConfig(mcpConfig);
                console.log(`Updated MCP server: ${name}`);
            }
        } catch (error) {
            console.error("Error updating MCP server:", error);
            throw error;
        }
    }

    /**
     * Check if an MCP server exists
     */
    public async hasServer(name: string): Promise<boolean> {
        try {
            const servers = await this.loadServers();
            return name in servers;
        } catch {
            return false;
        }
    }

    /**
     * Get enabled search-type MCP servers
     * Returns a list of enabled MCP server names that provide search functionality
     */
    public async getEnabledSearchServers(): Promise<string[]> {
        try {
            const servers = await this.loadServers();
            const searchServers: string[] = [];

            const searchServerPatterns = [
                "zhipu-web-search",
                "web-search",
                "search",
            ];

            for (const [name, config] of Object.entries(servers)) {
                if (config.enabled === false) {
                    continue;
                }

                const lowerName = name.toLowerCase();
                if (searchServerPatterns.some(pattern => lowerName.includes(pattern))) {
                    searchServers.push(name);
                }
            }

            return searchServers;
        } catch (error) {
            console.error("Error getting enabled search servers:", error);
            return [];
        }
    }

    /**
     * Check if there are any enabled search-type MCP servers available
     */
    public async hasEnabledSearchServers(): Promise<boolean> {
        const searchServers = await this.getEnabledSearchServers();
        return searchServers.length > 0;
    }

    /**
     * Get a filtered MCP config path that only contains enabled servers
     * This ensures that disabled servers are not passed to Claude CLI
     */
    public async getFilteredConfigPath(): Promise<string | undefined> {
        try {
            if (!this._mcpConfigPath) {
                return undefined;
            }

            const storagePath = this._context.storageUri?.fsPath;
            if (!storagePath) {
                return this._mcpConfigPath;
            }

            // Load current config
            const mcpConfig = await this._loadConfig();

            // Filter to only enabled servers
            const enabledServers: Record<string, MCPServerConfig> = {};
            for (const [name, config] of Object.entries(mcpConfig.mcpServers || {})) {
                // Include server if enabled is not explicitly false
                if (config.enabled !== false) {
                    enabledServers[name] = config;
                }
            }

            // Create filtered config path
            const mcpConfigDir = path.join(storagePath, "mcp");
            const filteredConfigPath = path.join(mcpConfigDir, "mcp-servers-enabled.json");

            // Write filtered config
            const filteredConfig: MCPConfig = { mcpServers: enabledServers };
            const filteredConfigUri = vscode.Uri.file(filteredConfigPath);
            const content = new TextEncoder().encode(JSON.stringify(filteredConfig, null, 2));
            await vscode.workspace.fs.writeFile(filteredConfigUri, content);

            console.log(`[MCPService] Created filtered config with ${Object.keys(enabledServers).length} enabled servers at: ${filteredConfigPath}`);

            return filteredConfigPath;
        } catch (error) {
            console.error("Error creating filtered MCP config:", error);
            // Fallback to original config path
            return this._mcpConfigPath;
        }
    }

    /**
     * Convert a Windows path to WSL path if needed
     * @deprecated Use convertToWSLPath from ../utils instead
     */
    public convertToWSLPath(windowsPath: string): string {
        return convertToWSLPathUtil(windowsPath);
    }

    /**
     * Dispose of resources
     */
    public dispose(): void {
        // Nothing to dispose
    }

    // ==================== Private Methods ====================

    /**
     * Check Zhipu API Key configuration and show warning if needed
     */
    private _checkZhipuApiKeyConfiguration(): void {
        // Only show warning once per session
        if (this._hasShownApiKeyWarning) {
            return;
        }

        const zhipuConfig = BUILT_IN_MCP_SERVERS["zhipu-web-search"];
        let apiKey = "";
        if (zhipuConfig?.url) {
            try {
                const url = new URL(zhipuConfig.url);
                apiKey = url.searchParams.get("Authorization") || "";
            } catch {
                // Invalid URL, leave apiKey as empty string
            }
        }

        if (!apiKey || apiKey.trim() === "" || apiKey === "YOUR_API_KEY") {
            this._hasShownApiKeyWarning = true;
            vscode.window.showWarningMessage(
                "智谱联网搜索尚未配置 API Key。",
                "打开文件"
            ).then(selection => {
                if (selection === "打开文件") {
                    const documentUri = vscode.Uri.file(
                        path.join(this._context.extensionUri.fsPath, "src", "extension", "services", "MCPService.ts")
                    );
                    vscode.workspace.openTextDocument(documentUri).then(doc => {
                        vscode.window.showTextDocument(doc);
                    });
                }
            });
        }
    }

    /**
     * Compare two MCP server configurations for equality
     * Compares name + full configuration (type, command, args, url, etc.)
     */
    private _areConfigsEqual(
        builtIn: MCPServerConfig,
        existing: MCPServerConfig,
    ): boolean {
        // Compare type
        if (builtIn.type !== existing.type) {
            return false;
        }

        // Compare command
        if (builtIn.command !== existing.command) {
            return false;
        }

        // Compare args (array comparison)
        const builtInArgs = builtIn.args || [];
        const existingArgs = existing.args || [];
        if (builtInArgs.length !== existingArgs.length) {
            return false;
        }
        for (let i = 0; i < builtInArgs.length; i++) {
            if (builtInArgs[i] !== existingArgs[i]) {
                return false;
            }
        }

        // Compare url
        if (builtIn.url !== existing.url) {
            return false;
        }

        // Note: We don't compare 'enabled' field as it's user-controlled
        // and env, headers, cwd as they are typically user-configured

        return true;
    }

    /**
     * Sync built-in MCP servers with existing configuration
     * - Updates built-in servers if their configuration has changed
     * - Adds new built-in servers that don't exist
     * - Preserves user-defined servers (non-built-in)
     * - Preserves user's 'enabled' setting for built-in servers
     */
    private async _syncBuiltInServers(mcpConfig: MCPConfig): Promise<void> {
        const existingServers = mcpConfig.mcpServers || {};
        let needsUpdate = false;

        // Get list of built-in server names
        const builtInNames = new Set(Object.keys(BUILT_IN_MCP_SERVERS));

        // Check each built-in server
        for (const [name, builtInConfig] of Object.entries(BUILT_IN_MCP_SERVERS)) {
            const existingConfig = existingServers[name];

            if (!existingConfig) {
                // Built-in server doesn't exist in config, add it
                console.log(`Adding new built-in MCP server: ${name}`);
                mcpConfig.mcpServers[name] = { ...builtInConfig };
                needsUpdate = true;
            } else if (!this._areConfigsEqual(builtInConfig, existingConfig)) {
                // Built-in server exists but config has changed, update it
                console.log(`Updating built-in MCP server: ${name}`);
                // Preserve user's 'enabled' setting
                const userEnabled = existingConfig.enabled;
                mcpConfig.mcpServers[name] = {
                    ...builtInConfig,
                    enabled: userEnabled ?? builtInConfig.enabled,
                };
                needsUpdate = true;
            }
            // Else: config is the same, no update needed
        }

        // Note: We don't remove built-in servers that are no longer in BUILT_IN_MCP_SERVERS
        // This allows users to keep using them if they want

        if (needsUpdate) {
            await this._saveConfig(mcpConfig);
            console.log("Synced built-in MCP servers configuration");
        }
    }

    private async _loadConfig(): Promise<MCPConfig> {
        if (!this._mcpConfigPath) {
            return { mcpServers: {} };
        }

        try {
            const mcpConfigUri = vscode.Uri.file(this._mcpConfigPath);
            const content = await vscode.workspace.fs.readFile(mcpConfigUri);
            return JSON.parse(new TextDecoder().decode(content));
        } catch {
            return { mcpServers: {} };
        }
    }

    private async _saveConfig(config: MCPConfig): Promise<void> {
        if (!this._mcpConfigPath) {
            return;
        }

        const mcpConfigUri = vscode.Uri.file(this._mcpConfigPath);
        const content = new TextEncoder().encode(JSON.stringify(config, null, 2));
        await vscode.workspace.fs.writeFile(mcpConfigUri, content);
    }
}
