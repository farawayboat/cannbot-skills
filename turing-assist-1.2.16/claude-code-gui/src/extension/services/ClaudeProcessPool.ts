/**
 * Claude Process Pool Manager
 * 
 * Manages a pool of ClaudeProcessInstance objects to provide efficient
 * process reuse and resource management.
 * 
 * @module extension/services/ClaudeProcessPool
 */

import { ClaudeProcessInstance } from "./ClaudeProcessInstance";
import * as vscode from "vscode";
import { SessionStateManager } from "./SessionStateManager";
import { SessionSyncMiddleware } from "./SessionSyncMiddleware";
import { ProcessCoordinator } from "./ProcessCoordinator";
import { AdaptiveCacheManager } from "./AdaptiveCacheManager";

/**
 * Configuration for the process pool
 */
export interface ProcessPoolConfig {
    maxInstances: number;
    minInstances: number;
    idleTimeout: number;
    enableSessionSync: boolean;
    cacheConfig?: Partial<{
        l1Size: number;
        l2Size: number;
        l3Size: number;
    }>;
}

/**
 * Manages a pool of Claude CLI processes
 */
export class ClaudeProcessPool {
    private _instances: Map<string, ClaudeProcessInstance> = new Map();
    private _config: ProcessPoolConfig;
    private _nextInstanceId: number = 1;

    // New session management components
    private _sessionManager: SessionStateManager;
    private _sessionSyncMiddleware: SessionSyncMiddleware;
    private _processCoordinator: ProcessCoordinator;
    private _cacheManager: AdaptiveCacheManager;

    // Track session to instance mappings
    private _sessionInstanceMap: Map<string, string> = new Map();

    constructor(config: Partial<ProcessPoolConfig> = {}) {
        this._config = {
            maxInstances: config.maxInstances ?? 3,
            minInstances: config.minInstances ?? 1,
            idleTimeout: config.idleTimeout ?? 300000, // 5 minutes
            enableSessionSync: config.enableSessionSync ?? false,
            cacheConfig: config.cacheConfig
        };

        console.log("[ProcessPool] ========== PROCESS POOL INITIALIZATION ==========");
        console.log("[ProcessPool] Configuration:", JSON.stringify(this._config, null, 2));

        // Initialize new components
        this._sessionManager = new SessionStateManager();
        this._sessionSyncMiddleware = new SessionSyncMiddleware(this._sessionManager);
        this._cacheManager = new AdaptiveCacheManager(this._config.cacheConfig);

        // Initialize process coordinator after dependencies are set
        this._processCoordinator = new ProcessCoordinator(this, this._sessionManager, this._sessionSyncMiddleware);

        // Start cache adjustment mechanism
        this._cacheManager.startAdjustmentMechanism();
        console.log("[ProcessPool] ✅ Cache adjustment mechanism started");

        // Start health monitoring if session sync is enabled
        if (this._config.enableSessionSync) {
            this._processCoordinator.startProcessHealthMonitoring();
            console.log("[ProcessPool] ✅ Process health monitoring started");
        }

        console.log("[ProcessPool] ✅ Process pool initialized successfully");
        console.log("[ProcessPool] =================================================");
    }

