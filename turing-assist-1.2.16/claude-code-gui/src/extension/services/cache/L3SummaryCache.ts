/**
 * L3 Summary Cache
 *
 * Level 3 cache implementation for storing conversation summaries and key information
 * with intelligent extraction and compression.
 *
 * @module extension/services/cache/L3SummaryCache
 */

import { CompressedContext, KeyInfo } from "../ContextCompressor";

interface L3CacheEntry {
    summary: string; // Conversation summary
    keyInfo: KeyInfo; // Key information extracted
    compressedContext: CompressedContext; // Compressed context
    compressionLevel: "full" | "summary" | "keyinfo";
    lastAccessTime: number;
    accessCount: number;
    ttl: number; // Time-to-live in milliseconds
    createdAt: number; // Creation time for TTL calculations
    importanceScore: number; // Calculated importance based on content
}

/**
 * Conversation summary structure
 */
export interface ConversationSummary {
    id: string;
    summary: string;
    keyInfo: KeyInfo;
    tokenCount: number;
    lastMessagePreview: string;
    timestamp: number;
}

/**
 * Options for L3 cache entry
 */
export interface L3CacheOptions {
    ttl?: number; // Time-to-live in milliseconds
}

/**
 * Level 3 Summary Cache for storing conversation summaries and compressed contexts
 */
export class L3SummaryCache {
    private cache: Map<string, L3CacheEntry>;
    private maxSize: number;
    private currentSize: number;
    private stats: { hits: number; misses: number } = { hits: 0, misses: 0 };

    constructor(maxSize: number = 500) {
        this.cache = new Map();
        this.maxSize = maxSize;
        this.currentSize = 0;
    }

    /**
     * Store a conversation summary
     */
    storeSummary(sessionId: string, summary: ConversationSummary): void {
        const now = Date.now();
        const ttl = 7200000; // Default 2 hours for summaries
        const importanceScore = this.calculateImportanceScore(summary);

        const entry: L3CacheEntry = {
            summary: summary.summary,
            keyInfo: summary.keyInfo,
            compressedContext: {
                level: "summary",
                summary: summary.summary,
                keyInfo: summary.keyInfo,
                tokenCount: summary.tokenCount,
            },
            compressionLevel: "summary",
            lastAccessTime: now,
            accessCount: 1,
            ttl,
            createdAt: now,
            importanceScore,
        };

        // If cache is at max size, evict an entry before adding new one
        if (this.currentSize >= this.maxSize) {
            this.evictLowestPriorityEntry();
        }

        this.cache.set(sessionId, entry);
        this.currentSize++;
    }

    /**
     * Get compressed context for a session
     */
    getCompressedContext(sessionId: string): CompressedContext | null {
        const entry = this.cache.get(sessionId);

        if (!entry) {
            this.stats.misses++;
            return null;
        }

        // Check if the entry has expired
        if (Date.now() - entry.createdAt > entry.ttl) {
            this.cache.delete(sessionId);
            this.currentSize--;
            this.stats.misses++;
            return null;
        }

        // Update access stats
        entry.accessCount++;
        entry.lastAccessTime = Date.now();

        this.stats.hits++;
        return entry.compressedContext;
    }

    /**
     * Store compressed context directly
     */
    storeCompressedContext(
        sessionId: string,
        compressedContext: CompressedContext,
        options?: L3CacheOptions,
    ): void {
        const now = Date.now();
        const ttl = options?.ttl ?? 3600000; // Default 1 hour
        const importanceScore = this.calculateCompressedContextImportance(compressedContext);

        const entry: L3CacheEntry = {
            summary: compressedContext.summary || "",
            keyInfo: compressedContext.keyInfo || { codeSnippets: [], files: [], configs: {} },
            compressedContext,
            compressionLevel: compressedContext.level,
            lastAccessTime: now,
            accessCount: 1,
            ttl,
            createdAt: now,
            importanceScore,
        };

        // If cache is at max size, evict an entry before adding new one
        if (this.currentSize >= this.maxSize) {
            this.evictLowestPriorityEntry();
        }

        this.cache.set(sessionId, entry);
        this.currentSize++;
    }

    /**
     * Generate smart summary from conversation messages
     */
    generateSmartSummary(messages: any[]): ConversationSummary {
        // Extract key information from messages
        const keyInfo = this.extractKeyInfoFromMessages(messages);

        // Generate summary of the conversation
        const summary = this.createConversationSummary(messages);

        // Calculate token count (simplified)
        const tokenCount = this.estimateTokenCount(summary, keyInfo);

        // Get preview of the last message
        const lastMessagePreview = this.getLastMessagePreview(messages);

        return {
            id: `summary_${Date.now()}`, // Generate a unique ID
            summary,
            keyInfo,
            tokenCount,
            lastMessagePreview,
            timestamp: Date.now(),
        };
    }

