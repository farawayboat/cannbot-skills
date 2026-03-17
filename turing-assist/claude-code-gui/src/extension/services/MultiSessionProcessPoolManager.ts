/**
 * Multi-Session Process Pool Manager
 * 
 * Manages multiple ClaudeProcessPool instances, one for each session ID,
 * ensuring complete session isolation while controlling resource usage.
 * 
 * @module extension/services/MultiSessionProcessPoolManager
 */

import { ClaudeProcessPool } from "./ClaudeProcessPool";
import { ProcessPoolConfig } from "./ClaudeProcessPool";

/**
 * Configuration for multi-session process pool management
 */
interface MultiSessionConfig {
    maxConcurrentSessions: number;
    sessionIdleTimeout: number;
}

/**
 * Manages multiple process pools, one per session ID
 */
export class MultiSessionProcessPoolManager {
    private _sessionPools: Map<string, ClaudeProcessPool> = new Map();
    private _sharedConfig: ProcessPoolConfig;
    private _maxConcurrentSessions: number;
    private _sessionIdleTimeout: number;
    private _sessionLastActive: Map<string, number> = new Map();
    private _cleanupTimer: NodeJS.Timeout | null = null;

    constructor(config: ProcessPoolConfig, maxSessions: number = 10, idleTimeout: number = 600000) {
        this._sharedConfig = config;
        this._maxConcurrentSessions = maxSessions;
        this._sessionIdleTimeout = idleTimeout;
        // this._startCleanupTimer(); // Disabled to prevent cleanup of long-running tasks
        
        console.log("[MultiSessionPool] Initialized with max sessions:", maxSessions, "idle timeout:", idleTimeout);
    }

    /**
     * Get or create a process pool for the specified session ID
     */
    public getPoolForSession(sessionId: string): ClaudeProcessPool {
        // Update session last active timestamp
        this._sessionLastActive.set(sessionId, Date.now());
        
        // Check if we need to clean up to make room for new session
        // if (this._sessionPools.size >= this._maxConcurrentSessions) {
        //     this._cleanupLeastActiveSession();
        // }
        
        // Create new pool if it doesn't exist
        if (!this._sessionPools.has(sessionId)) {
            const pool = new ClaudeProcessPool(this._sharedConfig);
            this._sessionPools.set(sessionId, pool);
            console.log(`[MultiSessionPool] Created new process pool for session: ${sessionId}`);
        }
        
        return this._sessionPools.get(sessionId)!;
    }

    /**
     * Clean up the process pool for a specific session
     */
    public cleanupSessionPool(sessionId: string): void {
        const pool = this._sessionPools.get(sessionId);
        if (pool) {
            pool.dispose();
            this._sessionPools.delete(sessionId);
            this._sessionLastActive.delete(sessionId);
            console.log(`[MultiSessionPool] Cleaned up process pool for session: ${sessionId}`);
        }
    }

    /**
     * Clean up the least active session to make room for new sessions
     */
    private _cleanupLeastActiveSession(): void {
        if (this._sessionPools.size === 0) return;
        
        let leastActiveSession = '';
        let oldestTime = Date.now();
        
        for (const [sessionId, lastActive] of this._sessionLastActive) {
            if (lastActive < oldestTime) {
                oldestTime = lastActive;
                leastActiveSession = sessionId;
            }
        }
        
        if (leastActiveSession) {
            this.cleanupSessionPool(leastActiveSession);
        }
    }

    /**
     * Start periodic cleanup timer to remove idle sessions
     */
    private _startCleanupTimer(): void {
        this._cleanupTimer = setInterval(() => {
            const now = Date.now();
            const inactiveSessions: string[] = [];
            
            // Find sessions that have been idle for too long
            for (const [sessionId, lastActive] of this._sessionLastActive) {
                if (now - lastActive > this._sessionIdleTimeout) {
                    inactiveSessions.push(sessionId);
                }
            }
            
            // Clean up idle sessions
            for (const sessionId of inactiveSessions) {
                this.cleanupSessionPool(sessionId);
            }
        }, 60000); // Check every minute
    }

    /**
     * Dispose all process pools and cleanup resources
     */
    public dispose(): void {
        if (this._cleanupTimer) {
            clearInterval(this._cleanupTimer);
            this._cleanupTimer = null;
        }

        for (const [sessionId, pool] of this._sessionPools) {
            pool.dispose();
        }
        this._sessionPools.clear();
        this._sessionLastActive.clear();
        console.log("[MultiSessionPool] All process pools disposed");
    }

    /**
     * Clear all process pools to force creation of new processes with updated config
     * This is useful when MCP configuration changes
     */
    public clearAllPools(): void {
        console.log("[MultiSessionPool] Clearing all process pools for config update");
        for (const [sessionId, pool] of this._sessionPools) {
            pool.clearAllInstances();
        }
        this._sessionPools.clear();
        this._sessionLastActive.clear();
        console.log("[MultiSessionPool] All process pools cleared");
    }

    /**
     * Get the current number of active sessions
     */
    public getActiveSessionCount(): number {
        return this._sessionPools.size;
    }

    /**
     * Get all active session IDs
     */
    public getActiveSessionIds(): string[] {
        return Array.from(this._sessionPools.keys());
    }
}