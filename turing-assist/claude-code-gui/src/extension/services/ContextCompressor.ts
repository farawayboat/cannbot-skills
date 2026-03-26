/**
 * Context Compressor
 * 
 * Implements intelligent context compression to reduce token usage for long conversations.
 * Extracts key information while preserving essential context.
 * 
 * @module extension/services/ContextCompressor
 */

import type { ConversationMessage } from "./ConversationService";

/**
 * Compression options
 */
export interface CompressionOptions {
    maxFullMessages: number;
    maxSummaryMessages: number;
    maxContextTokens: number;
}

/**
 * Session-specific compression state
 */
export interface SessionCompressionState {
    lastCompressionLevel: 'full' | 'summary' | 'keyinfo';
    lastCompressedAt: number;
    messageCount: number;
    tokenCount: number;
    recentSummaries: string[];
}

/**
 * Compressed context result
 */
export interface CompressedContext {
    level: 'full' | 'summary' | 'keyinfo';
    messages?: ConversationMessage[];
    summary?: string;
    keyInfo?: KeyInfo;
    tokenCount: number;
}

/**
 * Key information extracted from conversation
 */
export interface KeyInfo {
    codeSnippets: CodeSnippet[];
    files: string[];
    configs: Record<string, any>;
}

/**
 * Code snippet with metadata
 */
export interface CodeSnippet {
    language: string;
    filename?: string;
    content: string;
    context: string;
}

/**
 * Implements context compression algorithms
 */
export class ContextCompressor {
    private _options: CompressionOptions;
    private _sessionStates: Map<string, SessionCompressionState> = new Map();

    constructor(options: Partial<CompressionOptions> = {}) {
        this._options = {
            maxFullMessages: options.maxFullMessages ?? 10,
            maxSummaryMessages: options.maxSummaryMessages ?? 50,
            maxContextTokens: options.maxContextTokens ?? 180000,
        };
    }

    /**
     * Compress conversation context based on message count, token usage, and session ID
     */
    compress(messages: ConversationMessage[], tokenCount: number, sessionId: string): CompressedContext {
        // Get or create session compression state
        const sessionState = this._getOrCreateSessionState(sessionId);
        
        // Update session state
        sessionState.messageCount = messages.length;
        sessionState.tokenCount = tokenCount;
        sessionState.lastCompressedAt = Date.now();

        // Only count user input and assistant output messages for compression decisions
        const userAndAssistantMessages = messages.filter(msg => 
            msg.type === 'userInput' || msg.type === 'output'
        );

        if (userAndAssistantMessages.length <= this._options.maxFullMessages) {
            sessionState.lastCompressionLevel = 'full';
            return {
                level: 'full',
                messages,
                tokenCount
            };
        }

        if (userAndAssistantMessages.length <= this._options.maxSummaryMessages) {
            const summary = this._generateSummary(messages, sessionId);
            const keyInfo = this._extractKeyInfo(messages);
            
            // Update session state with summary
            sessionState.lastCompressionLevel = 'summary';
            sessionState.recentSummaries = [...sessionState.recentSummaries, summary].slice(-5); // Keep last 5 summaries
            
            return {
                level: 'summary',
                summary,
                keyInfo,
                tokenCount: this._estimateTokenCount(summary) + this._estimateKeyInfoTokenCount(keyInfo)
            };
        }

        const keyInfo = this._extractKeyInfo(messages);
        sessionState.lastCompressionLevel = 'keyinfo';
        
        return {
            level: 'keyinfo',
            keyInfo,
            tokenCount: this._estimateKeyInfoTokenCount(keyInfo)
        };
    }

    /**
     * Get or create session compression state
     */
    private _getOrCreateSessionState(sessionId: string): SessionCompressionState {
        if (!this._sessionStates.has(sessionId)) {
            this._sessionStates.set(sessionId, {
                lastCompressionLevel: 'full',
                lastCompressedAt: Date.now(),
                messageCount: 0,
                tokenCount: 0,
                recentSummaries: []
            });
        }
        return this._sessionStates.get(sessionId)!;
    }

    /**
     * Get session compression state
     */
    public getSessionState(sessionId: string): SessionCompressionState | undefined {
        return this._sessionStates.get(sessionId);
    }

    /**
     * Clear session compression state
     */
    public clearSessionState(sessionId: string): void {
        this._sessionStates.delete(sessionId);
    }

    /**
     * Clear all session compression states
     */
    public clearAllSessionStates(): void {
        this._sessionStates.clear();
    }