    /**
     * Extract key information from conversation messages
     */
    private extractKeyInfoFromMessages(messages: any[]): KeyInfo {
        const codeSnippets: any[] = [];
        const files: string[] = [];
        const configs: Record<string, any> = {};

        for (const msg of messages) {
            if (typeof msg === "object" && msg.content) {
                const content =
                    typeof msg.content === "string" ? msg.content : JSON.stringify(msg.content);

                // Extract code blocks
                const codeBlocks = this.extractCodeBlocks(content);
                codeSnippets.push(...codeBlocks);

                // Extract file paths
                const filePaths = this.extractFilePaths(content);
                files.push(...filePaths);

                // Extract potential config-like structures (simplified)
                if (content.includes("{") && content.includes("}") && content.length < 500) {
                    try {
                        const potentialConfig = JSON.parse(content);
                        if (typeof potentialConfig === "object" && potentialConfig !== null) {
                            Object.assign(configs, potentialConfig);
                        }
                    } catch (e) {
                        // Not a valid JSON, continue
                    }
                }
            }
        }

        return {
            codeSnippets,
            files: Array.from(new Set(files)), // Remove duplicates
            configs,
        };
    }

    /**
     * Create a summary of the conversation
     */
    private createConversationSummary(messages: any[]): string {
        if (messages.length === 0) return "Empty conversation";

        // Count user and assistant messages properly
        const userMessages = messages.filter(
            (msg: any) =>
                msg.role === "user" ||
                msg.type === "userInput" ||
                (typeof msg === "object" && msg.role === "user"),
        ).length;

        const assistantMessages = messages.filter(
            (msg: any) =>
                msg.role === "assistant" ||
                msg.type === "output" ||
                (typeof msg === "object" && msg.role === "assistant"),
        ).length;

        let summary = `Conversation Summary:\n`;
        summary += `- ${userMessages} user messages\n`;
        summary += `- ${assistantMessages} assistant responses\n`;

        // Add context from recent messages
        const recentMessages = messages.slice(-3);
        summary += `\nRecent context:\n`;
        for (const msg of recentMessages) {
            let content = "";
            if (typeof msg === "object") {
                if (msg.content) {
                    content =
                        typeof msg.content === "string" ? msg.content : JSON.stringify(msg.content);
                } else if (msg.text) {
                    content = msg.text;
                } else if (msg.data) {
                    content = String(msg.data);
                }
            } else {
                content = String(msg);
            }

            // Limit the content to prevent summary from becoming too large
            const truncatedContent = this.truncateText(content, 100);

            if (msg.role === "user" || msg.type === "userInput") {
                summary += `- User: ${truncatedContent}\n`;
            } else if (msg.role === "assistant" || msg.type === "output") {
                summary += `- Assistant: ${truncatedContent}\n`;
            } else {
                summary += `- Message: ${truncatedContent}\n`;
            }
        }

        return summary;
    }

    /**
     * Extract code blocks from text
     */
    private extractCodeBlocks(text: string): any[] {
        const codeBlocks: any[] = [];
        const codeBlockRegex = /```(\w+)?\s*([^\n]*)\n([\s\S]*?)\n```/g;
        let match;

        while ((match = codeBlockRegex.exec(text)) !== null) {
            const language = match[1] || "plaintext";
            const fileName = match[2]?.trim() || undefined;
            const content = match[3];

            // Get context around the code block
            const contextStart = Math.max(0, match.index - 100);
            const contextEnd = Math.min(text.length, codeBlockRegex.lastIndex + 100);
            const context = text.substring(contextStart, contextEnd).replace(/\n/g, " ");

            codeBlocks.push({
                language,
                fileName,
                content,
                context,
                startLine: this.getLineNumberOfIndex(text, match.index),
            });
        }

        return codeBlocks;
    }

    /**
     * Extract file paths from text
     */
    private extractFilePaths(text: string): string[] {
        // Regex to match common file path patterns
        const filePathRegex =
            /(?:^|\s)([a-zA-Z]:\\[^:\n]*?\.\w+|\/[^:\n]*?\.\w+|[\w-]+\/[\w-]+\.?\w*)(?=\s|$)/g;
        const matches = text.match(filePathRegex) || [];
        return matches
            .map((match) => match.trim())
            .filter(
                (path) =>
                    // Filter out common false positives
                    !path.includes("http") && !path.includes("www") && !path.startsWith(":"),
            );
    }

    /**
     * Get line number for a character index
     */
    private getLineNumberOfIndex(text: string, index: number): number {
        return text.substring(0, index).split("\n").length;
    }

    /**
     * Truncate text to specified length
     */
    private truncateText(text: string, maxLength: number): string {
        if (!text) return "";
        if (text.length <= maxLength) return text;
        return text.substring(0, maxLength) + "...";
    }