    /**
     * Get an available Claude process instance
     */
    public async getAvailableInstance(options: any): Promise<ClaudeProcessInstance> {
        console.log("[DEBUG] === PROCESS POOL GET AVAILABLE INSTANCE START ===");
        console.log("[DEBUG] [ProcessPool] Getting available process instance...");
        console.log("[DEBUG] [ProcessPool] Current pool size:", this._instances.size, "/", this._config.maxInstances);
        console.log("[DEBUG] [ProcessPool] Options:", JSON.stringify(options, null, 2));
        
        // Log all current instances and their status
        console.log("[DEBUG] [ProcessPool] Current instances:");
        for (const [id, instance] of Array.from(this._instances.entries())) {
            console.log(`[DEBUG] [ProcessPool]   Instance ${id}: active=${instance.isActive()}, sessionCount=${instance.getSessionCount()}`);
        }
        
        // Clean up idle instances first
        this._cleanupIdleInstances();

        // If session sync is enabled, use the coordinator for intelligent assignment
        if (this._config.enableSessionSync && options.sessionId) {
            console.log("[DEBUG] [ProcessPool] Session sync enabled, using coordinator for assignment");
            try {
                const instanceId = await this._processCoordinator.assignSessionToProcess(options.sessionId, {
                    maxLoad: this._config.maxInstances
                });
                console.log("[DEBUG] [ProcessPool] Assigned session to instance:", instanceId);

                // Get the instance from the map
                const instance = this._instances.get(instanceId);
                if (instance) {
                    console.log("[DEBUG] [ProcessPool] ✅ Returning existing instance:", instance.getId());
                    console.log("[DEBUG] === PROCESS POOL GET AVAILABLE INSTANCE END ===");
                    return instance;
                }
            } catch (error) {
                const errorMessage = error instanceof Error ? error.message : String(error);
                console.log("[DEBUG] [ProcessPool] Coordinator assignment failed:", errorMessage);
                console.log("[DEBUG] [ProcessPool] Falling back to regular instance selection");
            }
        }

        // Fallback to original logic if session sync not enabled or no session ID provided
        console.log("[DEBUG] [ProcessPool] Using fallback logic for instance selection");
        
        // Find the least busy active instance
        let bestInstance: ClaudeProcessInstance | null = null;
        let minSessionCount = Infinity;
        
        // First, try to find an instance that has already handled this session ID AND matches yoloMode
        if (options.sessionId) {
            const requestedYoloMode = options.yoloMode === true;
            console.log("[DEBUG] [ProcessPool] Looking for instance with session ID:", options.sessionId, "and yoloMode:", requestedYoloMode);
            for (const [id, instance] of Array.from(this._instances.entries())) {
                if (instance.isActive() && instance.hasSessionId(options.sessionId)) {
                    // Check if yoloMode and planMode match
                    const instanceYoloMode = instance.getYoloMode() === true;
                    const instancePlanMode = instance.getPlanMode() === true;
                    const requestedPlanMode = options.planMode === true;
                    
                    if (instanceYoloMode === requestedYoloMode && instancePlanMode === requestedPlanMode) {
                        console.log(`[ProcessPool] Found instance ${id} that handles session ${options.sessionId} with matching yoloMode=${instanceYoloMode} and planMode=${instancePlanMode}`);
                        bestInstance = instance;
                        break;
                    } else {
                        console.log(`[ProcessPool] Instance ${id} handles session ${options.sessionId} but mode mismatch (instance yolo/plan: ${instanceYoloMode}/${instancePlanMode}, requested: ${requestedYoloMode}/${requestedPlanMode})`);
                    }
                }
            }
        }

        // If no instance found for the specific session, find the least busy one with matching modes
        if (!bestInstance) {
            const requestedYoloMode = options.yoloMode === true; // Normalize to boolean
            const requestedPlanMode = options.planMode === true; // Normalize to boolean
            console.log("[DEBUG] [ProcessPool] Looking for instance with matching modes - yoloMode:", requestedYoloMode, "planMode:", requestedPlanMode);
            
            for (const [id, instance] of Array.from(this._instances.entries())) {
                if (instance.isActive()) {
                    // Check if instance has matching yoloMode and planMode
                    const instanceYoloMode = instance.getYoloMode() === true;
                    const instancePlanMode = instance.getPlanMode() === true;
                    if (instanceYoloMode === requestedYoloMode && instancePlanMode === requestedPlanMode) {
                        const sessionCount = instance.getSessionCount();
                        console.log(`[ProcessPool] Instance ${id}: active, session count = ${sessionCount}, yoloMode = ${instanceYoloMode}, planMode = ${instancePlanMode}`);
                        if (sessionCount < minSessionCount) {
                            minSessionCount = sessionCount;
                            bestInstance = instance;
                        }
                    } else {
                        console.log(`[ProcessPool] Instance ${id}: skipped due to mode mismatch (instance yolo/plan: ${instanceYoloMode}/${instancePlanMode}, requested: ${requestedYoloMode}/${requestedPlanMode})`);
                    }
                }
            }
        }

        // If we have an available instance, return it
        if (bestInstance) {
            console.log("[DEBUG] [ProcessPool] ✅ Returning least busy instance:", bestInstance.getId());
            console.log("[DEBUG] === PROCESS POOL GET AVAILABLE INSTANCE END ===");
            return bestInstance;
        }

        // If we haven't reached max instances, create a new one
        if (this._instances.size < this._config.maxInstances) {
            console.log("[DEBUG] [ProcessPool] Pool not full, creating new instance...");
            const newInstance = this._createInstance(options);
            console.log("[DEBUG] [ProcessPool] ✅ Created and returning new instance:", newInstance.getId());
            console.log("[DEBUG] === PROCESS POOL GET AVAILABLE INSTANCE END ===");
            return newInstance;
        }

        // If we've reached max instances but no active instances available, create a new one
        // This handles the case where all instances are inactive
        console.log("[DEBUG] [ProcessPool] All instances inactive, creating new instance...");
        const newInstance = this._createInstance(options);
        console.log("[DEBUG] === PROCESS POOL GET AVAILABLE INSTANCE END ===");
        return newInstance;
    }

