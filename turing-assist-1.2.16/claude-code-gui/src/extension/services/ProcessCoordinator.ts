/**
 * Process Coordinator
 *
 * Manages intelligent session assignment, load balancing, and process health monitoring
 * for the Claude process pool.
 *
 * @module extension/services/ProcessCoordinator
 */

import { ClaudeProcessPool } from './ClaudeProcessPool';
import { ClaudeProcessInstance } from './ClaudeProcessInstance';
import { SessionStateManager, SessionState } from './SessionStateManager';
import { SessionSyncMiddleware } from './SessionSyncMiddleware';

/**
 * Options for session assignment
 */
export interface AssignmentOptions {
  preferredInstance?: string;
  priority?: 'high' | 'normal' | 'low';
  maxLoad?: number; // Maximum load threshold for the assigned instance
}

/**
 * Metrics for process health and performance
 */
export interface ProcessMetrics {
  instanceId: string;
  sessionCount: number;
  activeSessions: number;
  avgResponseTime: number;
  errorRate: number;
  cpuUsage: number;
  memoryUsage: number;
  lastHealthCheck: number;
}

/**
 * Coordinator for managing process instances and session assignments
 */
export class ProcessCoordinator {
  private healthMonitorInterval: NodeJS.Timeout | null = null;
  private metrics: Map<string, ProcessMetrics> = new Map();
  private lastAssignmentTimes: Map<string, number> = new Map(); // Track assignment times for load balancing

  // Session management components
  private processPool: ClaudeProcessPool;
  private sessionManager: SessionStateManager;
  private sessionSyncMiddleware: SessionSyncMiddleware;

  private _config?: {
    maxInstances: number;
    minInstances: number;
    idleTimeout: number;
  };

  private _isHealthy: boolean = true;
  private _disposed: boolean = false;

  constructor(
    configOrPool: {
      maxInstances: number;
      minInstances: number;
      idleTimeout: number;
    } | ClaudeProcessPool,
    sessionManager?: SessionStateManager,
    sessionSyncMiddleware?: SessionSyncMiddleware
  ) {
    if (typeof configOrPool === 'object' && 'maxInstances' in configOrPool) {
      this._config = configOrPool as {
        maxInstances: number;
        minInstances: number;
        idleTimeout: number;
      };
      this.processPool = {} as ClaudeProcessPool;
      this.sessionManager = {} as SessionStateManager;
      this.sessionSyncMiddleware = {} as SessionSyncMiddleware;
    } else {
      this.processPool = configOrPool as ClaudeProcessPool;
      this.sessionManager = sessionManager as SessionStateManager;
      this.sessionSyncMiddleware = sessionSyncMiddleware as SessionSyncMiddleware;
    }
  }

  /**
   * Assign a session to an appropriate process instance
   */
  async assignSessionToProcess(sessionId: string, options?: AssignmentOptions): Promise<string> {
    // If a preferred instance is specified, try to use it
    if (options?.preferredInstance) {
      const instance = this.processPool.getInstanceById(options.preferredInstance);
      if (instance && instance.isActive()) {
        this.sessionManager.registerSession(sessionId, options.preferredInstance);
        return options.preferredInstance;
      }
    }

    // Otherwise, use intelligent assignment based on current load and health
    const availableInstances = this.getAvailableInstances();

    if (availableInstances.length === 0) {
      throw new Error('No available process instances');
    }

    // Select the best instance based on our assignment strategy
    const bestInstance = this.selectBestInstance(availableInstances, options);

    if (!bestInstance) {
      throw new Error('Could not find suitable process instance');
    }

    // Register the session with the selected instance
    this.sessionManager.registerSession(sessionId, bestInstance.getId());

    // Track the assignment time for load balancing
    this.lastAssignmentTimes.set(bestInstance.getId(), Date.now());

    return bestInstance.getId();
  }

