import { describe, it, expect, beforeEach, vi } from "vitest";
import { ProcessCoordinator } from "../../extension/services/ProcessCoordinator";

// Mock VS Code API
vi.mock("vscode", () => ({
    workspace: {
        getConfiguration: vi.fn(() => ({
            get: vi.fn((key: string) => {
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

describe("ProcessCoordinator", () => {
    let coordinator: ProcessCoordinator;

    beforeEach(() => {
        coordinator = new ProcessCoordinator({
            maxInstances: 2,
            minInstances: 1,
            idleTimeout: 30000,
        });
    });

    afterEach(() => {
        coordinator.dispose();
    });

    it("should initialize with correct configuration", () => {
        const stats = coordinator.getStats();
        expect(stats.totalProcesses).toBe(0);
        expect(stats.activeProcesses).toBe(0);
        expect(stats.maxCapacity).toBe(2);
    });

    it("should provide access to configuration", () => {
        const config = coordinator.getConfig();
        expect(config.maxInstances).toBe(2);
        expect(config.minInstances).toBe(1);
        expect(config.idleTimeout).toBe(30000);
    });

    it("should handle process health monitoring", () => {
        const isHealthy = coordinator.isHealthy();
        expect(isHealthy).toBe(true);
    });

    it("should cleanup resources on dispose", () => {
        const initialCount = coordinator.getStats().totalProcesses;
        coordinator.dispose();
        // After dispose, should still be able to get stats
        const finalStats = coordinator.getStats();
        expect(finalStats).toBeDefined();
    });
});
