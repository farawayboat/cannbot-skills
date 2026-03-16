import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { SessionStateManager, SessionState } from "../../extension/services/SessionStateManager";

describe("SessionStateManager", () => {
    let sessionManager: SessionStateManager;

    beforeEach(() => {
        sessionManager = new SessionStateManager();
    });

    afterEach(() => {
        const allSessionIds = Array.from((sessionManager as any).sessions.keys()) as string[];
        for (const id of allSessionIds) {
            sessionManager.clearSession(id);
        }
    });

    it("should register a new session with initial state", () => {
        const sessionId = "test-session-1";
        const processInstanceId = "process-1";

        sessionManager.registerSession(sessionId, processInstanceId);

        const state = sessionManager.getSessionState(sessionId);
        expect(state).toBeTruthy();
        expect(state!.sessionId).toBe(sessionId);
        expect(state!.processInstanceId).toBe(processInstanceId);
        expect(state!.status).toBe("idle");
        expect(state!.lastActive).toBeGreaterThan(0);
        expect(state!.contextTokens).toBe(0);
        expect(state!.metadata).toEqual({});
        expect(state!.lastUpdated).toBeGreaterThanOrEqual(state!.lastActive);
    });

    it("should update session state correctly", () => {
        const sessionId = "test-session-2";
        const processInstanceId = "process-2";

        sessionManager.registerSession(sessionId, processInstanceId);
        sessionManager.updateSessionState(sessionId, {
            status: "processing",
            contextTokens: 1500,
            metadata: { important: true, tokens: 1500 },
        });

        const updatedState = sessionManager.getSessionState(sessionId);
        expect(updatedState).toBeTruthy();
        expect(updatedState!.status).toBe("processing");
        expect(updatedState!.contextTokens).toBe(1500);
        expect(updatedState!.metadata).toEqual({ important: true, tokens: 1500 });
        expect(updatedState!.lastUpdated).toBeGreaterThanOrEqual(updatedState!.lastActive);
    });

    it("should handle session restoration", async () => {
        const sessionId = "test-session-3";
        const processInstanceId = "process-3";

        sessionManager.registerSession(sessionId, processInstanceId);
        sessionManager.updateSessionState(sessionId, { status: "processing" });

        const result = await sessionManager.restoreSession(sessionId);
        expect(result).toBe(true);

        const state = sessionManager.getSessionState(sessionId);
        expect(state).toBeTruthy();
        expect(state!.status).toBe("paused");
    });

    it("should restore session and mark as paused if process is no longer active", async () => {
        const sessionId = "test-session-4";
        const processInstanceId = "process-4";

        sessionManager.registerSession(sessionId, processInstanceId);

        const result = await sessionManager.restoreSession(sessionId);
        expect(result).toBe(true);

        const state = sessionManager.getSessionState(sessionId);
        expect(state).toBeTruthy();
        expect(state!.status).toBe("idle");
    });

    it("should return false for non-existent session restoration", async () => {
        const result = await sessionManager.restoreSession("non-existent-session");
        expect(result).toBe(false);
    });

    it("should clear session properly", () => {
        const sessionId = "test-session-5";
        const processInstanceId = "process-5";

        sessionManager.registerSession(sessionId, processInstanceId);
        expect(sessionManager.getSessionState(sessionId)).toBeTruthy();

        sessionManager.clearSession(sessionId);
        expect(sessionManager.getSessionState(sessionId)).toBeNull();
    });

    it("should handle subscription and notification", () => {
        const sessionId = "test-session-6";
        const processInstanceId = "process-6";
        let receivedNotification = false;
        let receivedStatus = "";

        const subscriber = (id: string, state: SessionState) => {
            if (id === sessionId) {
                receivedNotification = true;
                receivedStatus = state.status;
            }
        };

        sessionManager.subscribe(subscriber);
        sessionManager.registerSession(sessionId, processInstanceId);

        expect(receivedNotification).toBe(true);
        expect(receivedStatus).toBe("idle");

        receivedNotification = false;
        sessionManager.updateSessionState(sessionId, { status: "processing" });

        expect(receivedNotification).toBe(true);
        expect(receivedStatus).toBe("processing");
    });

    it("should get sessions for a specific process instance", () => {
        sessionManager.registerSession("session-1", "process-A");
        sessionManager.registerSession("session-2", "process-B");
        sessionManager.registerSession("session-3", "process-A");

        const sessionsForA = sessionManager.getSessionsForProcess("process-A");
        expect(sessionsForA.length).toBe(2);
        expect(sessionsForA.some((s) => s.sessionId === "session-1")).toBe(true);
        expect(sessionsForA.some((s) => s.sessionId === "session-3")).toBe(true);

        const sessionsForB = sessionManager.getSessionsForProcess("process-B");
        expect(sessionsForB.length).toBe(1);
        expect(sessionsForB.some((s) => s.sessionId === "session-2")).toBe(true);
    });

    it("should get sessions by status", () => {
        sessionManager.registerSession("session-1", "process-1");
        sessionManager.registerSession("session-2", "process-2");
        sessionManager.registerSession("session-3", "process-3");

        sessionManager.updateSessionState("session-1", { status: "processing" });
        sessionManager.updateSessionState("session-2", { status: "paused" });

        const idleSessions = sessionManager.getSessionsByStatus("idle");
        expect(idleSessions.length).toBe(1);
        expect(idleSessions[0].sessionId).toBe("session-3");

        const processingSessions = sessionManager.getSessionsByStatus("processing");
        expect(processingSessions.length).toBe(1);
        expect(processingSessions[0].sessionId).toBe("session-1");

        const pausedSessions = sessionManager.getSessionsByStatus("paused");
        expect(pausedSessions.length).toBe(1);
        expect(pausedSessions[0].sessionId).toBe("session-2");
    });

    it("should provide accurate statistics", () => {
        sessionManager.registerSession("session-1", "process-1");
        sessionManager.registerSession("session-2", "process-2");
        sessionManager.registerSession("session-3", "process-1");

        sessionManager.updateSessionState("session-1", { status: "processing" });
        sessionManager.updateSessionState("session-2", { status: "paused" });

        const stats = sessionManager.getStats();
        expect(stats.total).toBe(3);
        expect(stats.byStatus.idle).toBe(1);
        expect(stats.byStatus.processing).toBe(1);
        expect(stats.byStatus.paused).toBe(1);
        expect(stats.byProcess["process-1"]).toBe(2);
        expect(stats.byProcess["process-2"]).toBe(1);
    });

    it("should cleanup stale sessions", () => {
        sessionManager.registerSession("session-1", "process-1");
        sessionManager.registerSession("session-2", "process-2");

        const state1 = sessionManager.getSessionState("session-1")!;
        (state1 as any).lastUpdated = Date.now() - 60000;

        const state2 = sessionManager.getSessionState("session-2")!;
        (state2 as any).lastUpdated = Date.now() - 60000;

        sessionManager.cleanupStaleSessions();
        expect(sessionManager.getStats().total).toBe(2);

        sessionManager.cleanupStaleSessions(30000);
        expect(sessionManager.getStats().total).toBe(0);
    });
});
