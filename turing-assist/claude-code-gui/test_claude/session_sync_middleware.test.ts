import * as assert from 'assert';
import { SessionSyncMiddleware } from '../src/extension/services/SessionSyncMiddleware';
import { SessionStateManager } from '../src/extension/services/SessionStateManager';

describe('SessionSyncMiddleware', () => {
    let sessionManager: SessionStateManager;
    let syncMiddleware: SessionSyncMiddleware;

    beforeEach(() => {
        sessionManager = new SessionStateManager();
        syncMiddleware = new SessionSyncMiddleware(sessionManager);
    });

    afterEach(() => {
        // Cleanup all sessions after each test
        const allSessionIds = Array.from((sessionManager as any).sessions.keys()) as string[];
        for(const id of allSessionIds) {
            sessionManager.clearSession(id);
        }
    });

    it('should intercept and synchronize session updates', async () => {
        const sessionId = 'sync-test-1';
        const processInstanceId = 'process-1';

        // Register a session first
        sessionManager.registerSession(sessionId, processInstanceId);

        // Intercept a session update
        await syncMiddleware.interceptSessionUpdate(sessionId, {
            status: 'processing',
            contextTokens: 1200
        });

        // Verify that the session state was updated in the central manager
        const updatedState = sessionManager.getSessionState(sessionId);
        assert.ok(updatedState, 'Session should exist after update');
        assert.strictEqual(updatedState!.status, 'processing');
        assert.strictEqual(updatedState!.contextTokens, 1200);
    });

    it('should handle session migration between process instances', async () => {
        const sessionId = 'migration-test';
        const fromInstance = 'process-A';
        const toInstance = 'process-B';

        // Register a session with the initial process instance
        sessionManager.registerSession(sessionId, fromInstance);

        // Verify initial assignment
        let state = sessionManager.getSessionState(sessionId);
        assert.ok(state, 'Session should exist initially');
        assert.strictEqual(state!.processInstanceId, fromInstance);

        // Handle the migration
        await syncMiddleware.handleSessionMigration(fromInstance, toInstance, sessionId);

        // Verify that the session is now assigned to the new process instance
        state = sessionManager.getSessionState(sessionId);
        assert.ok(state, 'Session should exist after migration');
        assert.strictEqual(state!.processInstanceId, toInstance);
        assert.strictEqual(state!.status, 'idle', 'Session should be reset to idle after migration');
    });

    it('should resolve session conflicts based on last updated time', () => {
        const sessionId = 'conflict-test';
        const processInstanceId = 'process-1';

        // Register a session first to establish a baseline
        sessionManager.registerSession(sessionId, processInstanceId);

        // Create a conflict with a newer timestamp
        const conflictData = {
            status: 'paused',
            contextTokens: 500,
            lastUpdated: Date.now() + 10000 // 10 seconds in the future
        };

        const resolutionResult = syncMiddleware.resolveSessionConflict(sessionId, conflictData);

        // Verify that the resolution was successful
        assert.strictEqual(resolutionResult.success, true);
        assert.strictEqual(resolutionResult.resolvedState.status, 'paused');
        assert.strictEqual(resolutionResult.resolvedState.contextTokens, 500);
    });

    it('should reject older conflicting data', () => {
        const sessionId = 'conflict-test-2';
        const processInstanceId = 'process-1';

        // Register a session and update it to create a recent timestamp
        sessionManager.registerSession(sessionId, processInstanceId);
        sessionManager.updateSessionState(sessionId, {
            status: 'processing',
            contextTokens: 800
        });

        // Introduce conflict data with an older timestamp
        const conflictData = {
            status: 'idle',
            contextTokens: 300,
            lastUpdated: Date.now() - 10000 // 10 seconds in the past
        };

        const resolutionResult = syncMiddleware.resolveSessionConflict(sessionId, conflictData);

        // Since our current state is newer, it should prevail
        assert.strictEqual(resolutionResult.success, true);
        assert.notStrictEqual(resolutionResult.resolvedState.status, 'idle');
    });

    it('should handle non-existent session conflicts', () => {
        const sessionId = 'nonexistent-conflict';
        const conflictData = {
            status: 'error',
            contextTokens: 0,
            lastUpdated: Date.now()
        };

        const resolutionResult = syncMiddleware.resolveSessionConflict(sessionId, conflictData);

        // Even for non-existent sessions, it should return a proper result
        assert.strictEqual(resolutionResult.success, false);
        assert.ok(Array.isArray(resolutionResult.conflicts));
        assert.strictEqual(resolutionResult.conflicts![0], 'Session does not exist');
    });

    it('should start and stop sync interval correctly', () => {
        // Start the sync interval
        syncMiddleware.startSyncInterval(100); // 100ms interval for quick testing

        // Wait a bit to ensure the interval has run at least once
        return new Promise(resolve => {
            setTimeout(() => {
                // Stop the interval
                syncMiddleware.stopSyncInterval();

                // If we reach this point, it means the methods executed without errors
                assert.ok(true, 'Sync interval started and stopped without errors');
                resolve(undefined);
            }, 150); // Wait longer than the interval
        });
    });

    it('should sync all sessions to a target instance', async () => {
        // Register multiple sessions
        sessionManager.registerSession('session-1', 'process-A');
        sessionManager.registerSession('session-2', 'process-A');
        sessionManager.registerSession('session-3', 'process-B');

        const targetInstance = 'process-target';
        const sessionIds = ['session-1', 'session-2'];

        // Sync the specified sessions to the target instance
        await syncMiddleware.syncAllSessionsToInstance(targetInstance, sessionIds);

        // Verify that the targeted sessions were moved to the target instance
        const state1 = sessionManager.getSessionState('session-1');
        const state2 = sessionManager.getSessionState('session-2');
        const state3 = sessionManager.getSessionState('session-3'); // This should remain unchanged

        assert.ok(state1, 'Session-1 should exist');
        assert.ok(state2, 'Session-2 should exist');
        assert.ok(state3, 'Session-3 should exist');

        assert.strictEqual(state1!.processInstanceId, targetInstance);
        assert.strictEqual(state2!.processInstanceId, targetInstance);
        assert.notStrictEqual(state3!.processInstanceId, targetInstance);
    });

    it('should get session sync status for a process instance', () => {
        // Register sessions with different process instances
        sessionManager.registerSession('session-1', 'target-process');
        sessionManager.registerSession('session-2', 'target-process');
        sessionManager.registerSession('session-3', 'other-process');

        const status = syncMiddleware.getSessionSyncStatus('target-process');

        assert.strictEqual(status.totalSessions, 2);
        assert.strictEqual(status.syncedSessions, 2);
        assert.deepStrictEqual(status.pendingSync, []);
    });

    it('should handle sync checks', () => {
        // This is more of a smoke test to ensure the sync check doesn't throw errors
        // The actual sync logic happens internally
        const originalLog = console.log;
        let logCalled = false;
        console.log = (...args) => {
            if (args[0] && args[0].includes('[SessionSyncMiddleware] Performing sync check...')) {
                logCalled = true;
            }
            originalLog.apply(console, args);
        };

        // Trigger a sync check manually (simulating internal call)
        (syncMiddleware as any).performSyncCheck();

        console.log = originalLog;
        assert.ok(logCalled, 'Sync check should have been performed');
    });
});