    /**
     * Get preview of the last message
     */
    private getLastMessagePreview(messages: any[]): string {
        if (messages.length === 0) return "";

        const lastMsg = messages[messages.length - 1];
        let content = "";

        if (typeof lastMsg === "object") {
            if (lastMsg.content) {
                content =
                    typeof lastMsg.content === "string"
                        ? lastMsg.content
                        : JSON.stringify(lastMsg.content);
            } else if (lastMsg.text) {
                content = lastMsg.text;
            } else if (lastMsg.data) {
                content = String(lastMsg.data);
            }
        } else {
            content = String(lastMsg);
        }

        return this.truncateText(content, 100);
    }

    /**
     * Estimate token count for the summary and key info
     */
    private estimateTokenCount(summary: string, keyInfo: KeyInfo): number {
        // Simple estimation: 1 token per 4 characters
        let count = Math.ceil(summary.length / 4);

        // Add tokens for code snippets
        for (const snippet of keyInfo.codeSnippets) {
            count += Math.ceil(snippet.content.length / 4);
            count += Math.ceil(snippet.context.length / 4);
        }

        // Add tokens for files
        for (const file of keyInfo.files) {
            count += Math.ceil(file.length / 4);
        }

        // Add tokens for config keys (simplified)
        count += Object.keys(keyInfo.configs).length * 10;

        return count;
    }

    /**
     * Calculate importance score for a summary
     */
    private calculateImportanceScore(summary: ConversationSummary): number {
        let score = 0.5; // Base score

        // Boost score if code snippets are present (indicates technical discussion)
        if (summary.keyInfo.codeSnippets.length > 0) {
            score += 0.3;
        }

        // Boost score if file paths are present (indicates project-specific context)
        if (summary.keyInfo.files.length > 0) {
            score += 0.2;
        }

        // Normalize to 0-1 range
        return Math.min(score, 1.0);
    }

    /**
     * Calculate importance score for compressed context
     */
    private calculateCompressedContextImportance(context: CompressedContext): number {
        let score = 0.5; // Base score

        if (context.keyInfo?.codeSnippets && context.keyInfo.codeSnippets.length > 0) {
            score += 0.3;
        }

        if (context.keyInfo?.files && context.keyInfo.files.length > 0) {
            score += 0.2;
        }

        // Adjust score based on compression level
        if (context.level === "full") {
            score += 0.1; // Full context is more important
        } else if (context.level === "keyinfo") {
            score -= 0.1; // Key info only is less important
        }

        return Math.min(Math.max(score, 0), 1.0); // Clamp between 0 and 1
    }

    /**
     * Evict the lowest priority entry from the cache
     */
    private evictLowestPriorityEntry(): void {
        if (this.cache.size === 0) return;

        let lowestPriorityKey: string | null = null;
        let lowestPriorityScore = Number.POSITIVE_INFINITY;

        for (const [key, entry] of Array.from(this.cache.entries())) {
            // Calculate priority based on inverse importance and access patterns
            const recencyFactor = 1 - entry.lastAccessTime / Date.now(); // Older = lower score
            const frequencyFactor = 1 / (entry.accessCount + 1); // Less frequent = lower score
            const importanceFactor = 1 - entry.importanceScore; // Less important = lower score

            // Combined score - lower scores indicate items to evict
            const score = recencyFactor * 0.4 + frequencyFactor * 0.3 + importanceFactor * 0.3;

            if (score < lowestPriorityScore) {
                lowestPriorityScore = score;
                lowestPriorityKey = key;
            }
        }

        if (lowestPriorityKey) {
            this.cache.delete(lowestPriorityKey);
            this.currentSize--;
        }
    }

    /**
     * Get cache statistics
     */
    getStats(): {
        size: number;
        maxSize: number;
        utilization: number;
        hits: number;
        misses: number;
    } {
        return {
            size: this.currentSize,
            maxSize: this.maxSize,
            utilization: this.maxSize > 0 ? this.currentSize / this.maxSize : 0,
            hits: this.stats.hits,
            misses: this.stats.misses,
        };
    }

    /**
     * Clear the entire cache
     */
    clear(): void {
        this.cache.clear();
        this.currentSize = 0;
        this.stats = { hits: 0, misses: 0 };
    }

    /**
     * Cleanup expired entries
     */
    cleanupExpired(): void {
        const now = Date.now();
        const expiredKeys: string[] = [];

        for (const [key, entry] of Array.from(this.cache.entries())) {
            if (now - entry.createdAt > entry.ttl) {
                expiredKeys.push(key);
            }
        }

        for (const key of expiredKeys) {
            this.cache.delete(key);
            this.currentSize--;
        }
    }

    /**
     * Get all session IDs in the cache
     */
    getSessionIds(): string[] {
        return Array.from(this.cache.keys());
    }
}
