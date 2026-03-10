import { describe, it, expect, beforeEach, vi } from "vitest";
import { ClaudeProcessInstance } from "../../extension/services/ClaudeProcessInstance";

// Mock child_process
vi.mock("child_process", () => ({
    spawn: vi.fn(() => ({
        on: vi.fn(),
        kill: vi.fn(),
        stdin: { write: vi.fn(), end: vi.fn(), destroyed: false },
        stdout: { on: vi.fn() },
        stderr: { on: vi.fn() },
        pid: 12345,
        killed: false,
    })),
}));

// Mock VS Code API
vi.mock("vscode", () => ({
    workspace: {
        getConfiguration: vi.fn(() => ({
            get: vi.fn((key: string) => {
                if (key === "claudeCodeGui.wsl.enabled") return false;
                if (key === "claudeCodeGui.process.maxInstances") return 2;
                if (key === "claudeCodeGui.process.minInstances") return 1;
                if (key === "claudeCodeGui.process.idleTimeout") return 30000;
                return undefined;
            }),
            update: vi.fn(),
            has: vi.fn(),
            inspect: vi.fn(),
        })),
    },
}));

describe("ClaudeProcessInstance", () => {
    let processInstance: ClaudeProcessInstance;
    let mockConfig: any;

    beforeEach(() => {
        mockConfig = {
            get: vi.fn((key: string) => {
                if (key === "claudeCodeGui.wsl.enabled") return false;
                return undefined;
            }),
        };

        processInstance = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5" },
            mockConfig,
        );
    });

    it("should initialize with correct properties", () => {
        expect(processInstance.getId()).toBeDefined();
        expect(processInstance.isActive()).toBe(true);
        expect(processInstance.getLastUsed()).toBeDefined();
        expect(processInstance.getSessionCount()).toBe(0);
    });

    it("should handle message sending", async () => {
        await processInstance.sendMessage("test-session", "Hello");
        expect(processInstance.getSessionCount()).toBe(1);
    });

    it("should handle process disposal", () => {
        processInstance.dispose();
        // After dispose, the instance should still be accessible but cleaned up
        expect(processInstance.getId()).toBeDefined();
    });

    it("should provide event handlers", () => {
        const messageCallback = vi.fn();
        const errorCallback = vi.fn();
        const permissionCallback = vi.fn();

        processInstance.onMessage(messageCallback);
        processInstance.onError(errorCallback);
        processInstance.onPermissionRequest(permissionCallback);

        // The methods should exist and not throw
        expect(typeof processInstance.onMessage).toBe("function");
        expect(typeof processInstance.onError).toBe("function");
        expect(typeof processInstance.onPermissionRequest).toBe("function");
    });
    it("should apply plan mode when planMode is true", async () => {
        const instanceWithPlanMode = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5", planMode: true },
            mockConfig,
        );
        
        // Verify that the instance was created with planMode
        expect(instanceWithPlanMode.getPlanMode()).toBe(true);
    });

    it("should not apply plan mode when planMode is false or undefined", async () => {
        const instanceWithoutPlanMode = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5", planMode: false },
            mockConfig,
        );
        
        expect(instanceWithoutPlanMode.getPlanMode()).toBe(false);
        
        const instanceDefault = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5" },
            mockConfig,
        );
        
        expect(instanceDefault.getPlanMode()).toBeUndefined();
    });

    it("should apply yolo mode when yoloMode is true", async () => {
        const instanceWithYoloMode = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5", yoloMode: true },
            mockConfig,
        );
        
        expect(instanceWithYoloMode.getYoloMode()).toBe(true);
    });

    it("should handle both yoloMode and planMode correctly (they are mutually exclusive)", async () => {
        // When yoloMode is true, planMode should be ignored
        const instanceWithYolo = new ClaudeProcessInstance(
            { cwd: "/test", model: "claude-sonnet-4-5", yoloMode: true, planMode: true },
            mockConfig,
        );
        
        expect(instanceWithYolo.getYoloMode()).toBe(true);
        expect(instanceWithYolo.getPlanMode()).toBe(true); // Still stored, but yolo takes precedence
    });
});