    /**
     * Get an instance by its ID
     */
    public getInstanceById(instanceId: string): ClaudeProcessInstance | undefined {
        return this._instances.get(instanceId);
    }

    /**
     * Create a new Claude process instance
     */
    private _createInstance(options: any): ClaudeProcessInstance {
        const instanceId = `instance-${this._nextInstanceId++}`;
        console.log("[ProcessPool] Creating new process instance:", instanceId);
        console.log("[ProcessPool] Instance options:", JSON.stringify(options, null, 2));
        
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        
        const instanceOptions = {
            cwd: options.cwd,
            mcpConfigPath: options.mcpConfigPath,
            wslEnabled: config.get<boolean>("wsl.enabled", false),
            wslDistro: config.get<string>("wsl.distro", ""),
            nodePath: config.get<string>("wsl.nodePath", ""),
            claudePath: config.get<string>("wsl.claudePath", ""),
            yoloMode: options.yoloMode,
            planMode: options.planMode,
            sessionId: options.sessionId,
            isResuming: options.isResuming,
        };

        const instance = new ClaudeProcessInstance(instanceOptions, config);
        
        // Set primary session ID if provided
        if (options.sessionId) {
            instance.setPrimarySessionId(options.sessionId);
            console.log("[ProcessPool] Set primary session ID for new instance:", options.sessionId);
        }
        
        this._instances.set(instanceId, instance);
        console.log("[ProcessPool] ✅ Instance created and added to pool:", instanceId);
        console.log("[ProcessPool] Current pool size:", this._instances.size);
        
        // Clean up when instance ends
        instance.onProcessEnd(() => {
            console.log("[ProcessPool] Instance ended, removing from pool:", instanceId);
            this._instances.delete(instanceId);
            
            // Create a new instance to replace the one that ended
            // This ensures we always have available instances in the pool
            if (this._instances.size < this._config.minInstances) {
                console.log("[ProcessPool] Pool size below minimum, creating replacement instance...");
                this._createInstance(options);
            }
        });

        return instance;
    }

