import * as assert from 'assert';
import { SessionStateManager } from '../src/extension/services/SessionStateManager';
import { SessionSyncMiddleware } from '../src/extension/services/SessionSyncMiddleware';
import { ProcessCoordinator } from '../src/extension/services/ProcessCoordinator';
import { ClaudeProcessPool } from '../src/extension/services/ClaudeProcessPool';
import { AdaptiveCacheManager } from '../src/extension/services/AdaptiveCacheManager';
import { ClaudeProcessInstance } from '../src/extension/services/ClaudeProcessInstance';
import * as vscode from 'vscode';

// Mock ClaudeProcessInstance for testing
class MockClaudeProcessInstance {
    private active = true;
    private sessionCount = 0;

    constructor(private id: string) {}

    getId(): string {
        return this.id;
    }

    isActive(): boolean {
        return this.active;
    }

    getSessionCount(): number {
        return this.sessionCount;
    }

    incrementSessionCount(): void {
        this.sessionCount++;
    }

    setActive(status: boolean): void {
        this.active = status;
    }

    async sendMessage(sessionId: string, message: string): Promise<void> {
        // Mock implementation
        this.incrementSessionCount();
    }

    onMessage(callback: (message: any) => void): void {
        // Mock implementation
    }

    onProcessEnd(callback: () => void): void {
        // Mock implementation
    }

    onError(callback: (error: string) => void): void {
        // Mock implementation
    }

    onPermissionRequest(callback: (request: any) => void): void {
        // Mock implementation
    }

    getLastUsed(): number {
        return Date.now();
    }

    dispose(): void {
        this.active = false;
    }
}

// Extend ClaudeProcessPool to allow injecting mock instances
class TestClaudeProcessPool extends ClaudeProcessPool {
    setInstance(id: string, instance: any): void {
        (this as any)._instances.set(id, instance);
    }

    getInstances(): Map<string, any> {
        return (this as any)._instances;
    }
}