  /**
   * Balance session load across available instances
   */
  balanceSessionLoad(): void {
    const allSessions = Array.from(this.sessionManager.getSessionsForProcess('*'));
    const availableInstances = this.getAvailableInstances();

    if (availableInstances.length <= 1) {
      // Nothing to balance if there's only one instance
      return;
    }

    // Calculate target load per instance
    const targetLoad = Math.ceil(allSessions.length / availableInstances.length);

    // Identify overloaded and underloaded instances
    const overloaded: { instance: ClaudeProcessInstance; excess: number }[] = [];
    const underloaded: { instance: ClaudeProcessInstance; deficit: number }[] = [];

    for (const instance of availableInstances) {
      const currentLoad = this.sessionManager.getSessionsForProcess(instance.getId()).length;
      const difference = currentLoad - targetLoad;

      if (difference > 0) {
        overloaded.push({
          instance,
          excess: difference
        });
      } else if (difference < 0) {
        underloaded.push({
          instance,
          deficit: Math.abs(difference)
        });
      }
    }

    // Migrate sessions from overloaded to underloaded instances
    for (const overload of overloaded) {
      const sessionsToMigrate = Math.min(overload.excess,
        this.sessionManager.getSessionsForProcess(overload.instance.getId()).length);

      if (sessionsToMigrate <= 0) continue;

      // Find an underloaded instance to migrate to
      const targetInstance = underloaded.find(u => u.deficit > 0);
      if (targetInstance) {
        const sessions = this.sessionManager.getSessionsForProcess(overload.instance.getId())
          .slice(0, sessionsToMigrate)
          .map(s => s.sessionId);

        for (const sessionId of sessions) {
          // Don't migrate currently active sessions
          const sessionState = this.sessionManager.getSessionState(sessionId);
          if (sessionState?.status !== 'processing') {
            this.sessionSyncMiddleware.handleSessionMigration(
              overload.instance.getId(),
              targetInstance.instance.getId(),
              sessionId
            );
          }
        }
      }
    }
  }

  /**
   * Start monitoring process health
   */
  startProcessHealthMonitoring(intervalMs: number = 5000): void {
    if (this.healthMonitorInterval) {
      this.stopProcessHealthMonitoring();
    }

    this.healthMonitorInterval = setInterval(() => {
      this.monitorProcessHealth();
    }, intervalMs);
  }

  /**
   * Stop monitoring process health
   */
  stopProcessHealthMonitoring(): void {
    if (this.healthMonitorInterval) {
      clearInterval(this.healthMonitorInterval);
      this.healthMonitorInterval = null;
    }
  }

  /**
   * Handle process failure and migrate sessions
   */
  async handleProcessFailure(failedInstanceId: string): Promise<void> {
    console.log(`[ProcessCoordinator] Handling failure for instance: ${failedInstanceId}`);

    // Get all sessions associated with the failed instance
    const affectedSessions = this.sessionManager.getSessionsForProcess(failedInstanceId);

    // Find healthy instances to migrate sessions to
    const healthyInstances = this.getHealthyInstances().filter(
      instance => instance.getId() !== failedInstanceId
    );

    // If there are healthy instances, migrate sessions
    if (healthyInstances.length > 0) {
      // Migrate each session to a healthy instance
      for (const session of affectedSessions) {
        try {
          // Select a healthy instance for the session
          const targetInstance = this.selectBestInstance(healthyInstances);
          if (targetInstance) {
            await this.sessionSyncMiddleware.handleSessionMigration(
              failedInstanceId,
              targetInstance.getId(),
              session.sessionId
            );

            // Update session state to paused since it was interrupted
            this.sessionManager.updateSessionState(session.sessionId, {
              status: 'paused',
              metadata: {
                ...session.metadata,
                interruptedBy: failedInstanceId,
                migratedTo: targetInstance.getId()
              }
            });
          }
        } catch (error) {
          console.error(`[ProcessCoordinator] Failed to migrate session ${session.sessionId}:`, error);

          // Mark the session as needing attention
          this.sessionManager.updateSessionState(session.sessionId, {
            status: 'error',
            metadata: {
              ...session.metadata,
              error: error instanceof Error ? error.message : 'Migration failed',
              failedInstanceId
            }
          });
        }
      }
    } else {
      console.log(`[ProcessCoordinator] No healthy instances available for session migration. Sessions will be reassigned when new instances are created.`);
      
      // Mark sessions as needing attention when no healthy instances are available
      for (const session of affectedSessions) {
        this.sessionManager.updateSessionState(session.sessionId, {
          status: 'paused',
          metadata: {
            ...session.metadata,
            error: 'Session interrupted due to process failure. Will be reassigned when new instance is available.',
            failedInstanceId
          }
        });
      }
    }

    // Remove metrics for the failed instance
    this.metrics.delete(failedInstanceId);

    console.log(`[ProcessCoordinator] Completed migration for ${affectedSessions.length} sessions from failed instance: ${failedInstanceId}`);
  }

