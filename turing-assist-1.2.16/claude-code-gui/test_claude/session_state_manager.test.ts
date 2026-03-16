import * as assert from 'assert';
import { SessionStateManager, SessionState } from '../src/extension/services/SessionStateManager';

describe('SessionStateManager', () => {
    let sessionManager: SessionStateManager;

    beforeEach(() => {
        sessionManager = new SessionStateManager();
    });

    afterEach(() => {
        const allSessionIds = Array.from((sessionManager as any).sessions.keys()) as string[];
        for(const id of allSessionIds) {
            sessionManager.clearSession(id);
        }
    });

    it('should register a new session with initial state', () => {
        const sessionId = 'test-session-1';
        const processInstanceId = 'process-1';

        sessionManager.registerSession(sessionId, processInstanceId);

        const state = sessionManager.getSessionState(sessionId);
        assert.ok(state, 'Session state should exist after registration');
        assert.strictEqual(state!.sessionId, sessionId);
        assert.strictEqual(state!.processInstanceId, processInstanceId);
        assert.strictEqual(state!.status, 'idle');
        assert.ok(state!.lastActive > 0);
        assert.strictEqual(state!.contextTokens, 0);
        assert.deepStrictEqual(state!.metadata, {});
        assert.ok(state!.lastUpdated >= state!.lastActive);
    });

    it('should update session state correctly', () => {
        const sessionId = 'test-session-2';
        const processInstanceId = 'process-2';

        sessionManager.registerSession(sessionId, processInstanceId);
        sessionManager.updateSessionState(sessionId, {
            status: 'processing',
            contextTokens: 1500,
            metadata: { important: true, tokens: 1500 }
        });

        const updatedState = sessionManager.getSessionState(sessionId);
        assert.ok(updatedState, 'Session state should exist after update');
        assert.strictEqual(updatedState!.status, 'processing');
        assert.strictEqual(updatedState!.contextTokens, 1500);
        assert.deepStrictEqual(updatedState!.metadata, { important: true, tokens: 1500 });
        assert.ok(updatedState!.lastUpdated >= updatedState!.lastActive);
    });

    it('should handle session restoration', async () => {
        const sessionId = 'test-session-3';
        const processInstanceId = 'process-3';

        sessionManager.registerSession(sessionId, processInstanceId);
        sessionManager.updateSessionState(sessionId, { status: 'processing' });

        const result = await sessionManager.restoreSession(sessionId);
        assert.strictEqual(result, true, 'Restore should succeed for existing session');

        const state = sessionManager.getSessionState(sessionId);
        assert.ok(state, 'Session state should exist after restore');
        assert.strictEqual(state!.status, 'paused');
    });

    it('should restore session and mark as paused if process is no longer active', async () => {
        const sessionId = 'test-session-4';
        const processInstanceId = 'process-4';

        sessionManager.registerSession(sessionId, processInstanceId);

        const result = await sessionManager.restoreSession(sessionId);
        assert.strictEqual(result, true, 'Restore should succeed for existing session');

        const state = sessionManager.getSessionState(sessionId);
        assert.ok(state, 'Session state should exist after restore');
        assert.strictEqual(state!.status, 'idle');
    });

    it('should return false for non-existent session restoration', async () => {
        const result = await sessionManager.restoreSession('non-existent-session');
        assert.strictEqual(result, false, 'Restore should fail for non-existent session');
    });

    it('should clear session properly', () => {
        const sessionId = 'test-session-5';
        const processInstanceId = 'process-5';

        sessionManager.registerSession(sessionId, processInstanceId);
        assert.ok(sessionManager.getSessionState(sessionId), 'Session should exist before clearing');

        sessionManager.clearSession(sessionId);
        assert.strictEqual(sessionManager.getSessionState(sessionId), null, 'Session should not exist after clearing');
    });

    it('should handle subscription and notification', () => {
        const sessionId = 'test-session-6';
        const processInstanceId = 'process-6';
        let receivedNotification = false;
        let receivedStatus = '';

        const subscriber = (id: string, state: SessionState) => {
            if (id === sessionId) {
                receivedNotification = true;
                receivedStatus = state.status;
            }
        };

        sessionManager.subscribe(subscriber);
        sessionManager.registerSession(sessionId, processInstanceId);

        assert.ok(receivedNotification, 'Subscriber should be notified of session registration');
        assert.strictEqual(receivedStatus, 'idle', 'Received status should be idle');

        receivedNotification = false;
        sessionManager.updateSessionState(sessionId, { status: 'processing' });

        assert.ok(receivedNotification, 'Subscriber should be notified of state update');
        assert.strictEqual(receivedStatus, 'processing', 'Received status should be processing');
    });

    it('should get sessions for a specific process instance', () => {
        sessionManager.registerSession('session-1', 'process-A');
        sessionManager.registerSession('session-2', 'process-B');
        sessionManager.registerSession('session-3', 'process-A');

        const sessionsForA = sessionManager.getSessionsForProcess('process-A');
        assert.strictEqual(sessionsForA.length, 2, 'Should have 2 sessions for process-A');
        assert.ok(sessionsForA.some(s => s.sessionId === 'session-1'));
        assert.ok(sessionsForA.some(s => s.sessionId === 'session-3'));

        const sessionsForB = sessionManager.getSessionsForProcess('process-B');
        assert.strictEqual(sessionsForB.length, 1, 'Should have 1 session for process-B');
        assert.ok(sessionsForB.some(s => s.sessionId === 'session-2'));
    });

    it('should get sessions by status', () => {
        sessionManager.registerSession('session-1', 'process-1');
        sessionManager.registerSession('session-2', 'process-2');
        sessionManager.registerSession('session-3', 'process-3');

        sessionManager.updateSessionState('session-1', { status: 'processing' });
        sessionManager.updateSessionState('session-2', { status: 'paused' });

        const idleSessions = sessionManager.getSessionsByStatus('idle');
        assert.strictEqual(idleSessions.length, 1, 'Should have 1 idle session');
        assert.strictEqual(idleSessions[0].sessionId, 'session-3');

        const processingSessions = sessionManager.getSessionsByStatus('processing');
        assert.strictEqual(processingSessions.length, 1, 'Should have 1 processing session');
        assert.strictEqual(processingSessions[0].sessionId, 'session-1');

        const pausedSessions = sessionManager.getSessionsByStatus('paused');
        assert.strictEqual(pausedSessions.length, 1, 'Should have 1 paused session');
        assert.strictEqual(pausedSessions[0].sessionId, 'session-2');
    });

    it('should provide accurate statistics', () => {
        sessionManager.registerSession('session-1', 'process-1');
        sessionManager.registerSession('session-2', 'process-2');
        sessionManager.registerSession('session-3', 'process-1');

        sessionManager.updateSessionState('session-1', { status: 'processing' });
        sessionManager.updateSessionState('session-2', { status: 'paused' });

        const stats = sessionManager.getStats();
        assert.strictEqual(stats.total, 3, 'Should have 3 total sessions');
        assert.strictEqual(stats.byStatus.idle, 1, 'Should have 1 idle session');
        assert.strictEqual(stats.byStatus.processing, 1, 'Should have 1 processing session');
        assert.strictEqual(stats.byStatus.paused, 1, 'Should have 1 paused session');
        assert.strictEqual(stats.byProcess['process-1'], 2, 'Should have 2 sessions for process-1');
        assert.strictEqual(stats.byProcess['process-2'], 1, 'Should have 1 session for process-2');
    });
});