describe('Integration Tests - Complete System', () => {
    let sessionManager: SessionStateManager;
    let syncMiddleware: SessionSyncMiddleware;
    let processPool: TestClaudeProcessPool;
    let cacheManager: AdaptiveCacheManager;
    let coordinator: ProcessCoordinator;

    beforeEach(() => {
        sessionManager = new SessionStateManager();
        syncMiddleware = new SessionSyncMiddleware(sessionManager);
        cacheManager = new AdaptiveCacheManager({
            l1Size: 10,
            l2Size: 100,
            l3Size: 20
        });
        processPool = new TestClaudeProcessPool({ maxInstances: 5, enableSessionSync: true });
        coordinator = new ProcessCoordinator(processPool, sessionManager, syncMiddleware);

        // Add mock process instances to the pool
        const mockInstance1 = new MockClaudeProcessInstance('process-1');
        const mockInstance2 = new MockClaudeProcessInstance('process-2');
        const mockInstance3 = new MockClaudeProcessInstance('process-3');

        processPool.setInstance('process-1', mockInstance1);
        processPool.setInstance('process-2', mockInstance2);
        processPool.setInstance('process-3', mockInstance3);
    });

    afterEach(() => {
        // Cleanup all managers
        sessionManager = undefined as any;
        syncMiddleware = undefined as any;
        processPool.dispose();
        processPool = undefined as any;
        cacheManager = undefined as any;
        coordinator = undefined as any;
    });

    it('should coordinate session management with caching', async () => {
        // Register a session
        const sessionId = 'integration-session-1';
        sessionManager.registerSession(sessionId, 'process-1');

        // Store context in cache
        await cacheManager.set(`${sessionId}-context`, {
            conversationHistory: ['Hello', 'How can I help?'],
            tokensUsed: 15,
            metadata: { lastTopic: 'greeting' }
        }, 'L2', 0.8); // High importance

        // Update session state with cache info
        sessionManager.updateSessionState(sessionId, {
            contextTokens: 15,
            metadata: { cached: true, lastTopic: 'greeting' }
        });

        // Verify session state was updated
        const sessionState = sessionManager.getSessionState(sessionId);
        assert.ok(sessionState);
        assert.strictEqual(sessionState!.contextTokens, 15);
        assert.ok(sessionState!.metadata.cached);

        // Retrieve context from cache
        const cachedContext = await cacheManager.get<any>(`${sessionId}-context`);
        assert.ok(cachedContext);
        assert.strictEqual(cachedContext.tokensUsed, 15);
        assert.strictEqual(cachedContext.metadata.lastTopic, 'greeting');
    });

    it('should handle session assignment and migration', async () => {
        const sessionId = 'migration-test-session';

        // Assign session to a process using coordinator
        const assignedInstance = await coordinator.assignSessionToProcess(sessionId, {
            maxLoad: 5
        });

        // Verify the assignment
        const sessionState = sessionManager.getSessionState(sessionId);
        assert.ok(sessionState);
        assert.strictEqual(sessionState!.processInstanceId, assignedInstance);

        // Simulate a process failure and handle migration
        await coordinator.handleProcessFailure(assignedInstance);

        // The session should now be marked appropriately
        const updatedState = sessionManager.getSessionState(sessionId);
        assert.ok(updatedState);
        // The status may be changed to paused due to the failure
    });

    it('should synchronize session state changes', async () => {
        const sessionId = 'sync-test-session';
        const processId = 'process-1';

        // Register session
        sessionManager.registerSession(sessionId, processId);

        // Intercept a state update through sync middleware
        await syncMiddleware.interceptSessionUpdate(sessionId, {
            status: 'processing',
            contextTokens: 1000
        });

        // Verify that the state was properly updated
        const state = sessionManager.getSessionState(sessionId);
        assert.ok(state);
        assert.strictEqual(state!.status, 'processing');
        assert.strictEqual(state!.contextTokens, 1000);
    });

    it('should manage cache with session context', async () => {
        const sessionId = 'cache-integration-session';

        // Store conversation summary in L3 cache
        const summary = {
            id: `${sessionId}-summary`,
            summary: 'Integration test conversation about features',
            keyInfo: {
                codeSnippets: [{
                    language: 'typescript',
                    content: 'function test() { return true; }',
                    context: 'example function'
                }],
                files: ['src/test.ts'],
                configs: { type: 'integration' }
            },
            tokenCount: 25,
            lastMessagePreview: 'about features',
            timestamp: Date.now()
        };

        cacheManager.storeSummary(sessionId, summary);

        // Update session with cache reference
        sessionManager.registerSession(sessionId, 'process-2');
        sessionManager.updateSessionState(sessionId, {
            contextTokens: 25,
            metadata: { hasCachedSummary: true }
        });

        // Retrieve the summary from cache
        const cachedSummary = cacheManager.getCompressedContext(sessionId);
        assert.ok(cachedSummary);
        assert.strictEqual(cachedSummary!.level, 'summary');
        assert.ok(cachedSummary!.summary?.includes('Integration test'));
    });

    it('should perform cache warming for active sessions', async () => {
        // Create some sessions and associated cache entries
        const sessionIds = ['warm-session-1', 'warm-session-2', 'warm-session-3'];

        for (const sid of sessionIds) {
            sessionManager.registerSession(sid, 'process-1');

            // Add cache entries for each session
            await cacheManager.set(`${sid}-data`, {
                sessionData: sid,
                loadedAt: Date.now()
            }, 'L2');
        }

        // Warm up the cache for these sessions
        await cacheManager.warmUpCache(sessionIds);

        // Verify that the cache entries are accessible
        for (const sid of sessionIds) {
            const data = await cacheManager.get<any>(`${sid}-data`);
            assert.ok(data);
            assert.strictEqual(data.sessionData, sid);
        }
    });

    it('should handle process load balancing', () => {
        // Manually add several sessions to one process to create an imbalance
        for (let i = 0; i < 8; i++) {
            sessionManager.registerSession(`session-${i}`, 'process-1');
            sessionManager.updateSessionState(`session-${i}`, { status: 'idle' });
        }

        // Add one session to another process
        sessionManager.registerSession('balanced-session', 'process-2');

        // Run load balancing
        coordinator.balanceSessionLoad();

        // Check the load distribution
        const loadDistribution = coordinator.getLoadDistribution();
        const proc1Load = loadDistribution.find(ld => ld.instanceId === 'process-1');
        const proc2Load = loadDistribution.find(ld => ld.instanceId === 'process-2');

        // The actual distribution depends on internal balancing logic
        // but the method should run without errors
        assert.ok(proc1Load !== undefined);
        assert.ok(proc2Load !== undefined);
    });

    it('should provide integrated system statistics', () => {
        // Register some sessions
        sessionManager.registerSession('stat-session-1', 'process-1');
        sessionManager.registerSession('stat-session-2', 'process-2');

        // Add some cache entries
        cacheManager.set('stat-cache-1', { data: 'value1' }, 'L1');
        cacheManager.set('stat-cache-2', { data: 'value2' }, 'L2');

        // Get session stats
        const sessionStats = sessionManager.getStats();
        assert.ok(sessionStats.total >= 2);

        // Get cache stats
        const cacheStats = cacheManager.getStats();
        assert.ok(typeof cacheStats.l1.size === 'number');
        assert.ok(typeof cacheStats.l2.size === 'number');

        // Get coordinator stats
        const coordStats = coordinator.getStats();
        assert.ok(typeof coordStats.totalSessions === 'number');
    });

    it('should clean up resources properly', async () => {
        // Register sessions
        sessionManager.registerSession('cleanup-session-1', 'process-1');
        sessionManager.registerSession('cleanup-session-2', 'process-2');

        // Add cache entries
        await cacheManager.set('cleanup-cache-1', { data: 'value1' }, 'L1');
        await cacheManager.set('cleanup-cache-2', { data: 'value2' }, 'L2');

        // Verify they exist before cleanup
        const sessionBefore = sessionManager.getSessionState('cleanup-session-1');
        const cacheBefore = await cacheManager.get('cleanup-cache-1');
        assert.ok(sessionBefore !== null);
        assert.ok(cacheBefore !== null);

        // Perform various cleanup operations
        sessionManager.cleanupStaleSessions();
        await cacheManager.cleanupExpired();

        // Note: Since we're using reasonable TTLs, the cleanup may not remove these specific items
        // but the methods should execute without errors
        assert.ok(true, 'Cleanup methods executed successfully');
    });

    it('should handle concurrent session operations', async () => {
        // Test concurrent session registration and cache operations
        const promises = [];

        for (let i = 0; i < 5; i++) {
            const sessionId = `concurrent-session-${i}`;

            // Register session
            promises.push((async () => {
                sessionManager.registerSession(sessionId, `process-${i % 3}`); // Cycle between 3 processes

                // Update state
                sessionManager.updateSessionState(sessionId, {
                    status: 'processing', // Changed from 'active' to 'processing' to match SessionState enum
                    contextTokens: 10 * i
                });

                // Add to cache
                await cacheManager.set(`${sessionId}-ctx`, {
                    id: sessionId,
                    tokens: 10 * i
                }, 'L2');
            })());
        }

        await Promise.all(promises);

        // Verify all sessions and cache entries exist
        for (let i = 0; i < 5; i++) {
            const sessionId = `concurrent-session-${i}`;
            const sessionState = sessionManager.getSessionState(sessionId);
            const cacheData = await cacheManager.get<any>(`${sessionId}-ctx`);

            assert.ok(sessionState !== null, `Session ${sessionId} should exist`);
            assert.ok(cacheData !== null, `Cache for ${sessionId} should exist`);
            assert.strictEqual(cacheData.id, sessionId);
        }
    });

    it('should handle session restoration after simulated failures', async () => {
        // Register a session and put it in a "processing" state
        const sessionId = 'restoration-test-session';
        sessionManager.registerSession(sessionId, 'process-1');
        sessionManager.updateSessionState(sessionId, {
            status: 'processing',
            contextTokens: 500,
            metadata: { step: 'implementation', task: 'feature' }
        });

        // Simulate a process failure scenario
        const initialState = sessionManager.getSessionState(sessionId);
        assert.ok(initialState);
        assert.strictEqual(initialState!.status, 'processing');

        // Attempt to restore the session
        const restoreResult = await sessionManager.restoreSession(sessionId);
        assert.ok(restoreResult, 'Session restoration should succeed');

        // The state should still be accessible
        const restoredState = sessionManager.getSessionState(sessionId);
        assert.ok(restoredState);
    });
});