  /**
   * Monitor process health and performance metrics
   */
  private monitorProcessHealth(): void {
    const instances = this.getAvailableInstances();

    for (const instance of instances) {
      const instanceId = instance.getId();

      // Collect metrics for the instance
      const metrics: ProcessMetrics = {
        instanceId,
        sessionCount: this.sessionManager.getSessionsForProcess(instanceId).length,
        activeSessions: instance.getSessionCount(),
        avgResponseTime: this.getAverageResponseTime(instanceId),
        errorRate: this.getErrorRate(instanceId),
        cpuUsage: this.getCpuUsage(instanceId), // Placeholder - would come from system monitoring
        memoryUsage: this.getMemoryUsage(instanceId), // Placeholder - would come from system monitoring
        lastHealthCheck: Date.now()
      };

      this.metrics.set(instanceId, metrics);

      // Check if instance is unhealthy and take action if needed
      if (!this.isInstanceHealthy(metrics)) {
        console.warn(`[ProcessCoordinator] Instance ${instanceId} is unhealthy:`, metrics);
        // In a real implementation, we might want to take preventive action here
      }
    }
  }

  /**
   * Get all available instances from the pool
   */
  private getAvailableInstances(): ClaudeProcessInstance[] {
    // In test environment or without proper pool implementation, return empty array
    if (!this.processPool) {
      console.log("[ProcessCoordinator] No process pool available");
      return [];
    }
    
    // Check if the pool has a method to get all instances
    if (typeof this.processPool.getAllInstances === 'function') {
      try {
        const activeInstances = this.processPool.getAllInstances();
        console.log(`[ProcessCoordinator] Active instances in pool: ${activeInstances.length}`);
        
        // Log each instance's details
        for (const instance of activeInstances) {
          console.log(`[ProcessCoordinator] Instance details: ID=${instance.getId()}, sessionCount=${instance.getSessionCount()}`);
        }
        
        return activeInstances;
      } catch (error) {
        console.error(`[ProcessCoordinator] Error getting all instances:`, error);
        return [];
      }
    }
    
    // Fallback: if no getAllInstances method, return empty array
    console.log("[ProcessCoordinator] No getAllInstances method available");
    return [];
  }

  /**
   * Get healthy instances based on performance metrics
   */
  private getHealthyInstances(): ClaudeProcessInstance[] {
    const instances = this.getAvailableInstances();
    return instances.filter(instance => {
      const metrics = this.metrics.get(instance.getId());
      return metrics ? this.isInstanceHealthy(metrics) : true; // Assume healthy if no metrics yet
    });
  }

