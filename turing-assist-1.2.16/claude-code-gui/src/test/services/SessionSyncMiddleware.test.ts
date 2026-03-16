import { describe, it, expect, beforeEach, vi } from "vitest";
import { SessionSyncMiddleware } from "../../extension/services/SessionSyncMiddleware";
import { SessionStateManager } from "../../extension/services/SessionStateManager";

// Mock VS Code API
vi.mock("vscode", () => ({
    workspace: {
        getConfiguration: vi.fn(() => ({
            get: vi.fn((key: string) => {
                if (key === "claudeCodeGui.wsl.enabled") return false;
                return undefined;
            }),
            update: vi.fn(),
            has: vi.fn(),
            inspect: vi.fn(),
        })),
    },
}));

describe("SessionSyncMiddleware", () => {
    let middleware: SessionSyncMiddleware;
    let sessionManager: SessionStateManager;

    beforeEach(() => {
        sessionManager = new SessionStateManager();
        middleware = new SessionSyncMiddleware(sessionManager);
    });

    it("should initialize with session manager", () => {
        expect(middleware).toBeDefined();
    });

    it("should handle session migration", () => {
        expect(typeof middleware.handleSessionMigration).toBe("function");
    });

    it("should intercept session updates", () => {
        expect(typeof middleware.interceptSessionUpdate).toBe("function");
    });
});