    /**
     * Clean up idle instances that have exceeded the idle timeout
     */
    private _cleanupIdleInstances(): void {
        console.log("[DEBUG] === PROCESS POOL CLEANUP IDLE INSTANCES START ===");
        console.log("[DEBUG] [ProcessPool] Current pool size:", this._instances.size);
        console.log("[DEBUG] [ProcessPool] Config idle timeout:", this._config.idleTimeout);
        
        const now = Date.now();
        const instancesToRemove: string[] = [];
        const failedInstances: string[] = [];

        for (const [id, instance] of Array.from(this._instances.entries())) {
            console.log("[DEBUG] [ProcessPool] Checking instance", id);
            console.log("[DEBUG] [ProcessPool] Instance active status:", instance.isActive());
            
            if (!instance.isActive()) {
                // This instance is actually failed (not just idle timeout)
                console.log("[DEBUG] [ProcessPool] Instance", id, "is inactive (failed), marking for removal");
                instancesToRemove.push(id);
                failedInstances.push(id);
                continue;
            }



            const lastUsed = instance.getLastUsed();
            const idleTime = now - lastUsed;
            console.log("[DEBUG] [ProcessPool] Instance", id, "last used:", lastUsed, "idle time:", idleTime, "ms");

            if (idleTime > this._config.idleTimeout) {
                // Check health metrics before cleaning up
                // This instance is being cleaned up due to idle timeout
            console.log(`[DEBUG] [ProcessPool] Instance ${id} idle for ${idleTime}ms, cleaning up`);
            instancesToRemove.push(id);
            instance.dispose();
            } else {
                console.log(`[DEBUG] [ProcessPool] Instance ${id} is still within idle timeout (${idleTime}ms < ${this._config.idleTimeout}ms)`);
            }
        }

        console.log("[DEBUG] [ProcessPool] Instances to remove:", instancesToRemove);
        console.log("[DEBUG] [ProcessPool] Failed instances:", failedInstances);

        // Remove cleaned up instances first
        for (const id of instancesToRemove) {
            console.log("[DEBUG] [ProcessPool] Removing instance", id);
            this._instances.delete(id);
        }

        // Handle process failure only for instances that were actually inactive (failed), not for idle timeout
        if (this._config.enableSessionSync) {
            for (const id of failedInstances) {
                console.log(`[DEBUG] [ProcessPool] Instance ${id} was inactive (failed), handling failure`);
                this._processCoordinator.handleProcessFailure(id).catch(err => {
                    console.error('Error handling process failure:', err);
                });
            }
        }

        // Ensure we have at least minInstances
        if (this._instances.size < this._config.minInstances) {
            console.log("[DEBUG] [ProcessPool] Pool size below minimum, will create replacement instances");
            // Create new instances to meet minimum requirement
            // Note: We don't have options context here, so this is a limitation
            // In practice, the first request will create instances with proper options
        }
        
        console.log("[DEBUG] [ProcessPool] Cleanup complete, final pool size:", this._instances.size);
        console.log("[DEBUG] === PROCESS POOL CLEANUP IDLE INSTANCES END ===");
    }

    /**
     * Get the current number of active instances
     */
    public getInstanceCount(): number {
        return this._instances.size;
    }

    /**
     * Get all instances in the pool
     */
    public getAllInstances(): ClaudeProcessInstance[] {
        return Array.from(this._instances.values()).filter(instance => instance.isActive());
    }

    /**
     * Get an instance by session ID
     */
    public getInstanceBySessionId(sessionId: string): ClaudeProcessInstance | undefined {
        console.log("[ProcessPool] Looking for instance with session ID:", sessionId);
        for (const [id, instance] of Array.from(this._instances.entries())) {
            if (instance.isActive() && instance.hasSessionId(sessionId)) {
                console.log(`[ProcessPool] Found instance ${id} that handles session ${sessionId}`);
                return instance;
            }
        }
        console.log("[ProcessPool] No active instance found for session:", sessionId);
        return undefined;
    }

    /**
     * Clear all instances to force creation of new processes
     * This is useful when MCP configuration changes and we need new processes with updated config
     */
    public clearAllInstances(): void {
        console.log("[ProcessPool] Clearing all instances due to MCP config change");
        for (const instance of Array.from(this._instances.values())) {
            instance.dispose();
        }
        this._instances.clear();
        console.log("[ProcessPool] All instances cleared, next request will create new process with updated MCP config");
    }

    /**
     * Dispose all instances and cleanup resources
     */
    public dispose(): void {
        // Stop all background processes
        if (this._config.enableSessionSync) {
            this._processCoordinator.stopProcessHealthMonitoring();
        }

        this._cacheManager.stopAdjustmentMechanism();
        this._sessionSyncMiddleware.stopSyncInterval();

        for (const instance of Array.from(this._instances.values())) {
            instance.dispose();
        }

        this._instances.clear();
    }

    /**
     * Get session manager for external access
     */
    public getSessionManager(): SessionStateManager {
        return this._sessionManager;
    }

    /**
     * Get cache manager for external access
     */
    public getCacheManager(): AdaptiveCacheManager {
        return this._cacheManager;
    }

    /**
     * Get process coordinator for external access
     */
    public getProcessCoordinator(): ProcessCoordinator {
        return this._processCoordinator;
    }
}