    /**
     * Generate a summary of the conversation
     */
    private _generateSummary(messages: ConversationMessage[], sessionId: string): string {
        // Get session state for context
        const sessionState = this._getOrCreateSessionState(sessionId);
        
        // Filter only user input and assistant output messages
        const relevantMessages = messages.filter(msg => 
            msg.type === 'userInput' || msg.type === 'output'
        );
        
        if (relevantMessages.length === 0) {
            return "No previous conversation context.";
        }
        
        // Build conversation history in natural format
        let summary = "";
        for (const msg of relevantMessages) {
            if (msg.type === 'userInput') {
                summary += `User: ${msg.data}\n\n`;
            } else if (msg.type === 'output') {
                // Remove any markdown code block indicators for cleaner context
                const assistantText = msg.text as string;
                if (assistantText) {
                    // Keep the content clean but preserve structure
                    summary += `Assistant: ${assistantText}\n\n`;
                }
            }
        }
        
        // If we have previous summaries, include them at the beginning
        if (sessionState.recentSummaries.length > 0) {
            const previousSummary = sessionState.recentSummaries[sessionState.recentSummaries.length - 1];
            // Only include previous summary if it's not already part of current messages
            if (!summary.includes(previousSummary)) {
                summary = previousSummary + "\n\n" + summary;
            }
        }
        
        return summary.trim();
    }

    /**
     * Extract key information from messages
     */
    private _extractKeyInfo(messages: ConversationMessage[]): KeyInfo {
        const codeSnippets: CodeSnippet[] = [];
        const filesSet = new Set<string>();
        const configs: Record<string, any> = {};

        for (const msg of messages) {
            if (msg.type === 'output') {
                const text = msg.text as string;
                if (text) {
                    // Extract code blocks
                    const codeBlocks = this._extractCodeBlocks(text);
                    codeSnippets.push(...codeBlocks);
                    
                    // Extract file paths
                    const filePaths = this._extractFilePaths(text);
                    for (const filePath of filePaths) {
                        filesSet.add(filePath);
                    }
                }
            }
        }

        return {
            codeSnippets,
            files: Array.from(filesSet),
            configs
        };
    }

    /**
     * Extract code blocks from text
     */
    private _extractCodeBlocks(text: string): CodeSnippet[] {
        const codeBlocks: CodeSnippet[] = [];
        const codeBlockRegex = /```(\w+)?(?:\s+([^\n]+))?\n([\s\S]*?)\n```/g;
        let match;

        while ((match = codeBlockRegex.exec(text)) !== null) {
            const language = match[1] || 'plaintext';
            const filename = match[2] || undefined;
            const content = match[3];
            
            // Get context around the code block
            const contextStart = Math.max(0, match.index - 100);
            const contextEnd = Math.min(text.length, codeBlockRegex.lastIndex + 100);
            const context = text.substring(contextStart, contextEnd).replace(/\n/g, ' ');
            
            codeBlocks.push({ language, filename, content, context });
        }

        return codeBlocks;
    }

    /**
     * Extract file paths from text
     */
    private _extractFilePaths(text: string): string[] {
        // Simple regex for common file path patterns
        const filePathRegex = /(?:^|\s)([a-zA-Z]:\\[^:\n]*?\.\w+|\/[^:\n]*?\.\w+)(?=\s|$)/g;
        const matches = text.match(filePathRegex) || [];
        return matches.map(match => match.trim());
    }

    /**
     * Estimate token count for text
     */
    private _estimateTokenCount(text: string): number {
        // Simple estimation: 1 token per 4 characters
        return Math.ceil(text.length / 4);
    }

    /**
     * Estimate token count for key info
     */
    private _estimateKeyInfoTokenCount(keyInfo: KeyInfo): number {
        let tokenCount = 0;
        
        // Count code snippets
        for (const snippet of keyInfo.codeSnippets) {
            tokenCount += this._estimateTokenCount(snippet.content);
            tokenCount += this._estimateTokenCount(snippet.context);
        }
        
        // Count file paths
        for (const file of keyInfo.files) {
            tokenCount += this._estimateTokenCount(file);
        }
        
        // Count config keys (simplified)
        tokenCount += Object.keys(keyInfo.configs).length * 10;
        
        return tokenCount;
    }

    /**
     * Truncate text to specified length
     */
    private _truncateText(text: string, maxLength: number): string {
        if (!text) return '';
        if (text.length <= maxLength) return text;
        return text.substring(0, maxLength) + '...';
    }
}