  /**
   * Select the best instance based on current load and other factors
   */
  private selectBestInstance(
    instances: ClaudeProcessInstance[],
    options?: AssignmentOptions
  ): ClaudeProcessInstance | null {
    if (instances.length === 0) {
      return null;
    }

    // Filter instances based on max load constraint
    const filteredInstances = options?.maxLoad
      ? instances.filter(instance => {
          const currentLoad = this.sessionManager.getSessionsForProcess(instance.getId()).length;
          return currentLoad < options.maxLoad!;
        })
      : instances;

    if (filteredInstances.length === 0) {
      return null;
    }

    // Sort by preference:
    // 1. Least loaded instances
    // 2. Most recently used (for session affinity)
    // 3. Health metrics
    return filteredInstances.reduce((best, current) => {
      const bestLoad = this.sessionManager.getSessionsForProcess(best.getId()).length;
      const currentLoad = this.sessionManager.getSessionsForProcess(current.getId()).length;

      // If loads are equal, prefer the instance that hasn't been used as recently
      // to distribute load more evenly
      const bestLastAssigned = this.lastAssignmentTimes.get(best.getId()) || 0;
      const currentLastAssigned = this.lastAssignmentTimes.get(current.getId()) || 0;

      // Choose based on lower load primarily, then by last assignment time
      if (currentLoad < bestLoad ||
          (currentLoad === bestLoad && currentLastAssigned < bestLastAssigned)) {
        return current;
      }
      return best;
    });
  }

  /**
   * Check if an instance is healthy based on metrics
   */
  private isInstanceHealthy(metrics: ProcessMetrics): boolean {
    // Define health thresholds
    const MAX_ERROR_RATE = 0.1; // 10% error rate threshold
    const MAX_AVG_RESPONSE_TIME = 10000; // 10 seconds average response time threshold

    return (
      metrics.errorRate <= MAX_ERROR_RATE &&
      metrics.avgResponseTime <= MAX_AVG_RESPONSE_TIME
    );
  }

  /**
   * Get average response time for an instance
   */
  private getAverageResponseTime(instanceId: string): number {
    // Placeholder implementation - would be calculated based on actual response times
    return 1000; // Return 1 second as default
  }

  /**
   * Get error rate for an instance
   */
  private getErrorRate(instanceId: string): number {
    // Placeholder implementation - would be calculated based on actual error rates
    return 0.01; // Return 1% error rate as default
  }

  /**
   * Get CPU usage for an instance
   */
  private getCpuUsage(instanceId: string): number {
    // Placeholder implementation - would integrate with system monitoring
    return 25; // Return 25% CPU usage as default
  }

  /**
   * Get memory usage for an instance
   */
  private getMemoryUsage(instanceId: string): number {
    // Placeholder implementation - would integrate with system monitoring
    return 40; // Return 40% memory usage as default
  }

  /**
   * Get current load distribution across instances
   */
  getLoadDistribution(): { instanceId: string; load: number; capacity: number }[] {
    const instances = this.getAvailableInstances();
    return instances.map(instance => ({
      instanceId: instance.getId(),
      load: this.sessionManager.getSessionsForProcess(instance.getId()).length,
      capacity: 10 // Placeholder capacity - would come from instance configuration
    }));
  }

  /**
   * Get health metrics for all instances
   */
  getHealthMetrics(): ProcessMetrics[] {
    return Array.from(this.metrics.values());
  }

  /**
   * Get statistics about the coordinator's operation
   */
  getStats(): {
    totalProcesses: number;
    activeProcesses: number;
    maxCapacity: number;
  } {
    const config = this.getConfig();
    const instances = this.getAvailableInstances();
    return {
      totalProcesses: instances.length,
      activeProcesses: instances.filter(i => i.isActive()).length,
      maxCapacity: config.maxInstances
    };
  }

  /**
   * Get configuration
   */
  getConfig(): {
    maxInstances: number;
    minInstances: number;
    idleTimeout: number;
  } {
    if (this._config) {
      return this._config;
    }
    return {
      maxInstances: 2,
      minInstances: 1,
      idleTimeout: 30000
    };
  }

  /**
   * Check if coordinator is healthy
   */
  isHealthy(): boolean {
    return this._isHealthy;
  }

  /**
   * Dispose and cleanup resources
   */
  dispose(): void {
    this._disposed = true;
    if (this.healthMonitorInterval) {
      clearInterval(this.healthMonitorInterval);
      this.healthMonitorInterval = null;
    }
    this.metrics.clear();
    this.lastAssignmentTimes.clear();
  }
}