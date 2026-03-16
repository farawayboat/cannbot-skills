import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { PermissionService } from "../../extension/services/PermissionService";
import * as vscode from "vscode";

// Mock vscode.workspace.fs
const mockReadFile = vi.fn();
const mockWriteFile = vi.fn();
const mockCreateDirectory = vi.fn();
const mockStat = vi.fn();

vi.mock("vscode", () => ({
    workspace: {
        fs: {
            readFile: mockReadFile,
            writeFile: mockWriteFile,
            createDirectory: mockCreateDirectory,
            stat: mockStat,
        },
    },
    Uri: {
        file: vi.fn((path) => ({ fsPath: path })),
    },
}));

describe("Always Allow Permission Flow - End to End", () => {
    let permissionService: PermissionService;
    const mockContext = {
        storageUri: { fsPath: "/mock/storage" },
    } as unknown as vscode.ExtensionContext;

    beforeEach(() => {
        vi.clearAllMocks();
        permissionService = new PermissionService(mockContext);
    });

    afterEach(() => {
        permissionService.dispose();
    });

    it("should approve current request AND save pattern for future requests when Always Allow is selected", async () => {
        // Mock that permissions directory doesn't exist initially
        mockStat.mockRejectedValue(new Error("Not found"));
        mockReadFile.mockRejectedValue(new Error("Not found"));

        // Simulate a Bash command permission request
        const toolName = "Bash";
        const input = { command: "npm install react" };

        // Save permission (this simulates the Always Allow action)
        await permissionService.savePermission(toolName, input);

        // Verify that the permission was saved correctly
        expect(mockWriteFile).toHaveBeenCalled();
        const writtenContent = new TextDecoder().decode(mockWriteFile.mock.calls[0][1]);
        const permissions = JSON.parse(writtenContent);

        expect(permissions.alwaysAllow).toBeDefined();
        expect(permissions.alwaysAllow.Bash).toContain("npm install *");

        // Now simulate a future request with the same command pattern
        mockReadFile.mockResolvedValue(new TextEncoder().encode(JSON.stringify(permissions)));

        const isPreApproved = await permissionService.isToolPreApproved("Bash", {
            command: "npm install lodash",
        });
        expect(isPreApproved).toBe(true);

        // Also test a different command that should not be approved
        const isNotPreApproved = await permissionService.isToolPreApproved("Bash", {
            command: "git commit",
        });
        expect(isNotPreApproved).toBe(false);
    });

    it("should handle edge cases in command pattern generation", async () => {
        mockStat.mockRejectedValue(new Error("Not found"));
        mockReadFile.mockRejectedValue(new Error("Not found"));

        // Test various command patterns
        const testCases = [
            { command: "npm install", expected: "npm install *" },
            { command: "npm run build", expected: "npm run *" },
            { command: "git push origin main", expected: "git push *" },
            { command: "docker run -it ubuntu", expected: "docker run *" },
            { command: "python script.py", expected: "python *" },
        ];

        for (const testCase of testCases) {
            mockWriteFile.mockClear();

            await permissionService.savePermission("Bash", { command: testCase.command });

            const writtenContent = new TextDecoder().decode(mockWriteFile.mock.calls[0][1]);
            const permissions = JSON.parse(writtenContent);

            expect(permissions.alwaysAllow.Bash).toContain(testCase.expected);
        }
    });
});
